"""libs/platform/local_config.py + browse_roots (ADR-0035): per-machine settings the app writes."""

import pytest

from libs.contracts import animation as A
from libs.platform import local_config
from libs.platform.platform import browse_roots


def test_set_get_remove_only_allowed_keys():
    assert local_config.get("anim", "prompt_dir") is None
    local_config.set_value("anim", "prompt_dir", "/mnt/c/PROMPT")
    assert local_config.get("anim", "prompt_dir") == "/mnt/c/PROMPT"
    assert "Không commit" in local_config.path().read_text(encoding="utf-8")
    with pytest.raises(KeyError):
        local_config.set_value("publish", "token", "x")
    local_config.set_value("anim", "prompt_dir", None)
    assert local_config.read() == {}


def test_unreadable_file_means_nothing_set():
    local_config.path().write_text("anim: [not: a, map", encoding="utf-8")
    assert local_config.get("anim", "prompt_dir") is None


def test_prompt_dir_order_env_then_app_then_config(monkeypatch, tmp_path):
    assert A.prompt_dir_setting() == ("none", None) and A.prompt_dir() is None
    local_config.set_value("anim", "prompt_dir", str(tmp_path))
    assert A.prompt_dir_setting() == ("local", str(tmp_path)) and A.prompt_dir() == tmp_path
    monkeypatch.setenv("STUDIO_PROMPT_DIR", "/elsewhere")
    assert A.prompt_dir_setting() == ("env", "/elsewhere")


def test_browse_roots_per_platform(tmp_path):
    mnt = tmp_path / "mnt"
    for d in ("c", "d", "wsl", "wslg"):
        (mnt / d).mkdir(parents=True)
    wsl = browse_roots("wsl", mnt=mnt)
    assert [r["name"] for r in wsl] == ["Thư mục home", "Ổ C:", "Ổ D:"]
    vols = tmp_path / "Volumes"
    (vols / "Macintosh HD").mkdir(parents=True)
    assert [r["name"] for r in browse_roots("macos", volumes=vols)] == ["Thư mục home", "Macintosh HD"]
    assert len(browse_roots("linux")) == 1
