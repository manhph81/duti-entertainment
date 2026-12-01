"""Every macOS / WSL2 / Linux difference lives here (AGENTS.md rule 4.2).

Run `python -m libs.platform.platform` (or `make doctor`) to print an environment report.
"""

from __future__ import annotations

import functools
import os
import platform as _stdlib_platform
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Literal

from libs.platform import PROJECT_ROOT, capabilities

Platform = Literal["macos", "wsl", "linux"]

_PROC_VERSION = Path("/proc/version")


def detect(system: str | None = None, proc_version: Path = _PROC_VERSION) -> Platform:
    """Return the host platform. Native Windows is unsupported: run inside WSL2."""
    system = system or _stdlib_platform.system()
    if system == "Darwin":
        return "macos"
    if system == "Linux":
        try:
            if "microsoft" in proc_version.read_text(encoding="utf-8").lower():
                return "wsl"
        except OSError:
            pass
        return "linux"
    raise RuntimeError(
        f"Unsupported platform {system!r}. On Windows, run the studio inside WSL2 (Ubuntu)."
    )


def linux_kernel(system: str | None = None) -> bool:
    """Linux or WSL2, not macOS: where Docker Engine can run natively (no Docker Desktop VM in between)."""
    return (system or _stdlib_platform.system()) == "Linux"


def release_target(system: str | None = None, machine: str | None = None) -> tuple[str, str]:
    """(os, arch) of a Go-style release asset for this machine: darwin | linux × arm64 | amd64 (WSL2 = linux).
    Used to download native binaries such as the Temporal CLI (services/orchestrator/temporal_dev.py)."""
    system = system or _stdlib_platform.system()
    machine = (machine or _stdlib_platform.machine()).lower()
    os_name = {"Darwin": "darwin", "Linux": "linux"}.get(system)
    arch = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "amd64", "amd64": "amd64"}.get(machine)
    if not os_name or not arch:
        raise RuntimeError(f"No native build for {system} / {machine}. On Windows, run the studio inside WSL2 (Ubuntu).")
    return os_name, arch


def has_cuda() -> bool:
    """True when an NVIDIA GPU is usable (WSL2 uses the Windows driver's nvidia-smi)."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return False
    try:
        result = subprocess.run([exe, "-L"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and "GPU" in result.stdout


def tts_device(setting: str | None = None, cuda_available: bool | None = None) -> str:
    """Resolve TTS_DEVICE (auto|cpu|cuda) to a concrete device."""
    setting = (setting or os.environ.get("TTS_DEVICE") or "auto").strip().lower()
    if setting not in {"auto", "cpu", "cuda"}:
        raise ValueError(f"TTS_DEVICE must be auto, cpu or cuda, got {setting!r}")
    if setting != "auto":
        return setting
    if cuda_available is None:
        cuda_available = has_cuda()
    return "cuda" if cuda_available else "cpu"


def data_dir() -> Path:
    """Directory holding projects/<job-id>; hosted defaults to the writable container volume."""
    configured = os.environ.get("STUDIO_DATA_DIR", "").strip()
    if configured:
        path = Path(configured).expanduser()
    elif capabilities.profile() != "local":                     # hosted / compose: the container volume
        path = Path("/var/lib/duti/projects")
    else:
        path = PROJECT_ROOT / "projects"
    return path.resolve()


def local_path(p: str | Path, platform: str | None = None) -> Path:
    """A path typed the way the user sees it on their machine → this process's path: on WSL a Windows path
    "C:\\Users\\…" / "C:/Users/…" is /mnt/c/Users/…; elsewhere the path as given."""
    import re as _re
    s = str(p)
    m = _re.match(r"^([A-Za-z]):[\\/](.*)$", s)
    if m and (platform or detect()) == "wsl":
        return Path("/mnt") / m.group(1).lower() / m.group(2).replace("\\", "/")
    return Path(s)


def browse_roots(platform: str | None = None, mnt: Path = Path("/mnt"), volumes: Path = Path("/Volumes")) -> list[dict]:
    """Where the app's folder picker starts (ADR-0035): home, then the Windows drives on WSL (/mnt/c …) or the
    mounted disks on macOS (/Volumes/…). [{"name", "path"}]"""
    plat = platform or detect()
    # docker compose (ADR-0044): folders of the machine mounted into the container (DUTI_BROWSE_ROOTS, compose.yaml) first
    mounted = [Path(r) for r in (os.environ.get("DUTI_BROWSE_ROOTS") or "").split(os.pathsep) if r.strip()]
    out = [{"name": "Thư mục của máy" + (f" ({r.name})" if len(mounted) > 1 else ""), "path": str(r)}
           for r in mounted if r.is_dir()]
    out.append({"name": "Thư mục home", "path": str(Path.home())})
    try:
        if plat == "wsl" and mnt.is_dir():
            out += [{"name": f"Ổ {p.name.upper()}:", "path": str(p)} for p in sorted(mnt.iterdir())
                    if len(p.name) == 1 and p.name.isalpha() and p.is_dir()]
        elif plat == "macos" and volumes.is_dir():
            out += [{"name": p.name, "path": str(p)} for p in sorted(volumes.iterdir()) if p.is_dir()]
    except OSError:
        pass
    return out


def headless_chrome() -> tuple[Path, dict] | None:
    """HyperFrames' chrome-headless-shell (./scripts/anim.sh install) + the environment to start it: on Linux / WSL the
    system libraries the install fetched without sudo (models/hyperframes/syslibs) are put on LD_LIBRARY_PATH.
    None: not installed."""
    import platform as _pf
    base = Path.home() / ".cache" / "hyperframes" / "chrome"
    found = sorted(p for p in base.glob("**/chrome-headless-shell") if p.is_file()) if base.is_dir() else []
    if not found:
        return None
    env = dict(os.environ)
    libs = PROJECT_ROOT / "models" / "hyperframes" / "syslibs" / "root" / "usr" / "lib" / f"{_pf.machine()}-linux-gnu"
    if libs.is_dir():
        env["LD_LIBRARY_PATH"] = f"{libs}:{env['LD_LIBRARY_PATH']}" if env.get("LD_LIBRARY_PATH") else str(libs)
    return found[-1], env


def lan_ips() -> list[str]:
    """IPv4 addresses other devices of the LAN may use to reach this machine. On WSL2 the Windows host's addresses
    (WSL's own 172.x is NAT, not reachable from the LAN unless networkingMode=mirrored or a portproxy)."""
    import socket
    out: list[str] = []
    if detect() == "wsl" and shutil.which("powershell.exe"):
        try:
            r = subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                                "Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -notmatch "
                                "'vEthernet|Loopback|WSL' -and $_.IPAddress -notmatch '^169[.]' } | ForEach-Object IPAddress"],
                               capture_output=True, text=True, timeout=15)
            out = [x.strip() for x in r.stdout.splitlines() if x.strip()]
        except (OSError, subprocess.SubprocessError):
            out = []
    if not out:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("192.0.2.1", 9))          # TEST-NET: no packet is sent, only the route is chosen
            out = [s.getsockname()[0]]
        except OSError:
            out = []
        finally:
            s.close()
    return [ip for ip in dict.fromkeys(out) if not ip.startswith("127.")]


