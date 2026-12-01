"""Cách sửa một job lỗi — the fixes the web UI offers as buttons, the fastest / cheapest one recommended.

options(job, stage, reason) → [{id, label, cost, time, effect, recommended}] (pure: reads the job's files).
Runner._fix(job, {"fix": id}) does one, after asking options() again (the browser never says HOW, only which).

Video too long / too short for its brief (render QA "Thời lượng", job 0017: 78.8 s for 60 s — the voice reads slower
than the one speaking rate the script was written for). From the fastest:
  accept        chấp nhận rủi ro, dùng bản đã render (0 token, vài giây) — when ≥ 1 platform of the brief takes that length
                (platforms.max_s in config/studio.yaml; longer than the Shorts limit: YouTube / Facebook as a normal
                video, platforms.long_max_s — ADR-0050); recommended only when all of them do, each as the brief's kind
  voice_faster  đọc nhanh / chậm hơn bằng ffmpeg atempo (services/media/voice_speed.py) → dựng + render lại (0 token, ~2 phút)
  rewrite       viết lại kịch bản ngắn / dài hơn (token, ~15 phút: script → voice; scenes / images if sections change)
Changing the music never changes the length: the music is cut to the video.
A cartoon (pipelines/animation.yaml) gets the same three on its `render` step (job 0056: 77 s for 60 s, the children's
slower voice); Runner._fix then accepts `render` and redoes voices → page → video instead of edit → compose.

Script that never passes QA because of its RESEARCH (job 0023, series S07: a model-made research with made-up links —
`nature.com/causality-3` → 404 — and a number no source has; the script was rewritten 6 times and failed each time):
  redo_research  làm lại từ bước Research: new facts with real sources, every link checked (services/qa/link_check.py),
                 then góc → kịch bản → … again — recommended when a source link is dead (qa/research_links.json,
                 written by the runner when the script step fails)
  retry_script   viết lại kịch bản theo lỗi QA (same research, the QA messages as góp ý) — recommended when every link
                 opens; the only option when the failure is the writing itself (an avoid-list claim, hook, beats…)
redo_research is offered only when a link is dead or the blocking issues come from the research (numbers / sources not
in research_brief) — an avoid-list hit is the script saying a wrong claim: a new research does not change it.
"""

from __future__ import annotations

import json

import yaml

from libs.platform import PROJECT_ROOT
from libs.common import ports                      # qa: research links (ADR-0018)
from libs.platform import artifacts                 # qa/qa_failed.json (ADR-0021)
from libs.platform.platform import data_dir
from libs.contracts.job_media import MAX_FACTOR, MIN_FACTOR, duration_window   # read side (ADR-0018)

PLATFORM_LABEL = {"tiktok": "TikTok", "reels": "Facebook Reels", "shorts": "YouTube Shorts"}
from libs.contracts.studio_config import PLATFORM_MAX_S, is_long, platform_limit, platform_max  # noqa: E402,F401  (read side, ADR-0018)
# ADR-0050 §8: longer than the Shorts limit → YouTube / Facebook take it as a normal video (platforms.long_max_s)
PUBLISH_ID = {"tiktok": "tiktok", "reels": "facebook", "shorts": "youtube"}
LONG_LABEL = {"reels": "Facebook (video thường)", "shorts": "YouTube (video thường)"}
QUIET_FACTOR = 1.15              # up to here a faster voice is hard to notice → recommended over “dùng luôn”
AIM_MARGIN_S = 1.0               # aim inside the accepted range, not on its edge
# the steps whose QA judges the video: shorts-viral edit / compose, a cartoon's render (pipelines/animation.yaml, job 0056)
VIDEO_STAGES = ("edit", "compose", "render")


def _load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    except ValueError:
        return None


def _span(s: float) -> str:
    return f"{s / 60:g} phút" if s >= 120 and s % 60 == 0 else f"{s:g}s"


