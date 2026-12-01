"""Checks before posting (docs/PUBLISH-PLAN.md §4). Nothing here touches the network or writes a file.

  check(job, platforms, …) → {job, release, ok, blocks, warnings, checklist, posts: {platform: {ok, blocks, warnings,
                              post, requests}}}

`blocks` stop a post (the common ones stop every platform), `warnings` are shown but do not. A dry run prints all of
it, so the person sees exactly what would be sent even when something still blocks.
"""

from __future__ import annotations

import datetime as dt
import json

from libs.contracts import accepted_risks          # chấp nhận rủi ro QA (ADR-0064)
from libs.contracts import captions                # the captions.md checklist items (ADR-0018)
from libs.contracts import studio_config as fixes  # platform_max: read side (ADR-0018)
from libs.contracts import dub                     # story-dub: may it be posted (ADR-0059)
from libs.contracts import music_lyric             # music-lyric: may it be posted (ADR-0065)
from libs.contracts import releases
from libs.platform.platform import data_dir
from services.publish import LABEL, config, publisher, record, state, tokens
from services.publish.draft import DraftError, build, checklist, sections, source

MIN_LEAD = dt.timedelta(minutes=15)       # a scheduled time must leave room for the upload itself
BLANK = "______"                          # the licence fields of a library track that nobody filled in
# longer than the Shorts limit (ADR-0050 §8): YouTube / Facebook post a normal video (platforms.long_max_s)
LONG_LABEL = {"youtube": "YouTube (video thường)", "facebook": "Facebook (video thường)"}
LONG_KIND = {"youtube": "video thường (không phải Shorts)", "facebook": "video thường trên Page (không phải Reels)"}


def _span(s: float) -> str:
    return f"{s / 60:g} phút" if s >= 120 and s % 60 == 0 else f"{s:g} giây"


def _json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    except ValueError:
        return None


def _common(job: str) -> tuple[int | None, list[str], list[str], dict, list[str]]:
    """→ (release, blocks, warnings, render_report, unticked checklist items)."""
    blocks, warns = [], []
    try:
        v, folder = source(job)
    except DraftError as exc:
        return None, [str(exc)], [], {}, []
    if v is None:
        left = releases.left(job)
        if left:
            blocks.append(f"Job chưa xong, chưa có bản phát hành để đăng (còn: {', '.join(left)})")
        else:
            warns.append("Job xong nhưng chưa có bản phát hành — khi đăng thật studio tạo v1 trước")
    rep = _json(folder / "render_report.json") or {}
    if not (folder / "final.mp4").is_file():
        blocks.append("Chưa có final.mp4")
    if not rep:
        blocks.append("Chưa có render_report.json (bước Dựng · Render chưa xong)")
    elif not rep.get("passed"):
        bad = [c.get("name", "?") for c in rep.get("checks", []) if not c.get("pass")]
        acc = rep.get("accepted") if (rep.get("accepted") or {}).get("by") == "human" else {}
        left = [b for b in bad if b not in (acc.get("checks") or [])]
        if left or not bad:
            blocks.append("QA render chưa đạt" + (f": {', '.join(left or bad)}" if (left or bad) else ""))
        else:                    # "Chấp nhận rủi ro" (services/orchestrator/fixes.py): those checks only; each platform's max_s still applies
            warns.append(f"QA render chưa đạt nhưng bạn đã chấp nhận rủi ro ({', '.join(bad)}) — vẫn kiểm độ dài tối đa "
                         "của từng nền tảng")
    try:
        from libs.platform import artifacts
        brief = artifacts.store().read_json(job, "brief.json", default=None) or {}
    except ValueError:
        brief = {}
    size = (1920, 1080) if (dub.is_dub(brief) or music_lyric.is_music_lyric(brief)) and brief.get("aspect") == "16:9" else (1080, 1920)
    if rep and (rep.get("width"), rep.get("height")) != size:
        blocks.append(f"Video không phải {size[0]}×{size[1]} ({rep.get('width')}×{rep.get('height')})")
    if not dub.may_post(brief) or not music_lyric.may_post(brief):
        blocks.append("Video nguồn “chỉ dùng riêng” — không được đăng (ADR-0059 / ADR-0065)")
    qa = _json(folder / "qa" / "captions_review.json")
    if qa is None:
        blocks.append("Chưa chấm caption (qa/captions_review.json) — chạy lại bước Caption")
    elif not qa.get("passed"):
        blocks.append("QA caption chưa đạt: " + "; ".join(qa.get("issues", [])[:3]))
    risk = accepted_risks.summary(job)                 # ADR-0064: a person let a step go on although its QA blocked it
    if risk:
        warns.append(f"Có bước chưa đạt QA nhưng bạn đã chấp nhận rủi ro: {risk} — xem lại video trước khi đăng "
                     "(job này không tự đăng)")
    unticked: list[str] = []
    try:
        secs = sections(folder)
        unticked = checklist(secs.get("checklist", ""))
        if BLANK in secs.get("checklist", ""):
            blocks.append("Checklist: nhạc có sẵn chưa ghi nguồn (tác giả / giấy phép, hoặc nhạc do AI tạo) — điền ở khung "
                          "Nguồn nhạc nền bên dưới (hoặc sửa captions.md)")
    except DraftError as exc:
        blocks.append(str(exc))
    return v, blocks, warns, rep, unticked


