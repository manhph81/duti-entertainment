"""Heavy studio processes that the running gateway does not own (web UI → Trạng thái: list + "Dừng").

A gateway that stops (Ctrl+C, crash, host restart) can leave its assets.sh / render.sh / ACE-Step / mflux children
running: they keep the GPU, keep writing the job folder, and the next gateway starts the same step again beside them
(2 × ACE-Step on a 6 GB card → out of memory). They are found by command line and parent chain (`ps`, the same flags on
macOS and Linux) — nothing has to be registered while they run.

kind "orphan":   adopted by init / systemd / launchd → its gateway is gone.
kind "external": started by hand in a terminal (./scripts/assets.sh 0016) → shown too, it uses the GPU all the same.
"""

from __future__ import annotations

import os
import re
import signal
import subprocess
import time
from pathlib import Path

from libs.platform import PROJECT_ROOT

SCRIPTS = {"assets.sh": "Tạo giọng · ảnh · nhạc (assets.sh)", "render.sh": "Render (render.sh)",
           "character_lora.sh": "LoRA nhân vật (character_lora.sh)"}
TOOLS = {"music": "Nhạc AI (services.media.music)", "images": "Ảnh AI (services.media.images)",
         "tts": "Giọng đọc (services.media.tts)", "compose": "Render (services.media.compose)"}
SHELLS = {"bash", "sh", "zsh", "dash"}
ADOPTERS = {"init", "systemd", "launchd"}       # who takes a child whose parent died (WSL: /init, Linux, macOS)
JOB_RE = re.compile(r"(?<![\d.])(\d{4})(?![\d.])")


_SCAN = {"ok": True}       # did the last scan() read `ps`? (False: ps missing / timed out — "no orphan" is unknown)


def last_scan_ok() -> bool:
    """False when the last scan() could not run `ps`: an empty list then means "unknown", not "nothing runs"."""
    return _SCAN["ok"]