def platforms(video_s: float, wanted: list[str] | None = None) -> list[dict]:
    """Can a video this long go on each platform of the brief? → [{id, label, max_s, ok}].
    Longer than the Shorts limit (ADR-0050): YouTube / Facebook as a normal video — label "… (video thường)",
    max_s = platforms.long_max_s; same shape as for a short video."""
    mx = platform_max()
    ids = [p for p in (wanted or list(PLATFORM_LABEL)) if p in mx] or list(PLATFORM_LABEL)
    out = []
    for p in ids:
        lim, long = platform_limit(PUBLISH_ID[p], video_s)
        out.append({"id": p, "label": LONG_LABEL[p] if long else PLATFORM_LABEL[p], "max_s": lim, "ok": video_s <= lim})
    return out


def _changes_kind(p: dict, x: dict) -> bool:
    """Accepting this length turns a Short / Reel of the brief into a normal video on that platform."""
    return is_long(PUBLISH_ID[x["id"]], p["video_s"]) != is_long(PUBLISH_ID[x["id"]], float(p["brief_s"] or 0))


def platform_line(video_s: float, plats: list[dict], brief_s) -> str:
    """“Độ dài 79s: ✓ TikTok (≤ 10 phút) · ✓ Facebook Reels (≤ 90s) · ✓ YouTube Shorts (≤ 3 phút) — …”"""
    marks = " · ".join(f"{'✓' if p['ok'] else '✘'} {p['label']} (≤ {_span(p['max_s'])})" for p in plats)
    bad = [p["label"] for p in plats if not p["ok"]]
    end = (f"KHÔNG đăng được lên {', '.join(bad)}." if bad else
           f"đăng được ở {'cả ' + str(len(plats)) + ' nền tảng' if len(plats) > 1 else plats[0]['label']}; chỉ lệch mục tiêu {brief_s}s ±10% của brief.")
    return f"Độ dài {video_s:.0f}s: {marks} — {end}"


def length_problem(job: str) -> dict | None:
    """The render is outside brief ±10 % → {video_s, lo, hi, brief_s, voice_s, gaps_s, script_s, voice}; None otherwise."""
    jdir = data_dir() / job
    rep = _load(jdir / "render_report.json")
    if not rep or rep.get("passed") or not rep.get("duration_s"):
        return None
    lo, hi = duration_window(jdir)
    video = float(rep["duration_s"])
    if lo <= video <= hi:
        return None
    t = _load(jdir / "assets" / "voice" / "timings.json") or {}
    voice = sum(float(s.get("duration_s") or 0) for s in t.get("sections", []))
    brief = _load(jdir / "brief.json") or {}
    return {"video_s": video, "lo": lo, "hi": hi, "brief_s": brief.get("duration_s") or 60,
            "platforms": platforms(video, brief.get("platforms")),
            "voice_s": voice, "gaps_s": max(0.0, video - voice) if voice else 0.0,
            "script_s": float((_load(jdir / "script.json") or {}).get("duration_s") or 0),
            # a cartoon's timings name one voice per character ({"zip": "Xuân Vĩnh", "niblet": "Trúc Ly"})
            "voice": t.get("voice") or ", ".join(dict.fromkeys((t.get("voices") or {}).values())) or "?"}


def factor_for(p: dict) -> float | None:
    """atempo factor that brings the video inside the range (gaps between sections stay); None: no voice timings."""
    if not p["voice_s"]:
        return None
    goal = (p["hi"] - AIM_MARGIN_S) if p["video_s"] > p["hi"] else (p["lo"] + AIM_MARGIN_S)
    voice_goal = goal - p["gaps_s"]
    return round(p["voice_s"] / voice_goal, 2) if voice_goal > 0 else None


RESEARCH_RULES = ("numbers", "sources")      # qa_script rules that point at the research, not the writing


def research_problem(job: str) -> dict | None:
    """The script failed QA and its research is (part of) why → {dead: [links], blocks: [QA messages], series}; None
    otherwise. Reads only the job's files: qa/script_review.json + qa/research_links.json (no network)."""
    jdir = data_dir() / job
    review = _load(jdir / "qa" / "script_review.json") or {}
    blocks = [i["message"] for i in review.get("issues", []) if i.get("level") == "BLOCK" and i.get("rule") in RESEARCH_RULES]
    dead = ports.qa().links_dead(job)
    if not dead and not blocks:
        return None
    ep = _load(jdir / "series_episode.json") or {}
    return {"dead": dead, "blocks": blocks, "series": ep.get("series")}


