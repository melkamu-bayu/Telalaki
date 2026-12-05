"""Create infra/docker/.env from .env.example with random local passwords.

Never overwrites an existing file. Local development only (DOC-18 §12).
"""

import pathlib
import secrets

ROOT = pathlib.Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "infra" / "docker" / ".env.example"
TARGET = ROOT / "infra" / "docker" / ".env"

if TARGET.exists():
    print(f"{TARGET.relative_to(ROOT)} already exists - left unchanged")
else:
    lines = []
    for line in EXAMPLE.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and value.startswith("change-me"):
            line = f"{key}={secrets.token_urlsafe(24)}"
        lines.append(line)
    TARGET.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{TARGET.relative_to(ROOT)} created with random local passwords")
