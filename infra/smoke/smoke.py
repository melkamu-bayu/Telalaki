#!/usr/bin/env python3
"""Post-deploy smoke tests (DOC-20 §9 step 6). Standard library only: runs from any machine.

    python infra/smoke/smoke.py --api https://api.example --public https://www.example \
        --admin https://admin.example [--production]

Read-only: it creates no accounts, sends no SMS, and books or pays nothing. The booking and
payment parts of §9 (OTP to a test number, quote, create/cancel a test trip) need a sandbox
test account and are run separately once the providers are configured.

Exit code 0 when every check passed, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field

# A well-formed tracking token that cannot exist (not a credential).
BAD_TOKEN = "smoke-test-not-a-real-token-0000000000"  # noqa: S105


@dataclass
class Reply:
    status: int
    headers: dict[str, str]
    body: bytes

    def json(self) -> object:
        return json.loads(self.body.decode("utf-8"))

    def header(self, name: str) -> str:
        return self.headers.get(name.lower(), "")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def get(url: str) -> Reply:
    if not url.startswith(("http://", "https://")):
        raise ValueError(f"only http(s) URLs are checked: {url!r}")
    request = urllib.request.Request(url, headers={"User-Agent": "telalaki-smoke/1"})  # noqa: S310 - scheme checked above
    try:
        with _opener.open(request, timeout=10) as r:
            return Reply(r.status, {k.lower(): v for k, v in r.headers.items()}, r.read())
    except urllib.error.HTTPError as e:
        return Reply(e.code, {k.lower(): v for k, v in e.headers.items()}, e.read())


@dataclass
class Run:
    failures: list[str] = field(default_factory=list)
    passed: int = 0

    def check(self, name: str, test: Callable[[], str | None]) -> None:
        try:
            problem = test()
        except Exception as e:
            problem = f"{type(e).__name__}: {e}"
        if problem:
            self.failures.append(f"{name}: {problem}")
            print(f"FAIL {name}: {problem}")
        else:
            self.passed += 1
            print(f"ok   {name}")


def expect(reply: Reply, status: int) -> str | None:
    return None if reply.status == status else f"HTTP {reply.status}, expected {status}"


def api_checks(run: Run, api: str, production: bool) -> None:
    run.check("api /healthz", lambda: expect(get(f"{api}/healthz"), 200))
    run.check("api /readyz (database and Redis)", lambda: expect(get(f"{api}/readyz"), 200))

    def config() -> str | None:
        r = get(f"{api}/v1/catalog/app-config")
        if (p := expect(r, 200)) is not None:
            return p
        body = r.json()
        assert isinstance(body, dict)
        if not body.get("cities"):
            return "no active city"
        if production and not body.get("support_phone"):
            return "support phone not configured"
        if production and any(
            v is None or str(v).startswith("draft") for v in body.get("legal", {}).values()
        ):
            return "terms/privacy are not approved versions"
        return None

    run.check("api app-config", config)

    def protected() -> str | None:
        r = get(f"{api}/v1/me")
        if (p := expect(r, 401)) is not None:
            return p
        if "problem+json" not in r.header("content-type"):
            return f"content-type {r.header('content-type')}"
        return None

    run.check("api refuses unauthenticated calls", protected)
    run.check(
        "api tracking: unknown token is 404",
        lambda: expect(get(f"{api}/v1/public/track/{BAD_TOKEN}"), 404),
    )

    def no_server_header() -> str | None:
        server = get(f"{api}/healthz").header("server")
        return f"server header {server!r}" if server.lower().startswith("uvicorn") else None

    run.check("api hides the server version", no_server_header)
    if production:
        run.check("api docs are off", lambda: expect(get(f"{api}/docs"), 404))
        run.check("api schema is off", lambda: expect(get(f"{api}/openapi.json"), 404))


def web_headers(r: Reply, production: bool) -> str | None:
    csp = r.header("content-security-policy")
    if "default-src 'self'" not in csp or "nonce-" not in csp:
        return "no nonce Content-Security-Policy"
    if r.header("x-content-type-options") != "nosniff":
        return "no X-Content-Type-Options"
    if r.header("x-powered-by"):
        return "X-Powered-By is exposed"
    if production and "max-age=" not in r.header("strict-transport-security"):
        return "no Strict-Transport-Security"
    return None


def public_checks(run: Run, public: str, production: bool) -> None:
    run.check("public /healthz", lambda: expect(get(f"{public}/healthz"), 200))

    def home() -> str | None:
        r = get(f"{public}/")
        if (p := expect(r, 200)) is not None:
            return p
        text = r.body.decode("utf-8")
        if "Track a delivery" not in text or 'action="/track"' not in text:
            return "landing page content missing"
        return web_headers(r, production)

    run.check("public landing page and headers", home)

    def bad_link() -> str | None:
        r = get(f"{public}/t/{BAD_TOKEN}")
        if (p := expect(r, 200)) is not None:
            return p
        if "not valid or has expired" not in r.body.decode("utf-8"):
            return "unknown link not explained"
        if "no-store" not in r.header("cache-control"):
            return "tracking page may be cached"
        if r.header("referrer-policy") != "no-referrer":
            return "tracking page sends a referrer"
        return None

    run.check("public tracking page: unknown link, private headers", bad_link)


def admin_checks(run: Run, admin: str, production: bool) -> None:
    def login() -> str | None:
        r = get(f"{admin}/login")
        return expect(r, 200) or web_headers(r, production)

    run.check("admin login page and headers", login)

    def protected() -> str | None:
        r = get(f"{admin}/drivers")
        if r.status not in (302, 303, 307, 308):
            return f"HTTP {r.status}, expected a redirect to login"
        location = r.header("location")
        if "/login" not in location:
            return f"redirects to {location!r}"
        internal = ("0.0.0.0", "localhost", "127.0.0.1")  # noqa: S104 - looked for, not bound
        if location.startswith("http") and any(h in location for h in internal):
            return f"redirect uses an internal host: {location}"
        return None

    run.check("admin pages need a session", protected)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--api", required=True)
    parser.add_argument("--public")
    parser.add_argument("--admin")
    parser.add_argument(
        "--production",
        action="store_true",
        help="also require HTTPS, HSTS, docs off, support phone and approved legal texts",
    )
    args = parser.parse_args(argv)
    urls = [u for u in (args.api, args.public, args.admin) if u]
    if args.production and any(not u.startswith("https://") for u in urls):
        print("FAIL production URLs must use https://")
        return 1
    run = Run()
    api_checks(run, args.api.rstrip("/"), args.production)
    if args.public:
        public_checks(run, args.public.rstrip("/"), args.production)
    if args.admin:
        admin_checks(run, args.admin.rstrip("/"), args.production)
    print(f"\n{run.passed} passed, {len(run.failures)} failed")
    return 1 if run.failures else 0


if __name__ == "__main__":
    sys.exit(main())