def _script_options(job: str) -> list[dict]:
    p = research_problem(job)
    if not p:
        review = _load(data_dir() / job / "qa" / "script_review.json") or {}
        if not any(i.get("level") == "BLOCK" for i in review.get("issues", [])):
            return []
        return [{"id": "retry_script", "label": "Viết lại kịch bản theo lỗi QA", "cost": "tốn token", "time": "~5 phút",
                 "button": "Viết lại kịch bản", "short": "Viết lại kịch bản", "recommended": True,
                 "effect": "Giữ research hiện tại, viết lại kịch bản tránh đúng các lỗi QA (góp ý gửi kèm từng lỗi)."}]
    n = len(p["dead"])
    why = (f"{n} link nguồn không mở được ({', '.join(sorted({str(d['fact']) for d in p['dead']}))})" if n
           else "lỗi QA đến từ research: " + "; ".join(p["blocks"][:2]))
    series_note = (f" Tập của series {p['series']}: chỉ thay research của tập này — research chung của series vẫn như cũ, "
                   "nên kiểm các tập còn lại." if p["series"] else "")
    out = [{"id": "redo_research", "label": "Làm lại từ bước Research", "cost": "tốn token", "time": "~20–40 phút",
            "button": "Làm lại từ Research", "short": "Làm lại Research",
            "effect": f"Vì {why}. Tìm lại fact có nguồn thật (mọi link được kiểm, link chết bị chặn) → chọn lại góc → kịch bản "
                      f"→ cảnh → giọng · ảnh · nhạc → render. Research cũ cất ở versions/.{series_note}"},
           {"id": "retry_script", "label": "Viết lại kịch bản theo lỗi QA", "cost": "tốn token", "time": "~5 phút",
            "button": "Viết lại kịch bản", "short": "Viết lại kịch bản",
            "effect": "Giữ research hiện tại, viết lại kịch bản tránh đúng các lỗi QA."
                      + (" Link nguồn chết vẫn còn trong research — video sẽ dẫn nguồn không mở được." if n else "")}]
    best = "redo_research" if n else "retry_script"
    for o in out:
        o["recommended"] = o["id"] == best
    return sorted(out, key=lambda o: not o["recommended"])


def research_note(job: str) -> str:
    """Góp ý for the redone Research step: which links were dead, what the new research must do."""
    p = research_problem(job) or {"dead": [], "blocks": []}
    dead = "; ".join(f"{d['fact']}: {d['url']} ({d.get('note') or 'không mở được'})" for d in p["dead"][:10])
    return ("Làm lại research từ đầu: mọi fact phải có source.url là trang gốc mở được (lấy từ kết quả tìm kiếm / trang đã "
            "mở, không tự dựng URL), con số phải có trong nguồn đó; không tìm được nguồn thì bỏ fact, không giữ fact cũ."
            + (f" Link chết lần trước: {dead}." if dead else "")
            + (f" Lỗi QA kịch bản lần trước: {'; '.join(p['blocks'][:3])}." if p["blocks"] else ""))[:2000]


def script_note(job: str) -> str:
    review = _load(data_dir() / job / "qa" / "script_review.json") or {}
    blocks = [i["message"] for i in review.get("issues", []) if i.get("level") == "BLOCK"]
    return ("Viết lại kịch bản, tránh đúng các lỗi QA lần trước: " + "; ".join(blocks[:5]))[:2000]


# ADR-0064: "Chấp nhận rủi ro QA" — a creative step given up on its QA (Runner._note_qa_failed → qa/qa_failed.json)
# whose last output a model of THIS machine wrote (Ollama: not api:<account>:<model>, not Claude) and that is valid;
# never on the Proposal step (its gate is the angle a person picks), never recommended
QA_FAILED_FILE = "qa/qa_failed.json"
NO_ACCEPT = ("proposal",)


