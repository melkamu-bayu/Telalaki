#!/usr/bin/env python3
"""Restore test for a PostgreSQL backup (DOC-26 §4). Needs Docker; standard library only.

    # an existing logical backup (pg_dump -Fc):
    python infra/backup/verify_restore.py --dump /backups/telalaki-2026-12-06.dump
    # or take one now from a running database container, and compare counts with it:
    python infra/backup/verify_restore.py --source-container <postgres container>

The backup is restored into a new, throw-away PostGIS container (same major versions as
production, DOC-07) with the production role setup (infra/db/bootstrap-roles.sql), then:
  1. pg_amcheck finds no corruption in tables and indexes;
  2. the migration version is present (and equal to the source's, when given);
  3. every table has exactly the source's row count (when a source is given);
  4. ledger invariants hold: each transaction sums to zero, and every account's cached
     balance equals the sum of its entries;
  5. the application role can read but not truncate the ledger (grants survived).
The container is always removed. Nothing is written to the source database.
Exit code 0 when the restore and every check passed.
"""

from __future__ import annotations

import argparse
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

IMAGE = "postgis/postgis:16-3.4"
BOOTSTRAP = Path(__file__).resolve().parents[1] / "db" / "bootstrap-roles.sql"
DB = "telalaki"
# Inside the throw-away container only.
RESTORE_PATH = "/tmp/telalaki.dump"  # noqa: S108

COUNTS_SQL = """
select string_agg(format('%s=%s', c.relname,
  (xpath('/row/n/text()', query_to_xml(format('select count(*) as n from public.%I', c.relname),
   false, true, '')))[1]::text), ',' order by c.relname)
from pg_class c join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'public' and c.relkind in ('r', 'p') and c.relname <> 'spatial_ref_sys'
"""

INVARIANTS = {
    "unbalanced ledger transactions": """
        select count(*) from (select transaction_id from ledger_entries
        group by transaction_id having sum(amount_santim) <> 0) x""",
    "accounts whose balance differs from their entries": """
        select count(*) from ledger_accounts a left join
        (select account_id, sum(amount_santim) s from ledger_entries group by 1) e
        on e.account_id = a.id where a.balance_santim <> coalesce(e.s, 0)""",
}


def run(*args: str, input_bytes: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    """Runs docker with a fixed argument list (no shell); found on PATH like any CLI."""
    return subprocess.run(  # noqa: S603
        ["docker", *args],  # noqa: S607
        input=input_bytes,
        capture_output=True,
        check=False,
    )


def sh(*args: str, input_bytes: bytes | None = None) -> str:
    assert args[0] == "docker"
    r = run(*args[1:], input_bytes=input_bytes)
    if r.returncode != 0:
        raise RuntimeError(
            f"{' '.join(args[:4])}...: {r.stderr.decode(errors='replace').strip()[-800:]}"
        )
    return r.stdout.decode()


def sh_bytes(*args: str) -> bytes:
    r = run(*args)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode(errors="replace").strip()[-800:])
    return r.stdout


def psql(container: str, sql: str, user: str = "postgres") -> str:
    return sh(
        "docker",
        "exec",
        "-i",
        container,
        "psql",
        "-U",
        user,
        "-d",
        DB,
        "-AtX",
        "-v",
        "ON_ERROR_STOP=1",
        "-c",
        sql,
    ).strip()


