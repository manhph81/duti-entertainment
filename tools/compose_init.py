"""One-shot `init` container of `docker compose up` (ADR-0037, ADR-0038): prepare the data, then exit 0.

1. secrets of the local stack on the `duti-secrets` volume (tools/compose_secrets.py, made once, never overwritten);
2. folders of the `duti-data` volume: state/ (publish tokens DUTI_TOKENS_FILE, studio.local.yaml STUDIO_LOCAL_CONFIG);
3. `projects/` and `library/` are the source's own folders, bind-mounted (ADR-0038): the same data as the native studio
   (./run.sh). They are only checked — the app user must be able to write them — and `projects/` is handed over only
   when Docker has just made it (a new machine without the folder: owned by root);
4. map data of the cartoons (library/animation/maps/, ADR-0053 K3): fetched once, a warning when there is no network.

Runs as root (compose `user: "0:0"`) on a read-only root filesystem and hands the volumes to the app user — the host
user DUTI_UID / DUTI_GID (default 1000:1000, the first user of WSL2; macOS Docker Desktop lets any uid write a bind
mount). Exits 1 with a hint when that user cannot write `projects/` (a Linux host user that is not 1000).
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import compose_secrets  # noqa: E402

DATA_DIRS = ("state",)
DEFAULT_ID = 1000


def app_ids(env: dict[str, str] | None = None) -> tuple[int, int]:
    """uid / gid the app containers run as (compose `user: ${DUTI_UID:-1000}:${DUTI_GID:-1000}`)."""
    env = os.environ if env is None else env

    def read(name: str) -> int:
        raw = (env.get(name) or "").strip()
        return int(raw) if raw.isdigit() else DEFAULT_ID

    return read("DUTI_UID"), read("DUTI_GID")


def _is_root() -> bool:
    return hasattr(os, "geteuid") and os.geteuid() == 0


def hand_over(path: Path, recursive: bool, uid: int = DEFAULT_ID, gid: int = DEFAULT_ID) -> None:
    """chown path (and, if recursive, everything under it) to the app user — only when running as root."""
    if not _is_root():
        return
    items = [path, *path.rglob("*")] if recursive else [path]
    for p in items:
        if not p.is_symlink():
            os.chown(p, uid, gid)


def claim_if_new(path: Path, uid: int, gid: int) -> bool:
    """A bind-mounted folder Docker just made is root-owned: give it to the app user. A folder with an owner (the
    host user's projects/) is never touched. Returns True when it was handed over."""
    path.mkdir(parents=True, exist_ok=True)
    if _is_root() and path.stat().st_uid == 0 and uid != 0:
        os.chown(path, uid, gid)
        return True
    return False


def can_write_as(path: Path, uid: int, gid: int) -> bool:
    """Can uid:gid make a file in path? Tried for real in a child that drops to that user (permissions of a bind mount
    differ by host: WSL2 keeps the Linux owner, macOS Docker Desktop lets anyone write)."""
    if not _is_root() or not hasattr(os, "fork"):
        return os.access(path, os.W_OK)
    pid = os.fork()
    if pid == 0:                                         # child: never returns
        code = 1
        try:
            os.setgroups([])
            os.setgid(gid)
            os.setuid(uid)
            with tempfile.NamedTemporaryFile(dir=path, prefix=".duti-write-check-"):
                pass
            code = 0
        except BaseException:  # noqa: BLE001 — any failure means "cannot write"
            code = 1
        finally:
            os._exit(code)
    _, status = os.waitpid(pid, 0)
    return os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--secrets", type=Path, default=Path("/var/lib/duti-secrets"))
    ap.add_argument("--data", type=Path, default=Path("/var/lib/duti"))
    ap.add_argument("--projects", type=Path, default=Path("/var/lib/duti/projects"))
    ap.add_argument("--library", type=Path, default=Path("/app/library"))
    ap.add_argument("--models", type=Path, default=Path("/app/models"))   # volume duti-models (ADR-0040)
    a = ap.parse_args(argv)
    uid, gid = app_ids()

    made = compose_secrets.ensure_dir(a.secrets, shared=True)
    hand_over(a.secrets, recursive=True, uid=uid, gid=gid)          # a few small files
    print(f"init: secrets {', '.join(made) if made else 'đã có'}", flush=True)
    a.data.mkdir(parents=True, exist_ok=True)
    hand_over(a.data, recursive=False, uid=uid, gid=gid)
    for name in DATA_DIRS:
        (a.data / name).mkdir(parents=True, exist_ok=True)
        hand_over(a.data / name, recursive=True, uid=uid, gid=gid)   # tokens.env, studio.local.yaml
    print(f"init: dữ liệu riêng của Docker {a.data} ({', '.join(DATA_DIRS)})", flush=True)
    if a.models.is_dir():                     # gói + model tải lần đầu dùng (ADR-0040): của user app, cả khi DUTI_UID đổi
        st = a.models.stat()
        if (st.st_uid, st.st_gid) != (uid, gid):
            hand_over(a.models, recursive=True, uid=uid, gid=gid)
            print(f"init: {a.models} → {uid}:{gid}", flush=True)

    if claim_if_new(a.projects, uid, gid):
        print(f"init: {a.projects} mới tạo → giao cho {uid}:{gid}", flush=True)
    for shared in (a.projects, a.library):
        if not can_write_as(shared, uid, gid):
            print(f"init: ✘ user {uid}:{gid} không ghi được {shared} (thư mục của source, dùng chung với studio "
                  f"native). Ghi uid / gid của bạn vào .env rồi chạy lại:\n"
                  f"  echo \"DUTI_UID=$(id -u)\" >> .env && echo \"DUTI_GID=$(id -g)\" >> .env && docker compose up -d",
                  file=sys.stderr, flush=True)
            return 1
    print(f"init: projects/ + library/ của source dùng chung với studio native (user {uid}:{gid})", flush=True)
    ensure_maps(a.library, uid, gid)
    return 0


MAPS_TIMEOUT = 300


def ensure_maps(library: Path, uid: int, gid: int, run=subprocess.run) -> bool:
    """Map data of the cartoons' "map" background (ADR-0053 K3, services/media/maps.py): fetched once into
    library/animation/maps/ — like the native ./run.sh. No network → a warning only: the studio still starts, a plan
    with a map scene is held by its QA with the command to run. STUDIO_SKIP_MAPS=1 skips it."""
    if os.environ.get("STUDIO_SKIP_MAPS") == "1":
        print("init: bản đồ — bỏ qua (STUDIO_SKIP_MAPS=1)", flush=True)
        return False
    folder = library / "animation" / "maps"
    try:
        done = run([sys.executable, "-m", "services.media.maps", "ensure"], cwd=ROOT, timeout=MAPS_TIMEOUT,
                   capture_output=True, text=True)
        ok = done.returncode == 0
        tail = ((done.stdout or "") + (done.stderr or "")).strip().splitlines()[-1:] or [""]
    except (OSError, subprocess.TimeoutExpired) as exc:
        ok, tail = False, [str(exc)]
    if folder.is_dir():
        hand_over(folder, recursive=True, uid=uid, gid=gid)     # made as root: the app user (and ./run.sh) owns it
    if ok:
        print(f"init: bản đồ {tail[0]}", flush=True)
    else:
        print(f"init: ⚠ chưa tải được bản đồ (mạng?) — studio vẫn chạy, cảnh bản đồ chờ tới khi có. Thử lại: "
              f"docker compose run --rm --no-deps init · {tail[0]}", flush=True)
    return ok


if __name__ == "__main__":
    sys.exit(main())
