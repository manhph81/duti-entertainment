"""services/publish (PB1, docs/PUBLISH-PLAN.md): nội dung từng nền tảng, kiểm tra trước khi đăng, publish.json, token
trong .env, HTTP client. Không gọi mạng thật."""

import json
import os
import stat

import httpx
import pytest

import services.publish as pub
from services.publish import draft, facebook, http, preflight, record, tiktok, tokens, youtube
from libs.contracts.schemas import ArtifactInvalid
from services.publish import publish as cli

ALL_KEYS = [k for ks in tokens.APP_KEYS.values() for k in ks] + list(tokens.TOKEN_KEY.values())

CAPTIONS = """## Tiêu đề
Thức trắng 1 đêm: não bạn mất gì?

## Thông số
- Độ dài: 61.2s · 1080×1920

## Checklist trước khi đăng
- [ ] Bật **nhãn nội dung AI** trên TikTok, Facebook, YouTube.
- [ ] Nhạc nền: AI tạo bằng ACE-Step — không cần giấy phép.

## TikTok
1. TikTok một 🧠
2. TikTok hai 😵
3. TikTok ba
4. TikTok bốn
5. TikTok năm
Hashtags: #thuctrang #giacngu #genz

## Facebook Reels
1. Reels một. Tag bạn nhé!
2. Reels hai.
3. Reels ba.
4. Reels bốn.
5. Reels năm.
Hashtags: #thucdem #giacngu #kienthuc

## YouTube Shorts
1. Thức trắng 24h: não mất 10% ghi nhớ #Shorts
2. Tập trung chỉ còn 30% #Shorts
3. Ba #Shorts
4. Bốn #Shorts
5. Năm #Shorts

## Mô tả YouTube
Một đêm thức trắng làm não mất gì? Video có dùng giọng đọc / hình ảnh do AI tạo.
Hashtags: #shorts #giacngu #thieungu

## 5 CTA kéo comment
1. a
2. b
3. c
4. d
5. e

## Nguồn nghiên cứu
- x
"""