def local_qa_failure(job: str, stage: str) -> dict | None:
    try:
        d = artifacts.store().read_json(job, QA_FAILED_FILE, default=None) or {}
    except ValueError:
        return None
    if d.get("stage") != stage or stage in NO_ACCEPT or not d.get("valid"):
        return None
    if d.get("engine") != "local" or str(d.get("model") or "").startswith("api:"):
        return None
    return d


def _accept_qa_options(job: str, stage: str) -> list[dict]:
    d = local_qa_failure(job, stage)
    if not d:
        return []
    issues = d.get("issues") or []
    shown = "; ".join(str(i)[:160] for i in issues[:3]) + (f" … (+{len(issues) - 3})" if len(issues) > 3 else "")
    return [{"id": "accept_qa", "label": "Chấp nhận rủi ro QA — làm tiếp các bước sau", "cost": "0 token", "time": "vài giây",
             "button": "Chấp nhận rủi ro", "short": "Chấp nhận rủi ro", "recommended": False,
             "effect": f"Bản do model trên máy ({d.get('model') or 'Ollama theo máy'}) viết, còn {len(issues)} lỗi chặn: {shown}. "
                       "Bạn duyệt bản này như đang có, job chạy tiếp. Khi đăng có cảnh báo; không tự đăng."}]


def options(job: str, stage: str, reason: str) -> list[dict]:
    if reason == "qa_failed" and stage not in VIDEO_STAGES:
        return (_script_options(job) if stage == "script" else []) + _accept_qa_options(job, stage)
    if stage not in VIDEO_STAGES or reason != "qa_failed":
        return []
    p = length_problem(job)
    if not p:
        return _video_qa_options(job)
    long = p["video_s"] > p["hi"]
    pct = round(abs(1 - p["brief_s"] / p["video_s"]) * 100)      # same measure as rewrite_note (the brief's length)
    out = []
    ok = [x for x in p["platforms"] if x["ok"]]
    bad = [x for x in p["platforms"] if not x["ok"]]
    kind = [x for x in ok if _changes_kind(p, x)]       # a Short / Reel of the brief would go out as a normal video
    if ok:                                              # accept the risk: at least one platform of the brief takes it
        out.append({"id": "accept", "label": f"Chấp nhận rủi ro — dùng bản {p['video_s']:.0f}s", "cost": "0 token", "time": "vài giây",
                    "button": "Chấp nhận rủi ro", "short": "Chấp nhận rủi ro", "all_platforms": not bad and not kind,
                    "effect": (f"Video {p['video_s']:.0f}s thay vì ~{p['brief_s']}s. Đăng được: {', '.join(x['label'] for x in ok)}"
                               + (f". {', '.join(PLATFORM_LABEL[x['id']] for x in kind)}: quá "
                                  f"{_span(platform_max()['shorts'])} → đăng dạng video thường" if kind else "")
                               + (f". KHÔNG đăng được: {', '.join(x['label'] + ' (tối đa ' + _span(x['max_s']) + ')' for x in bad)}" if bad else "")
                               + ". Chạy tiếp sang Caption.")})
    f = factor_for(p)
    if f and MIN_FACTOR <= f <= MAX_FACTOR:
        new = p["voice_s"] / f + p["gaps_s"]
        out.append({"id": "voice_faster", "label": f"Đọc {'nhanh' if f > 1 else 'chậm'} hơn ×{f:g}, dựng + render lại",
                    "cost": "0 token", "time": "~2 phút", "factor": f, "button": f"Đọc {'nhanh' if f > 1 else 'chậm'} + render lại",
                    "short": f"Đọc {'nhanh' if f > 1 else 'chậm'} ×{f:g}",
                    "effect": f"Video ~{new:.0f}s, đạt QA. Giọng {'nhanh' if f > 1 else 'chậm'} hơn {abs(round((f - 1) * 100))}% "
                              "(cùng cao độ, ffmpeg atempo); bản giọng cũ cất ở versions/."})
    out.append({"id": "rewrite", "label": f"Viết lại kịch bản {'ngắn' if long else 'dài'} hơn ~{pct}%", "cost": "tốn token",
                "button": "Viết lại kịch bản", "short": "Viết lại kịch bản",
                "time": "~15 phút", "effect": f"Đúng ~{p['brief_s']}s với giọng “{p['voice']}”. Làm lại kịch bản → "
                                              + ("phân cảnh → giọng nhân vật → dựng → render." if stage == "render" else
                                                 "giọng đọc (cảnh + ảnh nếu số đoạn đổi) → dựng → render.")})
    # the fastest one that gives a good video: a barely noticeable tempo change beats “dùng luôn” (keeps the length)
    # (“chấp nhận rủi ro” is recommended only when EVERY platform of the brief takes the video)
    best = (next((o for o in out if o["id"] == "voice_faster" and abs(o["factor"] - 1) <= QUIET_FACTOR - 1), None)
            or next((o for o in out if o["id"] == "accept" and o["all_platforms"]), None)
            or next((o for o in out if o["id"] == "voice_faster"), None)
            or next((o for o in out if o["id"] == "rewrite"), None) or out[0])     # accepting would lose a platform
    for o in out:
        o["recommended"] = o is best
    return sorted(out, key=lambda o: not o["recommended"])


