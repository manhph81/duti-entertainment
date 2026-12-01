from pathlib import Path

import pytest

from libs.platform import platform as plat


def test_detect_macos():
    assert plat.detect(system="Darwin") == "macos"


def test_detect_wsl(tmp_path: Path):
    proc = tmp_path / "version"
    proc.write_text("Linux version 5.15.153.1-microsoft-standard-WSL2 (gcc ...)", encoding="utf-8")
    assert plat.detect(system="Linux", proc_version=proc) == "wsl"


def test_detect_plain_linux(tmp_path: Path):
    proc = tmp_path / "version"
    proc.write_text("Linux version 6.8.0-45-generic (buildd@lcy02)", encoding="utf-8")
    assert plat.detect(system="Linux", proc_version=proc) == "linux"


def test_detect_linux_without_proc(tmp_path: Path):
    assert plat.detect(system="Linux", proc_version=tmp_path / "missing") == "linux"


def test_detect_native_windows_rejected():
    with pytest.raises(RuntimeError, match="WSL2"):
        plat.detect(system="Windows")


@pytest.mark.parametrize(
    ("setting", "cuda", "expected"),
    [("auto", True, "cuda"), ("auto", False, "cpu"), ("cpu", True, "cpu"), ("CUDA", False, "cuda")],
)
def test_tts_device(setting, cuda, expected):
    assert plat.tts_device(setting, cuda_available=cuda) == expected


def test_tts_device_rejects_unknown():
    with pytest.raises(ValueError):
        plat.tts_device("mps", cuda_available=False)


def test_wsl_windows_path_home():
    assert (
        plat.wsl_windows_path("/home/an/AI-film-studio/projects/0042/final.mp4", "Ubuntu")
        == r"\\wsl.localhost\Ubuntu\home\an\AI-film-studio\projects\0042\final.mp4"
    )


def test_wsl_windows_path_mounted_drive():
    assert plat.wsl_windows_path("/mnt/d/videos/final.mp4", "Ubuntu") == r"D:\videos\final.mp4"


def test_to_host_path_is_none_off_wsl(tmp_path: Path):
    assert plat.to_host_path(tmp_path, current="macos") is None


def test_data_dir_env_override(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    assert plat.data_dir() == tmp_path.resolve()


def test_data_dir_hosted_default_when_empty(monkeypatch):
    monkeypatch.setenv("DUTI_PROFILE", "hosted")
    monkeypatch.setenv("STUDIO_DATA_DIR", "")
    assert plat.data_dir() == Path("/var/lib/duti/projects").resolve()      # macOS: /var is a link to /private/var


def test_data_dir_local_default_when_empty(monkeypatch):
    from libs.platform import PROJECT_ROOT

    monkeypatch.setenv("DUTI_PROFILE", "local")
    monkeypatch.setenv("STUDIO_DATA_DIR", " ")
    assert plat.data_dir() == (PROJECT_ROOT / "projects").resolve()


def test_machine_env_from_dotenv(tmp_path: Path):
    from libs.platform import load_machine_env
    env_file = tmp_path / ".env"
    env_file.write_text("STUDIO_DATA_DIR=/data/studio\nTTS_DEVICE=\nIMAGE_LOW_RAM='1'\nHF_TOKEN=hf_secret\n"
                        "STUDIO_FONT=/from/dotenv.ttf\n# STUDIO_MUSIC_DIR=/x\n", encoding="utf-8")
    environ = {"STUDIO_FONT": "/from/shell.ttf"}
    applied = load_machine_env(env_file, environ)
    assert applied == {"STUDIO_DATA_DIR": "/data/studio", "IMAGE_LOW_RAM": "1"}
    assert environ["STUDIO_FONT"] == "/from/shell.ttf"                  # shell env wins
    assert "HF_TOKEN" not in environ and "TTS_DEVICE" not in environ   # never secrets; empty value ignored
    assert load_machine_env(tmp_path / "missing.env", {}) == {}


def test_temporal_config_comes_from_dotenv_and_the_threads_switch_is_gone(tmp_path: Path):
    """Temporal ports and remote endpoint config come from .env; API keys remain secrets. ADR-0030 removes the
    DUTI_ORCHESTRATOR machine key because the studio always runs Temporal."""
    from libs.platform import MACHINE_KEYS, load_machine_env
    env_file = tmp_path / ".env"
    env_file.write_text("DUTI_ORCHESTRATOR=threads\nDUTI_TEMPORAL_PORT=17233\n"
                        "TEMPORAL_ADDRESS=temporal.example:7233\nTEMPORAL_NAMESPACE=duti-prod\n", encoding="utf-8")
    environ: dict[str, str] = {}
    assert load_machine_env(env_file, environ) == {
        "DUTI_TEMPORAL_PORT": "17233",
        "TEMPORAL_ADDRESS": "temporal.example:7233",
        "TEMPORAL_NAMESPACE": "duti-prod",
    }
    assert "DUTI_ORCHESTRATOR" not in MACHINE_KEYS


@pytest.mark.parametrize(("raw", "warns"), [("", False), ("0", False), ("3", False), ("ba", True), ("-1", True), ("2.5", True)])
def test_daily_limit_warning(monkeypatch, raw, warns):
    from libs.platform import daily_limit, daily_limit_warning
    monkeypatch.setenv("STUDIO_MAX_VIDEOS_PER_DAY", raw)
    assert bool(daily_limit_warning()) is warns
    assert daily_limit() == (3 if raw == "3" else None)