def own_ip() -> str:
    """This system's own outgoing IPv4 (on WSL2 NAT: the 172.x of the VM — what a Windows portproxy connects to)."""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]
    except OSError:
        return ""
    finally:
        s.close()


def lan_hint(port: int, listen: str) -> list[str]:
    """What run.sh prints so a phone / another computer on the LAN can open the UI (empty when only localhost)."""
    if listen.startswith("127."):
        return []
    lines = [f"🌐 Mạng LAN: http://{ip}:{port}/ui  (máy khác: đăng nhập bằng STUDIO_REMOTE_PASSWORD)" for ip in lan_ips()]
    if detect() == "wsl" and wsl_mirrored() and lines:
        lines.append("   (WSL mirrored: thử bằng điện thoại / máy khác cùng Wi-Fi — chính máy Windows gọi IP LAN của mình thì "
                     "không vào được, trừ khi bật hostAddressLoopback trong .wslconfig)")
    if detect() == "wsl" and wsl_mirrored() and lines:
        lines += [
            "   Điện thoại chưa vào được? Firewall của Windows cũng phải mở cổng (mirrored gộp luật của Windows). "
            "PowerShell (Admin), chỉ với Wi-Fi nhà:",
            "      Set-NetConnectionProfile -InterfaceAlias 'Wi-Fi' -NetworkCategory Private",
            f"      New-NetFirewallRule -DisplayName 'AI Film Studio {port}' -Direction Inbound -Protocol TCP -LocalPort {port} -Action Allow -Profile Private",
            f"      New-NetFirewallHyperVRule -Name AIFilmStudio{port} -DisplayName 'AI Film Studio {port}' -Direction Inbound "
            f"-VMCreatorId '{{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}}' -Protocol TCP -LocalPorts {port}   (nếu chưa có)",
        ]
    if detect() == "wsl" and not wsl_mirrored():
        lines += [
            "   WSL2 đang ở chế độ mạng NAT → máy khác CHƯA vào được. Chọn 1 cách (làm 1 lần, trên Windows):",
            "   A) Ổn định nhất: thêm vào %UserProfile%\\.wslconfig →  [wsl2]  networkingMode=mirrored",
            "      rồi PowerShell: wsl --shutdown, mở lại Ubuntu + ./run.sh; PowerShell (Admin) mở firewall:",
            f"      New-NetFirewallHyperVRule -Name AIFilmStudio{port} -DisplayName 'AI Film Studio {port}' -Direction Inbound "
            f"-VMCreatorId '{{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}}' -Protocol TCP -LocalPorts {port}",
            "   B) Giữ NAT — PowerShell (Admin); IP của WSL đổi sau khi khởi động lại máy → chạy lại dòng đầu:",
            f"      netsh interface portproxy add v4tov4 listenaddress=0.0.0.0 listenport={port} connectaddress={own_ip()} connectport={port}",
            f"      New-NetFirewallRule -DisplayName 'AI Film Studio {port}' -Direction Inbound -Protocol TCP -LocalPort {port} -Action Allow",
        ]
    return lines