def _licence_needed(job: str) -> dict:
    """The music file whose author / licence the checklist still asks for (the UI shows a small form)."""
    from libs.contracts import music_licence                 # read side (ADR-0018)
    choice = _json(data_dir() / job / "assets" / "music" / "choice.json") or {}
    name = choice.get("name") or (str(choice.get("src") or "").replace("\\", "/").rsplit("/", 1)[-1] or None)
    return {"name": name, "hint": music_licence.hint(name), "suggest_ai": music_licence.suggests_ai(name)}


def _schedule(platform: str, at: str | None) -> tuple[list[str], list[str]]:
    if not at:
        return [], []
    when = dt.datetime.fromisoformat(at)
    if when - dt.datetime.now(dt.timezone.utc) < MIN_LEAD:
        return [f"Giờ hẹn phải sau bây giờ ít nhất {int(MIN_LEAD.total_seconds() // 60)} phút"], []
    if platform == "tiktok":
        return [], ["TikTok không hẹn giờ qua API: studio tự đăng đúng giờ — máy và gateway phải đang bật lúc đó"]
    return [], []


def resume_time_ok(old: dict, at: str | None) -> bool:
    """May this request continue the cut upload `old`? Same time (or both "now") — or a TikTok post whose time has
    come already (it was being sent at its time: "now" is what it was). YouTube / Facebook carry their time inside the
    started upload, so another time cannot apply."""
    if at == old.get("publish_at"):
        return True
    if old.get("platform") == "tiktok" and at is None and old.get("publish_at"):
        try:
            return dt.datetime.fromisoformat(old["publish_at"]) <= dt.datetime.now(dt.timezone.utc)
        except ValueError:
            return False
    return False


def resume_time_block(old: dict) -> str:
    """An interrupted upload is continued as it was started — with its own time (or none): a new time is not applied."""
    was = old.get("publish_at")
    return ("Còn lần tải dở của bản này " + (f"(hẹn {was[:16].replace('T', ' ')})" if was else "(đăng ngay, không hẹn giờ)")
            + " — lần đó được tải tiếp đúng như lúc bắt đầu, giờ hẹn mới không áp dụng. Chọn lại giờ như lần đó để tải "
            "tiếp; muốn giờ khác thì tải tiếp xong rồi đăng lại (Đăng lại)")