def _ps() -> list[dict] | None:
    """→ rows, or None when `ps` could not run (not the same as no process)."""
    try:
        out = subprocess.run(["ps", "-A", "-ww", "-o", "pid=,ppid=,pgid=,etime=,command="],
                             capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    rows = []
    for ln in out.splitlines():
        parts = ln.split(None, 4)
        if len(parts) == 5 and parts[0].isdigit() and parts[1].isdigit():
            rows.append({"pid": int(parts[0]), "ppid": int(parts[1]), "pgid": int(parts[2]) if parts[2].isdigit() else 0,
                         "etime": parts[3], "command": parts[4]})
    return rows


def _what(cmd: str) -> tuple[str, bool] | None:
    """What the process RUNS (its argv), not any text in it: a shell whose -c text mentions ./scripts/assets.sh is not
    assets.sh. → (label, uses GPU) for a studio script / tool, ACE-Step or mflux; None otherwise."""
    t = cmd.split()
    if not t:
        return None
    prog = Path(t[0]).name
    script = t[1] if prog in SHELLS and len(t) > 1 else t[0]
    m = re.fullmatch(r"(?:.*/)?scripts/([a-z_]+\.sh)", script)
    if m and m.group(1) in SCRIPTS:
        return SCRIPTS[m.group(1)], True
    if prog.startswith("python") or prog == "uv":
        for i, x in enumerate(t[:8]):
            if x == "-m" and i + 1 < len(t):
                tm = re.fullmatch(r"(?:services\.media|studio\.tools)\.([a-z_]+)", t[i + 1])
                if tm and tm.group(1) in TOOLS:
                    return TOOLS[tm.group(1)], True
        if "ACE-Step" in t[0] or ("cli.py" in t[:5] and any(x.endswith("acestep.toml") for x in t)):
            return "ACE-Step (nhạc AI)", True
    if prog.startswith("mflux"):
        return "mflux (ảnh AI)", True
    return None


def scan(owner_pid: int | None = None, rows: list[dict] | None = None) -> list[dict]:
    """Process trees of studio work NOT under owner_pid (default: this process = the gateway).

    → [{pid, pgid, kind, what, job, etime, gpu, command, pids}] — one entry per tree (its top studio process)."""
    owner = owner_pid or os.getpid()
    rows = _ps() if rows is None else rows
    _SCAN["ok"] = rows is not None
    rows = rows or []
    by_pid = {r["pid"]: r for r in rows}

    def chain(pid: int) -> list[int]:
        out, seen = [], set()
        while pid in by_pid and pid not in seen and pid > 1:
            seen.add(pid)
            out.append(pid)
            pid = by_pid[pid]["ppid"]
        return out

    ours = {r["pid"]: _what(r["command"]) for r in rows}
    ours = {p: w for p, w in ours.items() if w}
    found = []
    for pid, (label, gpu) in ours.items():
        up = chain(pid)
        if owner in up or (pid == owner):
            continue                                            # the gateway's own child (runner step / UI task)
        parent = by_pid[pid]["ppid"]
        if parent in ours and owner not in chain(parent):
            continue                                            # not the top of its tree: reported with the top
        tree = [r["pid"] for r in rows if pid in chain(r["pid"])]
        cmds = " ".join(by_pid[p]["command"] for p in tree)
        pcmd = by_pid.get(parent, {}).get("command", "")
        adopter = parent == 1 or Path(pcmd.split()[0] if pcmd else "").name in ADOPTERS
        job = JOB_RE.search(by_pid[pid]["command"]) or JOB_RE.search(cmds)
        found.append({"pid": pid, "pgid": by_pid[pid]["pgid"], "kind": "orphan" if adopter else "external",
                      "what": label, "job": job.group(1) if job else None, "etime": by_pid[pid]["etime"],
                      "gpu": gpu or any(_what(by_pid[p]["command"]) and _what(by_pid[p]["command"])[1] for p in tree),
                      "command": by_pid[pid]["command"][:300], "pids": sorted(tree),
                      "children": [_what(by_pid[p]["command"])[0] for p in tree if p != pid and _what(by_pid[p]["command"])]})
    return sorted(found, key=lambda x: x["pid"])


def jobs_busy(owner_pid: int | None = None) -> set[str]:
    """Jobs a process outside this gateway still works on — the runner must not start their step a second time."""
    return {o["job"] for o in scan(owner_pid) if o["job"]}


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def stop(pid: int, grace_s: float = 8.0, owner_pid: int | None = None) -> dict:
    """Stop ONE tree from scan() (never an arbitrary pid): TERM to every process of it, KILL what is left after grace_s.

    TERM to the top only is not enough: ACE-Step sits behind `uv run` and ignores its parent going away."""
    item = next((o for o in scan(owner_pid) if o["pid"] == pid), None)
    if not item:
        raise ValueError(f"Không có tiến trình studio ngoài gateway với pid {pid} (đã dừng, hoặc do gateway quản lý)")
    for p in reversed(item["pids"]):                            # children first: they hold the GPU
        try:
            os.kill(p, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
    end = time.time() + grace_s
    while time.time() < end and any(_alive(p) for p in item["pids"]):
        time.sleep(0.2)
    killed = [p for p in item["pids"] if _alive(p)]
    for p in killed:
        try:
            os.kill(p, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    forget()
    return {**item, "stopped": True, "forced": killed}


def music_trees(job: str, rows: list[dict] | None = None) -> list[list[int]]:
    """Process trees making the AI music of ONE job — `services.media.music <job>` (→ uv → ACE-Step cli.py), or an
    ACE-Step whose toml is in projects/<job>/ — the gateway's own children too. → [[top pid, …descendants]]."""
    rows = (_ps() if rows is None else rows) or []          # ps failed: no tree found (nothing is stopped)
    by_pid = {r["pid"]: r for r in rows}
    mine =re.compile(rf"(?<![\d.]){re.escape(job)}(?![\d.])")

    def is_music(r: dict) -> bool:
        w = _what(r["command"])
        if not w or w[0] not in (TOOLS["music"], "ACE-Step (nhạc AI)"):
            return False
        return bool(mine.search(r["command"])) if w[0] == TOOLS["music"] else f"/{job}/" in r["command"]

    def chain(pid: int) -> list[int]:
        out, seen = [], set()
        while pid in by_pid and pid not in seen and pid > 1:
            seen.add(pid)
            out.append(pid)
            pid = by_pid[pid]["ppid"]
        return out

    music = {r["pid"] for r in rows if is_music(r)}
    tops = [p for p in music if not any(a in music for a in chain(p)[1:])]
    return [[top, *[r["pid"] for r in rows if r["pid"] != top and top in chain(r["pid"])]] for top in sorted(tops)]


def stop_music(job: str, grace_s: float = 8.0, rows: list[dict] | None = None) -> list[int]:
    """Stop the AI music of a job (web UI “Dừng nhạc AI → nhạc thư viện”): TERM children first (ACE-Step holds the GPU
    and ignores `uv run` going away), KILL what is left after grace_s. assets.sh goes on with the next step. → pids."""
    pids = [p for tree in music_trees(job, rows) for p in reversed(tree)]
    for p in pids:
        try:
            os.kill(p, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
    end = time.time() + grace_s
    while time.time() < end and any(_alive(p) for p in pids):
        time.sleep(0.2)
    for p in pids:
        if _alive(p):
            try:
                os.kill(p, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
    forget()
    return pids


_CACHE: dict[str, tuple[float, list[dict]]] = {}


def cached(ttl_s: float = 5.0) -> list[dict]:
    """scan() at most every ttl_s — the runner / task ticks and the status poll call it every few seconds."""
    hit = _CACHE.get("scan")
    if hit and time.time() - hit[0] < ttl_s:
        return hit[1]
    items = scan()
    _CACHE["scan"] = (time.time(), items)
    return items


def forget() -> None:
    _CACHE.pop("scan", None)


def gpu_busy() -> bool:
    """A process outside the gateway uses the GPU (services/orchestrator/gpu.py only knows the gateway's own work)."""
    return any(o["gpu"] for o in cached())
