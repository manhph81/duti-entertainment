"""Create the secrets of the local docker compose stack (.compose/, ADR-0015 §2) once; never overwrite them.

These values exist only on this machine for the `compose` profile. AWS uses Secrets Manager.
"""
from __future__ import annotations

import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def ensure(root: Path = ROOT) -> list[str]:
    d = root / ".compose"
    d.mkdir(mode=0o700, exist_ok=True)
    made = []
    pw_file = d / "postgres_password"
    if not pw_file.exists():
        pw_file.write_text(secrets.token_urlsafe(24))
        pw_file.chmod(0o600)
        made.append(pw_file.name)
    url_file = d / "database_url"
    if not url_file.exists():
        password = pw_file.read_text().strip()
        url_file.write_text("postgresql://" + f"duti:{password}@postgres:5432/duti")
        url_file.chmod(0o600)
        made.append(url_file.name)
    return made


if __name__ == "__main__":
    made = ensure()
    print(f"compose secrets: {', '.join(made) if made else 'already present'} (.compose/, not committed)")
    sys.exit(0)