def _pictures(job: str) -> list[dict]:
    """Scene pictures of the release (thumbnail choices for YouTube) → [{id, file}] (file relative to the job folder)."""
    try:
        _v, folder = source(job)
    except DraftError:
        return []
    from services.publish.draft import scene_pictures
    jdir = data_dir() / job
    return [{"id": p["id"], "file": (folder / p["file"]).relative_to(jdir).as_posix()} for p in scene_pictures(folder)]


def split_checklist(items: list[str]) -> tuple[list[str], str | None, bool]:
    """captions.md's unticked items → (to tick BEFORE posting, what AI made (label item) | None, pin-comment item?).
    The AI label and the pinned comment happen on / after the post: the studio does not ask to tick them first."""
    before, made, pin = [], None, False
    for it in items:
        if it.startswith(captions.AI_LABEL_ITEM):
            made = it.split("Do AI tạo:", 1)[1].strip().rstrip(".") if "Do AI tạo:" in it else ""
        elif it.startswith(captions.PIN_ITEM):
            pin = True
        else:
            before.append(it)
    return before, made, pin


def ai_label(post: dict) -> str:
    """auto = the API sets it (YouTube containsSyntheticMedia, TikTok direct is_aigc) · app = the person, in the TikTok
    app while posting the inbox draft · manual = the person, after the post (Facebook: no API field)."""
    if post["platform"] == "facebook":
        return "manual"
    if post["platform"] == "tiktok" and post.get("mode") != "direct":
        return "app"
    return "auto" if post.get("ai_label") else "manual"


AFTER_LABEL = {"app": "TikTok: lúc bấm đăng bản nháp trong app, bật “Nội dung do AI tạo”",
               "manual": "{label}: bật nhãn nội dung AI ngay sau khi đăng (Meta Business Suite → bài Reel → Nhãn AI)"}


def _slot(job: str, platform: str, release: int | None) -> str:
    """A resumed upload keeps the account it started with; a new post: the job's channel account, else the studio's."""
    from services.publish import connect
    old = record.active(job, platform, release)
    return record.slot_of(old) if old and old["state"] == "uploading" else connect.account_for(job, platform)


def _account(platform: str) -> dict:
    """{channel, name} of the account in use (tokens.using) — shown before posting: which channel / Page it goes to."""
    return {"channel": tokens.current() or None, "name": (state.accounts().get(platform) or {}).get("name")}


