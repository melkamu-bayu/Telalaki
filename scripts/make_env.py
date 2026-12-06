"""Create or complete infra/docker/.env with random local secrets.

Never changes an existing value: a new file is created from .env.example, and an existing
file only gets keys that are missing. Local development only (DOC-18 §12).
"""

import base64
import json
import pathlib
import secrets

ROOT = pathlib.Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "infra" / "docker" / ".env.example"
TARGET = ROOT / "infra" / "docker" / ".env"

# Order of the NIST P-256 group (FIPS 186-4); a private key is a random integer in [1, n-1].
P256_ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551


def _p256_private_scalar() -> str:
    d = secrets.randbelow(P256_ORDER - 1) + 1
    return base64.urlsafe_b64encode(d.to_bytes(32, "big")).rstrip(b"=").decode()


def generate(kind: str) -> str:
    if kind == "password":
        return secrets.token_urlsafe(24)
    if kind == "pepper":
        return secrets.token_urlsafe(48)
    if kind == "aes256":
        return base64.b64encode(secrets.token_bytes(32)).decode()
    if kind == "jwt-es256":
        keys = {"current": "local-1", "keys": {"local-1": _p256_private_scalar()}}
        return "'" + json.dumps(keys, separators=(",", ":")) + "'"
    raise ValueError(f"unknown generator {kind!r}")


def example_entries() -> list[tuple[str, str]]:
    entries = []
    for line in EXAMPLE.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and not line.lstrip().startswith("#"):
            entries.append((key.strip(), value.strip()))
    return entries


def resolve(value: str) -> str:
    if value.startswith("change-me"):
        return generate("password")
    if value.startswith("generate:"):
        return generate(value.removeprefix("generate:"))
    return value


def main() -> None:
    rel = TARGET.relative_to(ROOT)
    if not TARGET.exists():
        lines = []
        for line in EXAMPLE.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not line.lstrip().startswith("#"):
                line = f"{key}={resolve(value.strip())}"
            lines.append(line)
        TARGET.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"{rel} created with random local secrets")
        return
    existing = TARGET.read_text(encoding="utf-8")
    present = {ln.partition("=")[0].strip() for ln in existing.splitlines() if "=" in ln}
    missing = [(k, v) for k, v in example_entries() if k not in present]
    if not missing:
        print(f"{rel} already complete - left unchanged")
        return
    with TARGET.open("a", encoding="utf-8") as fh:
        if not existing.endswith("\n"):
            fh.write("\n")
        for key, value in missing:
            fh.write(f"{key}={resolve(value)}\n")
    print(f"{rel}: added {', '.join(k for k, _ in missing)} (existing values unchanged)")


if __name__ == "__main__":
    main()
