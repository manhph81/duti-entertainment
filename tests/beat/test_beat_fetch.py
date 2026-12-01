"""YouTube link → mp3 (services/beat/beat_fetch.py): only a video id goes to yt-dlp, one video, with limits."""
import stat

import pytest

from services.beat import beat_fetch as bf

VID = "dQw4w9WgXcQ"


@pytest.mark.parametrize("link", [
    VID, f"https://www.youtube.com/watch?v={VID}", f"https://youtube.com/watch?v={VID}&list=PL1&t=42s",
    f"youtu.be/{VID}", f"https://youtu.be/{VID}?si=abc", f"https://m.youtube.com/watch?v={VID}",
    f"https://music.youtube.com/watch?v={VID}&feature=share", f"https://www.youtube.com/shorts/{VID}",
    f"  https://www.youtube.com/live/{VID}  ",
])
def test_video_id_from_links(link):
    assert bf.video_id(link) == VID


@pytest.mark.parametrize("link", [
    "", "https://www.youtube.com/playlist?list=PL123", "https://www.youtube.com/@kenh", f"https://evil.com/watch?v={VID}",
    f"https://youtube.com.evil.com/watch?v={VID}", f"https://u:p@youtube.com/watch?v={VID}", f"ftp://youtube.com/watch?v={VID}",
    "https://youtu.be/short", f"https://www.youtube.com/watch?v={VID}x", "https://www.youtube.com/watch?v=--exec=rm-rf",
    f"file:///etc/passwd?v={VID}",
])
def test_bad_links_are_refused(link):
    with pytest.raises(bf.LinkError):
        bf.video_id(link)


def test_argv_is_one_canonical_video_with_limits(tmp_path, monkeypatch):
    monkeypatch.setattr(bf.shutil, "which", lambda n: "/usr/bin/node" if n == "node" else None)
    a = bf.argv(tmp_path / "yt-dlp", VID, tmp_path)
    assert a[-2:] == ["--", f"https://www.youtube.com/watch?v={VID}"]             # nothing after "--" but the rebuilt URL
    assert "--no-playlist" in a and "--no-config" in a and f"duration <= {bf.MAX_S} & !is_live" in a
    assert a[a.index("--audio-format") + 1] == "mp3" and a[a.index("--js-runtimes") + 1] == "node"
    monkeypatch.setattr(bf.shutil, "which", lambda n: "/usr/bin/deno" if n == "deno" else None)
    assert "--js-runtimes" not in bf.argv(tmp_path / "yt-dlp", VID, tmp_path)       # deno: yt-dlp finds it itself


def _fake(tmp_path, body: str):
    exe = tmp_path / "yt-dlp"
    exe.write_text("#!/usr/bin/env bash\n" + body, encoding="utf-8")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    return exe


def test_fetch_downloads_once_then_reuses(tmp_path, monkeypatch):
    out = tmp_path / "in"
    log = tmp_path / "calls"
    exe = _fake(tmp_path, f'echo "$@" >> "{log}"\nf="{out}/Song [{VID}].mp3"\necho "[download] 100%"\n: > "$f"\necho "$f"\n')
    monkeypatch.setattr(bf, "ytdlp", lambda: exe)
    f = bf.fetch(f"https://youtu.be/{VID}?si=x", out)
    assert f == out / f"Song [{VID}].mp3" and f.is_file()
    assert bf.fetch(VID, out) == f and len(log.read_text().splitlines()) == 1          # same video: not downloaded again


def test_fetch_failures(tmp_path, monkeypatch):
    monkeypatch.setattr(bf, "ytdlp", lambda: None)
    with pytest.raises(SystemExit, match="beat_trial.sh install"):
        bf.fetch(VID, tmp_path)
    monkeypatch.setattr(bf, "ytdlp", lambda: _fake(tmp_path, "echo 'ERROR: Private video' >&2\nexit 1\n"))
    with pytest.raises(SystemExit, match="Không tải được"):
        bf.fetch(VID, tmp_path / "x")
    with pytest.raises(bf.LinkError):
        bf.fetch("https://www.youtube.com/playlist?list=PL1", tmp_path)


def test_source_link_supports_facebook_reel():
    assert bf.source_link("https://www.facebook.com/reel/1096002183437375?s=y") == (
        "facebook", "1096002183437375", "https://www.facebook.com/reel/1096002183437375",
    )
    assert bf.source_link("m.facebook.com/reels/1096002183437375/")[2] == "https://www.facebook.com/reel/1096002183437375"
    with pytest.raises(bf.LinkError):
        bf.source_link("https://www.facebook.com/someuser/posts/123")
