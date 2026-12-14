"""Create .env from .env.example with a fresh JWT secret and your demo password.

    python scripts\\init_env.py            # asks for the demo password (input hidden)

Uses only the Python standard library, so it works before any `pip install`. Refuses to
overwrite an existing .env. The secret is random per machine and never committed.
"""

from __future__ import annotations

import getpass
import re
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def render(template: str, jwt_secret: str, demo_password: str) -> str:
    def setkey(text: str, key: str, value: str) -> str:
        line = f"{key}={value}"
        pattern = re.compile(rf"^{key}=.*$", re.MULTILINE)
        if pattern.search(text):
            return pattern.sub(lambda _: line, text, count=1)
        return text.rstrip("\n") + f"\n{line}\n"

    out = setkey(template, "EM_JWT_SECRET", jwt_secret)
    return setkey(out, "EM_DEMO_PASSWORD", demo_password)


def main() -> int:
    env, example = ROOT / ".env", ROOT / ".env.example"
    if env.exists():
        print(".env already exists; edit it by hand or delete it first.")
        return 1
    pw = getpass.getpass("Demo password for the synthetic accounts (10+ characters): ")
    if len(pw) < 10 or any(c in pw for c in "\r\n#"):
        print("Use at least 10 characters, without '#' or line breaks.")
        return 1
    env.write_text(render(example.read_text("utf-8"), secrets.token_urlsafe(48), pw), "utf-8")
    print("Wrote .env (JWT secret generated, demo password set). Keep it out of git.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