def wsl_mirrored() -> bool:
    """WSL2 networkingMode=mirrored: WSL shares the Windows addresses, so 0.0.0.0 here is reachable from the LAN."""
    try:
        r = subprocess.run(["wslinfo", "--networking-mode"], capture_output=True, text=True, timeout=5)
        return r.stdout.strip().lower() == "mirrored"
    except (OSError, subprocess.SubprocessError):
        return False


def wsl_windows_path(posix_path: str | PurePosixPath, distro: str) -> str:
    """Pure translation of a WSL path to the path Windows Explorer opens.

    /mnt/c/Users/a/x.mp4 -> C:\\Users\\a\\x.mp4
    /home/a/x.mp4        -> \\\\wsl.localhost\\<distro>\\home\\a\\x.mp4
    """
    parts = PurePosixPath(posix_path).parts
    if len(parts) >= 3 and parts[1] == "mnt" and len(parts[2]) == 1:
        return str(PureWindowsPath(f"{parts[2].upper()}:\\", *parts[3:]))
    return "\\\\wsl.localhost\\" + "\\".join([distro, *parts[1:]])


def to_host_path(path: Path, current: Platform | None = None) -> str | None:
    """Windows-side path for a file when running in WSL2; None elsewhere."""
    if (current or detect()) != "wsl":
        return None
    path = Path(path).resolve()
    exe = shutil.which("wslpath")
    if exe:
        try:
            result = subprocess.run(
                [exe, "-w", str(path)], capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0 and result.stdout.strip():
                return result.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            pass
    distro = os.environ.get("WSL_DISTRO_NAME", "Ubuntu")
    return wsl_windows_path(path.as_posix(), distro)


def display_paths(path: Path) -> list[str]:
    """Paths to show the user (e.g. in LINE): native path, plus Windows path on WSL2."""
    paths = [str(Path(path).resolve())]
    host = to_host_path(path)
    if host:
        paths.append(host)
    return paths


def _tool_version(name: str) -> str:
    exe = shutil.which(name)
    if not exe:
        return "MISSING"
    try:
        out = subprocess.run([exe, "-version"], capture_output=True, text=True, timeout=10)
        first = (out.stdout or out.stderr).splitlines()
        return first[0] if first else exe
    except (OSError, subprocess.TimeoutExpired):
        return exe


@functools.cache
def has_ffmpeg_filter(name: str) -> bool:
    """Is this ffmpeg built with filter `name`? (subtitles = libass: Homebrew / Ubuntu ffmpeg yes, some static builds no)."""
    exe = shutil.which("ffmpeg")
    if not exe:
        return False
    try:
        out = subprocess.run([exe, "-hide_banner", "-filters"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    return any(len(p := line.split()) >= 2 and p[1] == name for line in out.splitlines())


def report() -> dict[str, str]:
    current = detect()
    root = PROJECT_ROOT
    info = {
        "platform": current,
        "python": sys.version.split()[0],
        "project_root": str(root),
        "data_dir": str(data_dir()),
        "ffmpeg": _tool_version("ffmpeg"),
        "ffprobe": _tool_version("ffprobe"),
        "libass": "yes" if has_ffmpeg_filter("subtitles") else "no — phụ đề karaoke của Lồng tiếng truyện cần ffmpeg có libass",
        "cuda": "yes" if has_cuda() else "no",
        "tts_device": tts_device(),
    }
    if current == "wsl":
        info["project_root_windows"] = to_host_path(root) or "?"
        if root.as_posix().startswith("/mnt/"):
            info["warning"] = "Repo is under /mnt/* (slow I/O). Move it to ~/ inside WSL."
    return info


def main() -> int:
    info = report()
    width = max(map(len, info))
    for key, value in info.items():
        print(f"{key:<{width}}  {value}")
    from libs.platform import daily_limit_warning
    warn = daily_limit_warning()
    if warn:
        print(f"\n⚠ {warn}")
    missing = [k for k in ("ffmpeg", "ffprobe") if info[k] == "MISSING"]
    if missing:
        print(f"\nMissing: {', '.join(missing)} — see docs/P0-RUNBOOK.md step 1.")
        return 1
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("platform", lambda _argv: main()))