def _write_release(folder, captions_md=CAPTIONS, passed=True, duration=61.2):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "final.mp4").write_bytes(b"\0" * 1234)
    (folder / "captions.md").write_text(captions_md, encoding="utf-8")
    (folder / "render_report.json").write_text(json.dumps({
        "file": "final.mp4", "paths": [], "duration_s": duration, "width": 1080, "height": 1920, "frames": [],
        "checks": [{"name": "Thời lượng", "pass": passed}], "passed": passed}), encoding="utf-8")
    (folder / "qa").mkdir(exist_ok=True)
    (folder / "qa" / "captions_review.json").write_text(json.dumps({"passed": True, "issues": [], "warnings": []}),
                                                        encoding="utf-8")


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Isolated .env (all publish keys empty) + data dir with released job 0042."""
    for k in ALL_KEYS:
        monkeypatch.delenv(k, raising=False)
    envf = tmp_path / ".env"
    envf.write_text("# comment\nLINE_CHANNEL_SECRET=keepme\n", encoding="utf-8")
    monkeypatch.setattr(tokens, "env_file", lambda: envf)
    data = tmp_path / "data"
    monkeypatch.setenv("STUDIO_DATA_DIR", str(data))
    job = data / "0042"
    _write_release(job)
    (job / "release.json").write_text(json.dumps({"current": 1, "releases": [{"v": 1, "at": "2026-11-25T10:00:00",
                                                                               "by": "", "note": ""}], "draft": None}))
    monkeypatch.setattr(pub, "_override", None)
    return envf


def _connect_all(envf):
    lines = [f"{k}=val-{k.lower()}-123456" for k in ALL_KEYS]
    envf.write_text(envf.read_text() + "\n".join(lines) + "\n", encoding="utf-8")


def test_dry_run_takes_each_platform_text_from_captions(env):
    _connect_all(env)
    res = preflight.check("0042", list(pub.PLATFORMS), caption=2, confirmed=True)
    assert res["ok"], res
    assert res["release"] == 1
    yt = res["posts"]["youtube"]["post"]
    assert yt["title"] == "Tập trung chỉ còn 30% #Shorts"
    assert "Hashtags:" not in yt["text"] and "#giacngu" in yt["text"]            # label dropped, tags kept
    meta = res["posts"]["youtube"]["requests"][0]["json"]
    assert meta["status"] == {"privacyStatus": "private", "selfDeclaredMadeForKids": False,
                              "containsSyntheticMedia": True}
    assert meta["snippet"]["tags"] == ["shorts", "giacngu", "thieungu"]
    fb = res["posts"]["facebook"]["post"]
    assert fb["text"] == "Reels hai.\n\n#thucdem #giacngu #kienthuc"
    tt = res["posts"]["tiktok"]
    assert tt["post"]["mode"] == "inbox" and tt["post"]["text"] == "TikTok hai 😵 #thuctrang #giacngu #genz"
    assert tt["requests"][0]["json"] == {"source_info": {"source": "FILE_UPLOAD", "video_size": 1234,
                                                         "chunk_size": 1234, "total_chunk_count": 1}}
    assert any("dán trong app" in w for w in tt["warnings"])                     # inbox: caption is pasted by hand


def test_ai_label_is_not_a_box_to_tick_before_posting(env, tmp_path):
    """“Bật nhãn nội dung AI” / “Ghim comment” of captions.md cannot be done before the studio posts: they are not in
    the checklist to tick — the label is set by the API (YouTube, TikTok direct) or is a step on / after the post."""
    _connect_all(env)
    job = tmp_path / "data" / "0042"
    md = CAPTIONS.replace("- [ ] Bật **nhãn nội dung AI** trên TikTok, Facebook, YouTube.",
                          "- [ ] Bật **nhãn nội dung AI** trên TikTok, Facebook, YouTube. Do AI tạo: giọng đọc (vieneu · Trúc Ly), "
                          "8 ảnh minh hoạ (Z-Image).\n- [ ] Ghim comment chứa **Nguồn nghiên cứu** (mục cuối).")
    _write_release(job, md)
    res = preflight.check("0042", list(pub.PLATFORMS))
    assert not any("nhãn" in c.lower() or "Ghim" in c for c in res["checklist"])
    assert res["ai_label"] == {"made": "giọng đọc (vieneu · Trúc Ly), 8 ảnh minh hoạ (Z-Image)",
                               "platforms": {"youtube": "auto", "facebook": "manual", "tiktok": "app"}}
    assert any(a.startswith("Facebook Reels: bật nhãn") for a in res["after"]) and any("TikTok" in a for a in res["after"])
    assert any("Ghim comment" in a for a in res["after"]) and not any(a.startswith("YouTube") for a in res["after"])
    assert res["posts"]["youtube"]["requests"][0]["json"]["status"]["containsSyntheticMedia"] is True
    yt_only = preflight.check("0042", ["youtube"], confirmed=True)
    assert yt_only["ok"] and yt_only["ai_label"]["platforms"] == {"youtube": "auto"}      # nothing for the person to do


def test_blocks_until_app_keys_connection_and_checklist(env):
    res = preflight.check("0042", ["youtube"])
    assert not res["ok"]
    assert any("checklist" in b for b in res["blocks"]) and res["checklist"] == ["Nhạc nền: AI tạo bằng ACE-Step — không cần giấy phép."]
    assert any("Chưa có mã app" in b for b in res["posts"]["youtube"]["blocks"])
    env.write_text(env.read_text() + "YOUTUBE_CLIENT_ID=a\nYOUTUBE_CLIENT_SECRET=b\n")
    res = preflight.check("0042", ["youtube"], confirmed=True)
    [blk] = res["posts"]["youtube"]["blocks"]
    assert blk.startswith("Chưa kết nối tài khoản") and "connect youtube" in blk
    tokens.save_token("youtube", "refresh-abc-123")
    assert preflight.check("0042", ["youtube"], confirmed=True)["ok"]


def test_unfilled_music_licence_render_qa_and_length_block(env, tmp_path):
    _connect_all(env)
    job = tmp_path / "data" / "0042"
    _write_release(job, CAPTIONS.replace("không cần giấy phép.", "tác giả: ______ · giấy phép: ______"),
                   passed=False, duration=120)
    res = preflight.check("0042", list(pub.PLATFORMS), confirmed=True)
    assert any("giấy phép" in b for b in res["blocks"]) and any("QA render" in b for b in res["blocks"])
    assert any("tối đa 90s" in b for b in res["posts"]["facebook"]["blocks"])     # reels ≤ 90 s
    assert not any("tối đa" in b for b in res["posts"]["youtube"]["blocks"])      # shorts ≤ 180 s


def test_accepted_risk_lets_only_those_checks_pass(env, tmp_path):
    """“Chấp nhận rủi ro” (services/orchestrator/fixes.py accept): the length check the person accepted no longer blocks posting, the
    platforms that cannot take that length still do; another failed check (not accepted) still blocks."""
    _connect_all(env)
    job = tmp_path / "data" / "0042"
    _write_release(job, passed=False, duration=120)
    f = job / "render_report.json"
    rep = json.loads(f.read_text())
    rep["accepted"] = {"by": "human", "checks": ["Thời lượng"], "at": "2026-11-25T10:00:00"}
    f.write_text(json.dumps(rep))
    res = preflight.check("0042", list(pub.PLATFORMS), confirmed=True)
    assert not any("QA render" in b for b in res["blocks"]) and any("chấp nhận rủi ro" in w for w in res["warnings"])
    assert res["posts"]["youtube"]["ok"] and not res["posts"]["facebook"]["ok"]         # 120 s: Shorts yes, Reels no
    rep["checks"].append({"name": "Âm lượng", "pass": False})
    f.write_text(json.dumps(rep))
    res = preflight.check("0042", ["youtube"], confirmed=True)
    assert any("QA render chưa đạt: Âm lượng" in b for b in res["blocks"])               # not accepted → blocks


@pytest.mark.parametrize("duration, ok, long", [
    (179, {"youtube": True, "facebook": False, "tiktok": True}, set()),
    (600, {"youtube": True, "facebook": True, "tiktok": True}, {"youtube", "facebook"}),
    (700, {"youtube": True, "facebook": True, "tiktok": False}, {"youtube", "facebook"}),
    (3601, {"youtube": False, "facebook": False, "tiktok": False}, set()),
])
def test_long_story_limits_per_platform(env, tmp_path, duration, ok, long):
    """ADR-0050 §8: > 180 s (a 📖 story) → YouTube / Facebook as a normal video (≤ 3600 s), TikTok ≤ 600 s; ≤ 180 s
    stays Shorts (≤ 180) / Reels (≤ 90). Still 1080×1920."""
    _connect_all(env)
    _write_release(tmp_path / "data" / "0042", duration=duration)
    res = preflight.check("0042", list(pub.PLATFORMS), caption=2, confirmed=True)
    assert {p: r["ok"] for p, r in res["posts"].items()} == ok, res["posts"]
    warned = {p for p, r in res["posts"].items() if any("video thường" in w for w in r["warnings"])}
    assert warned == long
    assert all("long" not in r["post"] for r in res["posts"].values())                     # P-2: same post shape
    if duration == 600:
        assert "YouTube: video 600s > 3 phút → đăng dạng video thường (không phải Shorts)" in res["posts"]["youtube"]["warnings"]
        assert ("Facebook: video 600s > 3 phút → đăng dạng video thường trên Page (không phải Reels)"
                in res["posts"]["facebook"]["warnings"])
        yt = res["posts"]["youtube"]
        assert yt["post"]["title"] == "Tập trung chỉ còn 30%" and "#shorts" not in yt["post"]["text"].lower()
        assert "#giacngu" in yt["post"]["text"] and yt["requests"][0]["json"]["snippet"]["tags"] == ["giacngu", "thieungu"]
        assert [r["data"]["upload_phase"] for r in res["posts"]["facebook"]["requests"]] == ["start", "transfer", "finish"]
        assert all("graph-video.facebook.com/v26.0/" in r["url"] and r["url"].endswith("/videos")
                   for r in res["posts"]["facebook"]["requests"])
    if duration == 179:
        assert any("tối đa 90s" in b for b in res["posts"]["facebook"]["blocks"])           # Reels ≤ 90 s, unchanged
        assert res["posts"]["youtube"]["post"]["title"].endswith("#Shorts")
        assert res["posts"]["facebook"]["requests"][0]["url"].endswith("/video_reels")
    if duration == 3601:
        assert any("YouTube (video thường) nhận tối đa 3600s" in b for b in res["posts"]["youtube"]["blocks"])
        assert any("tối đa 600s" in b for b in res["posts"]["tiktok"]["blocks"])


def test_fix_options_agree_with_the_long_video_rule():
    """services/orchestrator/fixes.platforms (render QA “Thời lượng”) says the same as preflight (ADR-0050)."""
    from services.orchestrator import fixes
    short = {x["id"]: x for x in fixes.platforms(120)}
    assert short["shorts"] == {"id": "shorts", "label": "YouTube Shorts", "max_s": 180.0, "ok": True}
    assert short["reels"] == {"id": "reels", "label": "Facebook Reels", "max_s": 90.0, "ok": False}
    long = {x["id"]: x for x in fixes.platforms(700)}
    assert long["shorts"] == {"id": "shorts", "label": "YouTube (video thường)", "max_s": 3600.0, "ok": True}
    assert long["reels"]["label"] == "Facebook (video thường)" and long["reels"]["ok"] and not long["tiktok"]["ok"]
    assert not any(x["ok"] for x in fixes.platforms(3601))
    p = {"video_s": 200.0, "brief_s": 60}
    assert fixes._changes_kind(p, {"id": "shorts"}) and not fixes._changes_kind(p, {"id": "tiktok"})
    assert not fixes._changes_kind({"video_s": 650.0, "brief_s": 600}, {"id": "shorts"})


def test_no_shorts_keeps_other_tags():
    assert draft.no_shorts("Ba #Shorts") == "Ba"
    assert draft.no_shorts("Mô tả.\nHashtags: #shorts #giacngu") == "Mô tả.\nHashtags: #giacngu"
    assert draft.no_shorts("#ShortsDay vẫn giữ") == "#ShortsDay vẫn giữ"


def test_no_shorts_leaves_no_space_where_the_line_began_with_it():
    # #0054 (2026-12-09): the description's "Hashtags: #shorts …" line becomes "#shorts #a …" — YouTube showed " #a …"
    assert draft.no_shorts("Mô tả.\n#shorts #truyendaitap #phimngan") == "Mô tả.\n#truyendaitap #phimngan"
    assert draft.no_shorts("Câu một.\n  Câu thụt lề giữ nguyên") == "Câu một.\n  Câu thụt lề giữ nguyên"


def test_posts_the_release_while_a_draft_is_edited(env, tmp_path):
    _connect_all(env)
    job = tmp_path / "data" / "0042"
    _write_release(job / "releases" / "v1")
    _write_release(job, CAPTIONS.replace("Reels hai.", "Bản nháp đang sửa."))
    (job / "release.json").write_text(json.dumps({"current": 1, "releases": [{"v": 1, "at": "x", "by": "", "note": ""}],
                                                  "draft": {"v": 2, "from": 1, "at": "x", "by": "UI"}}))
    post = draft.build("0042", "facebook", caption=2)
    assert post.text.startswith("Reels hai.") and "releases/v1/final.mp4" in post.video.replace(os.sep, "/")


def test_unfinished_job_without_release_is_blocked(env, tmp_path):
    (tmp_path / "data" / "0042" / "release.json").unlink()
    res = preflight.check("0042", ["youtube"], confirmed=True)
    assert res["release"] is None and any("chưa có bản phát hành" in b for b in res["blocks"])


def test_same_release_twice_is_blocked_unless_again(env):
    _connect_all(env)
    post = record.add("0042", "youtube", 1, state="published", url="https://youtube.com/shorts/abc")
    res = preflight.check("0042", ["youtube"], confirmed=True)
    assert not res["ok"] and "youtube.com/shorts/abc" in res["posts"]["youtube"]["blocks"][-1]
    res = preflight.check("0042", ["youtube"], confirmed=True, again=True)
    assert res["ok"] and any("đăng lại" in w for w in res["posts"]["youtube"]["warnings"])
    record.update("0042", post["id"], state="failed", error="HTTP 500")
    assert preflight.check("0042", ["youtube"], confirmed=True)["ok"]           # a failed post does not block


def test_publish_json_is_validated_and_kept_on_bad_write(env, tmp_path):
    p = record.add("0042", "tiktok", 1, state="inbox", caption=1, title="", text="x", ai_label=False)
    assert record.load("0042")["posts"][0]["id"] == p["id"]
    before = record.path("0042").read_text()
    with pytest.raises(ArtifactInvalid):
        record.update("0042", p["id"], state="online")
    assert record.path("0042").read_text() == before
    with pytest.raises(ArtifactInvalid):
        record.add("0042", "youtube", 1, url="http://not-https")


def test_save_token_changes_only_its_line(env):
    env.write_text("# comment\nLINE_CHANNEL_SECRET=keepme\nYOUTUBE_REFRESH_TOKEN=old\n# tail", encoding="utf-8")
    tokens.save_token("youtube", "new-token-1")
    tokens.save_token("tiktok", "tt-token-2")
    assert env.read_text() == ("# comment\nLINE_CHANNEL_SECRET=keepme\nYOUTUBE_REFRESH_TOKEN=new-token-1\n# tail\n"
                               "TIKTOK_REFRESH_TOKEN=tt-token-2\n")
    assert stat.S_IMODE(env.stat().st_mode) == 0o600
    assert tokens.token("youtube") == "new-token-1"
    tokens.save_token("youtube", None)
    assert tokens.token("youtube") is None and "YOUTUBE_REFRESH_TOKEN=\n" in env.read_text()
    with pytest.raises(ValueError):
        tokens.save_token("facebook", "has space")
    assert not list(env.parent.glob(".env.*[!k]"))                              # no temp file left (only the .lock)


def test_status_and_cli_never_print_a_value(env, capsys):
    _connect_all(env)
    st = tokens.status()
    assert st["youtube"] == {"app": True, "missing": [], "connected": True}
    assert cli.main(["accounts"]) == 0
    cli.main(["post", "0042", "--dry-run", "--json", "--confirm-checklist"])
    out = json.dumps(st) + capsys.readouterr().out
    for k in ALL_KEYS:
        if k not in tokens.PUBLIC_KEYS:
            assert f"val-{k.lower()}-123456" not in out


def test_redact_hides_tokens_but_keeps_error_codes(env):
    _connect_all(env)
    text = ('{"error": {"code": 190, "message": "bad"}} Authorization: Bearer ya29.secret '
            'access_token=EAAB123&x=1 "refresh_token": "1//abc" val-youtube_client_secret-123456')
    out = http.redact(text)
    assert '"code": 190' in out
    for leak in ("ya29.secret", "EAAB123", "1//abc", "val-youtube_client_secret-123456"):
        assert leak not in out


def test_request_retries_then_raises_a_redacted_error(env):
    calls = []

    def handler(req):
        calls.append(req)
        if len(calls) < 3:
            return httpx.Response(503, headers={"Retry-After": "1"})
        return httpx.Response(200, json={"ok": True})

    waits = []
    with http.client(httpx.MockTransport(handler)) as c:
        assert http.request(c, "GET", "https://example.test/a", sleep=waits.append).json() == {"ok": True}
    assert waits == [1.0, 1.0]

    def bad(_req):
        return httpx.Response(400, text='{"error": "invalid", "access_token": "EAAsecret999"}')

    with http.client(httpx.MockTransport(bad)) as c, pytest.raises(http.PublishHTTPError) as exc:
        http.request(c, "POST", "https://graph.example.test/x?access_token=EAAsecret999", sleep=waits.append)
    assert exc.value.status == 400 and "EAAsecret999" not in str(exc.value) + exc.value.body
    assert len(waits) == 2                                                      # a 4xx is not retried


def test_interactive_calls_do_not_retry_and_time_out_soon(env):
    """A person waits on the web request (refresh / disconnect / cancel): one try, short timeouts — not minutes."""
    calls, waits = [], []

    def handler(req):
        calls.append(req)
        return httpx.Response(503, headers={"Retry-After": "120"})

    with http.interactive():
        with http.client(httpx.MockTransport(handler)) as c, pytest.raises(http.PublishHTTPError):
            http.request(c, "GET", "https://example.test/a", sleep=waits.append)
        assert http.client().timeout.read == http.TIMEOUT_INTERACTIVE.read
    assert len(calls) == 1 and waits == []
    assert http.client().timeout.read == http.TIMEOUT.read                      # outside: the task's long timeouts


def test_tiktok_chunks():
    MiB = tiktok.MiB
    assert tiktok.chunks(3 * MiB)["total_chunk_count"] == 1
    big = tiktok.chunks(35 * MiB)
    assert big["chunk_size"] == 10 * MiB and big["total_chunk_count"] == 3     # last chunk takes the rest (15 MB)
    with pytest.raises(ValueError):
        tiktok.chunks(0)


def test_schedule_youtube_private_facebook_window_tiktok_queue(env):
    _connect_all(env)
    import datetime as dt
    soon = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=3)).isoformat()
    res = preflight.check("0042", list(pub.PLATFORMS), at=soon, privacy={"youtube": "public"}, confirmed=True)
    assert res["ok"], res
    st = res["posts"]["youtube"]["requests"][0]["json"]["status"]
    assert st["privacyStatus"] == "private" and st["publishAt"] == soon
    fin = res["posts"]["facebook"]["requests"][2]["data"]
    assert fin["video_state"] == "SCHEDULED" and isinstance(fin["scheduled_publish_time"], int)
    assert any("máy và gateway phải đang bật" in w for w in res["posts"]["tiktok"]["warnings"])
    far = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=40)).isoformat()
    assert any("29 ngày" in b for b in preflight.check("0042", ["facebook"], at=far, confirmed=True)
               ["posts"]["facebook"]["blocks"])
    past = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5)).isoformat()
    assert any("ít nhất 15 phút" in b for b in preflight.check("0042", ["youtube"], at=past, confirmed=True)
               ["posts"]["youtube"]["blocks"])


def test_naive_time_uses_studio_timezone():
    when = draft.parse_at("2026-11-26T19:00:00")
    assert when.utcoffset().total_seconds() == 7 * 3600                         # Asia/Ho_Chi_Minh


def test_tiktok_direct_needs_audit_and_a_chosen_privacy(env, monkeypatch):
    _connect_all(env)
    monkeypatch.setattr(pub, "_override", {"tiktok": {"mode": "direct"}})
    blocks = preflight.check("0042", ["tiktok"], confirmed=True)["posts"]["tiktok"]["blocks"]
    assert any("audit" in b for b in blocks) and any("tự chọn quyền xem" in b for b in blocks)
    monkeypatch.setattr(pub, "_override", {"tiktok": {"mode": "direct", "audited": True}})
    res = preflight.check("0042", ["tiktok"], privacy={"tiktok": "PUBLIC_TO_EVERYONE"}, confirmed=True)
    assert res["ok"]
    info = res["posts"]["tiktok"]["requests"][1]["json"]["post_info"]
    assert info["is_aigc"] is True and info["privacy_level"] == "PUBLIC_TO_EVERYONE"


def test_edits_are_marked_and_checked(env):
    _connect_all(env)
    res = preflight.check("0042", ["youtube"], edits={"youtube": {"title": "Tiêu đề <mới>"}}, confirmed=True)
    post = res["posts"]["youtube"]["post"]
    assert post["edited"] and post["title"] == "Tiêu đề <mới>"
    assert any("< hoặc >" in b for b in res["posts"]["youtube"]["blocks"])


def test_cli_exit_codes(env, tmp_path, capsys):
    _connect_all(env)
    assert cli.main(["post", "0042", "--dry-run"]) == 1                         # checklist not confirmed
    assert cli.main(["post", "0042", "--dry-run", "--confirm-checklist"]) == 0
    assert cli.main(["post", "0042", "--dry-run", "--to", "instagram"]) == 2
    assert cli.main(["post", "9999", "--dry-run"]) == 2
    assert cli.main(["post", "0042", "--dry-run", "--caption", "7", "--confirm-checklist"]) == 2
    edit = tmp_path / "sua.json"
    edit.write_text(json.dumps({"facebook": {"text": "Sửa tay"}}), encoding="utf-8")
    assert cli.main(["post", "0042", "--dry-run", "--to", "facebook", "--edit", str(edit), "--confirm-checklist"]) == 0
    assert "Sửa tay" in capsys.readouterr().out
    assert cli.main(["status", "0042"]) == 0