def rewrite_note(job: str) -> str:
    """Góp ý for the script step: how much shorter / longer, measured on the REAL voice (not the config rate)."""
    p = length_problem(job) or {}
    if not p.get("voice_s") or not p.get("script_s"):
        return "Viết lại kịch bản cho vừa thời lượng của brief."
    ratio = p["brief_s"] / (p["voice_s"] + p.get("gaps_s", 0))
    long = ratio < 1
    return (f"Viết lại kịch bản {'NGẮN' if long else 'DÀI'} hơn ~{abs(round((1 - ratio) * 100))}%: giọng “{p['voice']}” đọc thật "
            f"{p['voice_s']:.0f}s (video {p['video_s']:.0f}s) cho video {p['brief_s']}s. Giữ ý chính và cấu trúc, "
            f"{'bỏ câu phụ / ví dụ thừa' if long else 'thêm chi tiết'}; đừng tính theo nhịp đọc ước tính.")


VIDEO_QA_CHECKS = ("Không có khung đen", "Không mất tiếng", "Định dạng đăng")   # services/qa/video_qa.py


def video_qa_problem(job: str) -> list[dict]:
    """Failed deeper-QA checks of the render (black frames, lost sound, format) → those checks; [] otherwise."""
    rep = _load(data_dir() / job / "render_report.json") or {}
    if rep.get("passed"):
        return []
    return [c for c in rep.get("checks", []) if not c.get("pass") and str(c.get("name", "")).startswith(VIDEO_QA_CHECKS)]


def _video_qa_options(job: str) -> list[dict]:
    bad = video_qa_problem(job)
    if not bad:
        return []
    what = "; ".join(f"{c['name']}: {c['value']}" for c in bad)
    return [{"id": "accept", "label": "Chấp nhận rủi ro — dùng bản đã render", "cost": "0 token", "time": "vài giây",
             "button": "Chấp nhận rủi ro", "short": "Chấp nhận rủi ro", "all_platforms": True, "recommended": True,
             "effect": f"Giữ video dù QA báo: {what}. Xem qa/sheet.jpg và đoạn đó trong video trước. Chạy tiếp sang Caption."}]


def line_text(job: str, opts: list[dict]) -> str:
    """Body of the LINE “Cách sửa” message: which platforms take the video, then each fix (⭐ = recommended)."""
    p = length_problem(job)
    lines = [platform_line(p["video_s"], p["platforms"], p["brief_s"]), ""] if p else []
    for i, o in enumerate(opts, 1):
        lines.append(f"{'⭐ ' if o['recommended'] else ''}{i}. {o['label']} — {o['cost']}, {o['time']}")
        lines.append(f"   {o['effect']}")
    return "\n".join(lines)