def check(job: str, platforms: list[str], *, caption: int | None = None, privacy: dict | None = None,
          edits: dict | None = None, at: str | None = None, again: bool = False, confirmed: bool = False) -> dict:
    v, blocks, warns, rep, all_unticked = _common(job)
    unticked, made, pin = split_checklist(all_unticked)
    if unticked and not confirmed:
        blocks.append(f"Chưa xác nhận checklist trước khi đăng ({len(unticked)} mục) — đọc rồi xác nhận")
    duration = float(rep.get("duration_s") or 0)
    limit = fixes.platform_max()
    out = {"job": job, "release": v, "blocks": blocks, "warnings": warns, "checklist": unticked, "posts": {},
           "ai_label": {"made": made, "platforms": {}}, "after": [],
           "music_licence": _licence_needed(job) if any(b.startswith("Checklist: nhạc có sẵn") for b in blocks) else None,
           "pictures": _pictures(job)}
    for p in platforms:
        with tokens.using(_slot(job, p, v)):          # the account this post goes out with (CHANNEL-PLAN P3)
            pb, pw = [], []
            post = None
            try:
                post = build(job, p, caption=caption, privacy=(privacy or {}).get(p), edit=(edits or {}).get(p), at=at)
            except DraftError as exc:
                pb.append(str(exc))
            miss = tokens.missing_app(p)
            if miss:
                pb.append(f"Chưa có mã app trong .env: {', '.join(miss)} (docs/PUBLISH-SETUP.md)")
            elif not tokens.token(p):
                pb.append(f"Chưa kết nối tài khoản — Trạng thái & cấu hình → Tài khoản đăng bài → Kết nối "
                          f"(hoặc ./scripts/publish.sh connect {p})")
            mx, long = fixes.platform_limit(p, duration)      # > Shorts limit: a normal video (ADR-0050)
            if duration and duration > mx:
                pb.append(f"Video dài {duration:g}s, {LONG_LABEL[p] if long else LABEL[p]} nhận tối đa {mx:g}s")
            elif long:
                pw.append(f"{LONG_LABEL[p].split(' (')[0]}: video {duration:g}s > {_span(limit['shorts'])} → đăng dạng "
                          f"{LONG_KIND[p]}")
            if post:
                pb += publisher(p).problems(post)
                sb, sw = _schedule(p, post.publish_at)
                pb, pw = pb + sb, pw + sw
                if p == "facebook":
                    pw.append("Facebook: API không có nhãn AI — bật tay trong Meta Business Suite sau khi đăng")
                if p == "tiktok" and post.mode == "inbox":
                    pw.append("TikTok hộp nháp: API không gửi caption — chép caption bên dưới, dán trong app rồi bấm đăng "
                              "(nhãn AI cũng bật trong app)")
                if post.edited:
                    pw.append("Nội dung đã sửa tay")
                if post.made_for_kids:                    # ADR-0053 K5: the person sees it before pressing Đăng
                    pw.append("Dành cho trẻ em: Có (kênh đánh dấu) — YouTube tắt bình luận và quảng cáo cá nhân hoá; "
                              "không ghim được comment nguồn, nguồn nằm trong Mô tả")
            old = record.active(job, p, v)
            resuming = bool(old and old["state"] == "uploading")
            if resuming:
                up = old.get("upload") or {}
                if post and not resume_time_ok(old, post.publish_at):   # the resumed upload keeps ITS time, not this one
                    pb.append(resume_time_block(old))
                pw.append(f"Lần đăng trước bị ngắt ({up.get('offset', 0)}/{up.get('size', 0)} byte) — sẽ tải tiếp, không tạo "
                          "bài mới (nội dung theo lần đăng đó)")
                old = None
            quota = False
            if p == "youtube" and not resuming:
                yc = config()["youtube"]
                used, units, cap = state.quota_used(), int(yc["upload_units"]), int(yc["daily_units"])
                units += publisher("youtube").extra_units(post) if post else 0      # thumbnail + playlist
                if used + units > cap:
                    quota = True                                   # a daily limit, not a problem (series wait for the reset)
                    pb.append(f"Hết quota YouTube hôm nay (đã dùng {used}/{cap}, mỗi lần tải {units}) — reset lúc 0h giờ "
                              "Thái Bình Dương (~14–15h VN)")
            if old:
                msg = (f"Bản v{v} đã đăng lên {LABEL[p]} ({old['state']}, {old['at'][:16].replace('T', ' ')}"
                       + (f", {old['url']}" if old.get("url") else "") + ")")
                (pw if again else pb).append(msg + (" — đăng lại theo yêu cầu" if again else " — muốn đăng nữa: chọn Đăng lại"))
            out["posts"][p] = {"ok": not (blocks or pb), "blocks": pb, "warnings": pw, "quota": quota,
                               "post": post.as_dict() if post else None, "account": _account(p),
                               "requests": publisher(p).preview(post) if post else []}
    for p, r in out["posts"].items():                         # the AI label: by the API, or a step on / after the post
        if r["post"]:
            how = ai_label(r["post"])
            out["ai_label"]["platforms"][p] = how
            if how != "auto":
                out["after"].append(AFTER_LABEL[how].format(label=LABEL[p]))
    if pin:
        out["after"].append("Ghim comment chứa Nguồn nghiên cứu (mục cuối captions.md) trên từng bài")
    out["ok"] = bool(platforms) and all(x["ok"] for x in out["posts"].values())
    return out


def job_exists(job: str) -> bool:
    return (data_dir() / job).is_dir()
