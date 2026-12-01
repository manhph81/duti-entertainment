"""Create the secrets of the local docker compose stack once; never overwrite them.

These values exist only on this machine for the `compose` profile. AWS uses Secrets Manager.
- `docker compose up` (ADR-0037): the `init` container calls ensure_dir() on the `duti-secrets` volume — nothing to run
  on the host first.
- `make compose-secrets` (older flow, ADR-0015 §2): .compose/ in the repo (gitignored + dockerignored).
"""
from __future__ import annotations

import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def ensure_dir(d: Path, shared: bool = False) -> list[str]:
    """postgres_password / database_url / service_token in `d`, made once.

    shared=True (the compose volume): readable by every container of the stack (postgres runs as uid 70, the app as
    10001) — the volume is reachable only from containers that mount it and from root on the host."""
    d.mkdir(mode=0o755 if shared else 0o700, parents=True, exist_ok=True)
    if shared:
        d.chmod(0o755)
    made = []
    pw_file = d / "postgres_password"
    if not pw_file.exists():
        pw_file.write_text(secrets.token_urlsafe(24))
        made.append(pw_file.name)
    pw_file.chmod(0o644 if shared else 0o600)
    url_file = d / "database_url"
    if not url_file.exists():
        password = pw_file.read_text().strip()
        url_file.write_text("postgresql://" + f"duti:{password}@postgres:5432/duti")
        made.append(url_file.name)
    url_file.chmod(0o644)                                   # inside 0o700 .compose/: container user 10001 reads /run/secrets/*
    svc_file = d / "service_token"
    if not svc_file.exists():
        svc_file.write_text(secrets.token_urlsafe(32))
        made.append(svc_file.name)
    svc_file.chmod(0o644)
    return made


def ensure(root: Path = ROOT) -> list[str]:
    return ensure_dir(root / ".compose")


if __name__ == "__main__":
    made = ensure()
    print(f"compose secrets: {', '.join(made) if made else 'already present'} (.compose/, not committed)")
    sys.exit(0)