def counts(container: str) -> dict[str, int]:
    raw = psql(container, COUNTS_SQL)
    return {k: int(v) for k, v in (p.split("=") for p in raw.split(",") if p)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dump", type=Path, help="a pg_dump custom-format file")
    group.add_argument("--source-container", help="dump this running database container now")
    args = parser.parse_args(argv)

    failures: list[str] = []
    started = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        dump = args.dump
        source_counts: dict[str, int] | None = None
        source_version: str | None = None
        if args.source_container:
            src = args.source_container
            source_counts = counts(src)
            source_version = psql(src, "select version_num from alembic_version")
            dump = Path(tmp) / "telalaki.dump"
            dump.write_bytes(sh_bytes("exec", src, "pg_dump", "-U", "postgres", "-d", DB, "-Fc"))
            print(f"dumped {dump.stat().st_size // 1024} KiB from {src}")
        assert dump is not None
        if not dump.is_file():
            print(f"FAIL no such dump: {dump}")
            return 1

        name = f"telalaki-restore-check-{secrets.token_hex(4)}"
        # The image's init scripts add PostGIS to its default database; the restore goes into a
        # new, empty database created from template0, as on a fresh production server.
        sh(
            "docker",
            "run",
            "-d",
            "--name",
            name,
            "-e",
            f"POSTGRES_PASSWORD={secrets.token_urlsafe(24)}",
            IMAGE,
        )
        try:
            for _ in range(60):
                if run("exec", name, "pg_isready", "-U", "postgres").returncode == 0:
                    break
                time.sleep(1)
            time.sleep(2)  # the image restarts once after its init scripts
            for _ in range(30):
                if run("exec", name, "pg_isready", "-U", "postgres").returncode == 0:
                    break
                time.sleep(1)
            sh(
                "docker",
                "exec",
                name,
                "psql",
                "-U",
                "postgres",
                "-d",
                "postgres",
                "-X",
                "-c",
                f"create database {DB} template template0",
            )
            sh(
                "docker",
                "exec",
                "-i",
                name,
                "psql",
                "-U",
                "postgres",
                "-d",
                DB,
                "-X",
                "-v",
                f"db={DB}",
                "-v",
                f"migrator_pw={secrets.token_urlsafe(24)}",
                "-v",
                f"app_pw={secrets.token_urlsafe(24)}",
                "-f",
                "-",
                input_bytes=BOOTSTRAP.read_bytes(),
            )
            sh("docker", "cp", str(dump), f"{name}:{RESTORE_PATH}")
            sh(
                "docker",
                "exec",
                name,
                "pg_restore",
                "-U",
                "postgres",
                "-d",
                DB,
                "--exit-on-error",
                "--single-transaction",
                RESTORE_PATH,
            )
            print(f"restored into {name} in {time.monotonic() - started:.0f} s")

            def check(label: str, problem: str | None) -> None:
                print(f"{'FAIL' if problem else 'ok  '} {label}{': ' + problem if problem else ''}")
                if problem:
                    failures.append(label)

            psql(name, "create extension if not exists amcheck")
            r = run("exec", name, "pg_amcheck", "-U", "postgres", "-d", DB, "--heapallindexed")
            check(
                "pg_amcheck (tables and indexes)",
                None if r.returncode == 0 else r.stdout.decode()[-500:] or r.stderr.decode()[-500:],
            )

            version = psql(name, "select version_num from alembic_version")
            check(
                "migration version",
                "missing"
                if not version
                else f"{version} != source {source_version}"
                if source_version and version != source_version
                else None,
            )

            restored = counts(name)
            check(f"{len(restored)} tables present", None if restored else "no tables")
            if source_counts is not None:
                diff = {
                    t: (n, restored.get(t))
                    for t, n in source_counts.items()
                    if restored.get(t) != n
                }
                check(
                    f"row counts equal ({sum(source_counts.values())} rows)",
                    str(diff) if diff else None,
                )

            for label, sql in INVARIANTS.items():
                n = int(psql(name, sql))
                check(f"no {label}", f"{n} found" if n else None)

            grants = psql(
                name,
                "select has_table_privilege('telalaki_app','ledger_entries','SELECT')::text"
                " || ',' || has_table_privilege('telalaki_app','ledger_entries','TRUNCATE')::text",
            )
            check(
                "app role grants survived (read ledger, never truncate)",
                None if grants == "true,false" else f"select,truncate = {grants}",
            )
        finally:
            run("rm", "-f", name)

    took = time.monotonic() - started
    print(f"\n{'restore check passed' if not failures else 'restore check FAILED'} in {took:.0f} s")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
