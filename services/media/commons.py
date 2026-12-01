"""Real pictures for the cards of a cartoon (ADR-0053 K2): Wikimedia Commons, free licences only.

  uv run python -m services.media.commons <job> [--force] [--json]

script.json sections with `show` {subject, query} name what the child should SEE (an animal, a thing, a place). For each
subject, at its first mention: a Commons search, the first photo under CC0 / Public Domain / CC BY / CC BY-SA (never
NC / ND / GFDL-only / unknown, never a file Commons marks non-free), its 1280-px copy saved as
media/illustrations/<section>.jpg|png, and a line of illustrations.json with what the card shows: caption, credit
(author · licence · Wikimedia Commons), source_url (the file's page). A subject with no free picture goes to `missing`:
the scene plan puts a note card there instead. Pictures already fetched are kept (the step runs again on a redo);
--force fetches every one again. No API key: Commons is public. The runner runs this before the scene plan.

K2b: a `show` with "video": true (the motion is the point) gets a clip instead: a free Commons video (webm / ogv,
a transcoded copy 360–720 px tall), cut by ffmpeg to ≤ 6 s, muted, h264 → media/illustrations/<section>.mp4, its last
frame → <section>.jpg (`file`: the card shows it before and after the clip). No free clip → a picture, as before.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from libs.platform import artifacts

API = "https://commons.wikimedia.org/w/api.php"
UA = "DutiStudio/1.0 (cartoon illustration cards; Wikimedia Commons API)"   # Wikimedia asks for a UA naming the client
HOSTS = ("upload.wikimedia.org", "thumb.wikimedia.org")   # pictures are only ever downloaded from here (thumbnails: thumb.)
THUMB_W = 1280
MIN_W = 640                                          # smaller looks blurred on a 1080-px frame
ASPECT = (0.75, 2.2)                                 # the card shows 4:3 (cover): a very tall / very wide picture crops badly
MAX_BYTES = 8 * 1024 * 1024
SEARCH_N = 15
DIR = "media/illustrations"
FILE = "illustrations.json"
IMAGES = {"image/jpeg": "jpg", "image/png": "png"}
VIDEOS = ("video/webm", "video/ogg", "application/ogg", "video/mp4")   # K2b: what Commons keeps films as
CLIP_S = 6.0                                         # ADR-0053 K2b: a clip on a card is ≤ 6 s
CLIP_MIN_S = 2.0                                     # shorter: not worth a clip, a picture says as much
CLIP_W = 960                                         # the card is ~56 % of a 1080-px frame
VIDEO_MAX_BYTES = 60 * 1024 * 1024
_FREE_CODE = re.compile(r"^(cc0(-1\.0)?|pd(-[a-z0-9.-]+)?|public[ -]?domain|cc-by(-sa)?-[0-9.]+(-[a-z]{2,})?)$")
_FREE_NAME = re.compile(r"^(cc0( 1\.0)?|public domain( mark)?|cc by(-sa)? [0-9.]+( [a-z]{2,})?)$", re.I)


class CommonsError(RuntimeError):
    pass


# ---------------------------------------------------------------- network (tests replace these two)
def _get_json(params: dict) -> dict:
    url = API + "?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": "2"})
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def check_url(url: str) -> str:
    """url when the picture may be downloaded from it: https on Wikimedia's own file host only."""
    u = urllib.parse.urlparse(url or "")
    if u.scheme != "https" or u.hostname not in HOSTS:
        raise CommonsError(f"không tải ảnh ngoài Wikimedia: {str(url)[:120]}")
    return url


def _get_bytes(url: str, limit: int = MAX_BYTES) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read(limit + 1)
    if len(data) > limit:
        raise CommonsError(f"tệp quá {limit // (1024 * 1024)} MB")
    return data


# ---------------------------------------------------------------- licence + choice
def _meta(info: dict, key: str) -> str:
    v = ((info.get("extmetadata") or {}).get(key) or {}).get("value")
    return str(v or "").strip()


def _plain(s: str, n: int) -> str:
    s = re.sub(r"\s+([,.;:])", r"\1", " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s or "")).split()))
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def licence(info: dict) -> str | None:
    """The licence's short name when it lets the studio use the picture (credit given), else None."""
    if _meta(info, "NonFree").lower() in ("true", "1", "yes"):
        return None
    code, name = _meta(info, "License").lower(), _meta(info, "LicenseShortName")
    if re.search(r"(^|[-\s])(nc|nd)([-\s]|$)", f"{code} {name.lower()}"):
        return None
    if _FREE_CODE.match(code) or _FREE_NAME.match(name):
        return name or code.upper()
    return None


def choose(pages: list[dict], skip=()) -> dict | None:
    """The best search result: search order, free licence, a photo / drawing (jpeg, png), big enough, not too tall / wide,
    an author named when the licence asks for one. skip: file titles not to pick (a person changed away from them)."""
    for p in sorted(pages, key=lambda p: p.get("index", 0)):
        if p.get("title") in skip:
            continue
        info = (p.get("imageinfo") or [{}])[0]
        if info.get("mime") not in IMAGES or not info.get("thumburl"):
            continue
        w, h = int(info.get("thumbwidth") or 0), int(info.get("thumbheight") or 0)
        if w < MIN_W or not h or not ASPECT[0] <= w / h <= ASPECT[1]:
            continue
        lic = licence(info)
        if not lic:
            continue
        author = _plain(_meta(info, "Artist"), 60)
        if lic.upper().startswith("CC BY") and not author:
            continue                                  # attribution required, nobody to name
        return {"title": p.get("title", ""), "info": info, "license": lic, "author": author or "không rõ tác giả"}
    return None


def search(query: str, skip=()) -> dict | None:
    data = _get_json({"action": "query", "generator": "search", "gsrsearch": f"{query} filetype:bitmap",
                      "gsrnamespace": "6", "gsrlimit": str(SEARCH_N), "prop": "imageinfo",
                      "iiprop": "url|size|mime|extmetadata", "iiurlwidth": str(THUMB_W),
                      "iiextmetadatafilter": "License|LicenseShortName|LicenseUrl|Artist|NonFree"})
    return choose(((data.get("query") or {}).get("pages")) or [], skip)


def _derivative(info: dict) -> str | None:
    """What to download of a film: a transcoded copy 360–720 px tall (nearest 480), else the original when small."""
    ders = [d for d in info.get("derivatives") or []
            if str(d.get("type", "")).startswith(("video/webm", "video/mp4")) and 360 <= int(d.get("height") or 0) <= 720]
    if ders:
        return min(ders, key=lambda d: abs(int(d["height"]) - 480))["src"]
    return info.get("url") if 0 < int(info.get("size") or 0) <= VIDEO_MAX_BYTES else None


def choose_video(pages: list[dict], skip=()) -> dict | None:
    """K2b: the first film in search order under a free licence, ≥ 2 s, with a copy small enough to download."""
    for p in sorted(pages, key=lambda p: p.get("index", 0)):
        if p.get("title") in skip:
            continue
        info = (p.get("videoinfo") or [{}])[0]
        if info.get("mime") not in VIDEOS or float(info.get("duration") or 0) < CLIP_MIN_S:
            continue
        src = _derivative(info)
        lic = licence(info)
        if not src or not lic:
            continue
        author = _plain(_meta(info, "Artist"), 60)
        if lic.upper().startswith("CC BY") and not author:
            continue
        return {"title": p.get("title", ""), "info": info, "license": lic, "author": author or "không rõ tác giả",
                "src": src, "duration": float(info["duration"])}
    return None


def search_video(query: str, skip=()) -> dict | None:
    data = _get_json({"action": "query", "generator": "search", "gsrsearch": f"{query} filetype:video",
                      "gsrnamespace": "6", "gsrlimit": str(SEARCH_N), "prop": "videoinfo",
                      "viprop": "url|size|mime|extmetadata|derivatives", "viurlwidth": str(THUMB_W),
                      "viextmetadatafilter": "License|LicenseShortName|LicenseUrl|Artist|NonFree"})
    return choose_video(((data.get("query") or {}).get("pages")) or [], skip)


def clip(src: Path, mp4: Path, still: Path, duration: float) -> float:
    """The card's clip: ≤ 6 s (a long film skips its first second), no sound, ≤ 960 px wide, 30 fps, h264 + faststart;
    its last frame as a jpeg. → the clip's length."""
    start = 1.0 if duration >= CLIP_S + 2 else 0.0
    length = round(min(CLIP_S, duration - start), 2)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.2f}", "-i", str(src), "-t", f"{length:.2f}", "-an",
                    "-vf", f"scale='min({CLIP_W},iw)':-2,fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "23", "-movflags", "+faststart", str(mp4)], check=True, capture_output=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.2", "-i", str(mp4), "-frames:v", "1", "-update", "1",
                    "-q:v", "3", str(still)], check=True, capture_output=True)
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(mp4)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return round(min(CLIP_S, float(out or length)), 2)


def _kind(data: bytes) -> str | None:
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    return None


# ---------------------------------------------------------------- a job
def subjects(script: dict) -> list[dict]:
    """{section, subject, query} of every `show`, first mention only (a subject named again keeps its first picture)."""
    out, seen = [], set()
    for s in script.get("sections") or []:
        sh = s.get("show")
        if not sh or not str(sh.get("subject") or "").strip() or not str(sh.get("query") or "").strip():
            continue
        key = sh["subject"].strip().casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append({"section": s["id"], "subject": sh["subject"].strip(), "query": sh["query"].strip(),
                    **({"video": True} if sh.get("video") is True else {})})      # K2b: a clip wanted
    return out


def _item(sub: dict, rel: str, pick: dict) -> dict:
    """A line of illustrations.json: what the card shows and who to credit."""
    info = pick["info"]
    return {**sub, "file": rel, "caption": sub["subject"][:1].upper() + sub["subject"][1:],
            "credit": f"Ảnh: {pick['author']} · {pick['license']} · Wikimedia Commons"[:160],
            "author": pick["author"], "license": pick["license"][:40],
            "license_url": _meta(info, "LicenseUrl")[:300],
            "source_url": info.get("descriptionurl") or f"https://commons.wikimedia.org/wiki/{urllib.parse.quote(pick['title'])}",
            "title": pick["title"][:300], "width": int(info.get("thumbwidth") or info.get("width") or 0) or 1,
            "height": int(info.get("thumbheight") or info.get("height") or 0) or 1}


def _plain_sub(sub: dict) -> dict:
    return {k: sub[k] for k in ("section", "subject", "query")}


def _free_stem(st, job: str, section: str, n: int | None) -> str:
    """media/illustrations/<section> (n None) or the first <section>-n not taken by a picture / clip."""
    if n is None:
        return f"{DIR}/{section}"
    while any(st.exists(job, f"{DIR}/{section}-{n}.{e}") for e in ("jpg", "png", "mp4")):
        n += 1
    return f"{DIR}/{section}-{n}"


def fetch_clip(job: str, sub: dict, stem: str, skip=()) -> dict:
    """K2b: a free Commons film for sub, cut to the card's clip → a line of illustrations.json (file = last frame, video,
    video_s). CommonsError when Commons has none / the download or the cut fails."""
    from libs.platform import result
    st = artifacts.store()
    try:
        pick = search_video(sub["query"], skip=set(skip))
        if not pick:
            raise CommonsError("Commons không có đoạn phim giấy phép tự do ≥ 2 s")
        data = _get_bytes(check_url(pick["src"]), limit=VIDEO_MAX_BYTES)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise CommonsError(f"lỗi khi tải phim: {str(exc)[:200]}") from exc
    raw = f"{stem}.source"
    st.write_bytes(job, raw, data)
    from services.media.anim_job import job_dir           # ffmpeg reads / writes real files of the cartoon job (ADR-0021)
    d = job_dir(job)
    src, mp4, still = d / raw, d / f"{stem}.mp4", d / f"{stem}.jpg"
    try:
        secs = clip(src, mp4, still, pick["duration"])
    except (subprocess.CalledProcessError, OSError, ValueError) as exc:
        mp4.unlink(missing_ok=True)
        still.unlink(missing_ok=True)
        raise CommonsError(f"ffmpeg không cắt được phim: {str(getattr(exc, 'stderr', '') or exc)[-200:]}") from exc
    finally:
        src.unlink(missing_ok=True)
    result.wrote(f"{stem}.mp4")
    return {**_item(_plain_sub(sub), f"{stem}.jpg", pick), "video": f"{stem}.mp4", "video_s": max(0.5, secs)}


def another(job: str, item: dict, query: str | None = None, by: str = "UI") -> dict:
    """Đổi ảnh on the app (ADR-0053 K2): another free picture for the subject of `item` (a line of illustrations.json) —
    the person's words for the search, or the old ones; never the picture shown now nor one changed away from before.
    Saved under a NEW name (the old scene plan in versions/ still opens its picture). → the new line (not written to
    illustrations.json: the caller writes it with the card). CommonsError when there is none."""
    from libs.platform import result
    query = " ".join(str(query or item["query"]).split())[:120]
    if not query:
        raise CommonsError("Cần từ khoá để tìm ảnh")
    skip = [*item.get("skipped", []), *([item["title"]] if item.get("title") else [])][-50:]
    if item.get("video"):                              # K2b: another clip for a clip
        st = artifacts.store()
        sub = {"section": item["section"], "subject": item["subject"], "query": query}
        new = fetch_clip(job, sub, _free_stem(st, job, item["section"], 2), skip)
        return {**new, "skipped": skip, "by": by[:40]}
    try:
        pick = search(query, skip=set(skip))
        if not pick:
            raise CommonsError(f"Commons không còn ảnh giấy phép tự do khác cho “{query}” — thử từ khoá khác (tiếng Anh dễ có hơn)")
        data = _get_bytes(check_url(pick["info"]["thumburl"]))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise CommonsError(f"lỗi khi tải từ Commons: {str(exc)[:200]}") from exc
    ext = _kind(data)
    if not ext:
        raise CommonsError("tệp tải về không phải ảnh jpeg / png")
    st = artifacts.store()
    n = 2
    while st.exists(job, f"{DIR}/{item['section']}-{n}.{ext}"):
        n += 1
    rel = f"{DIR}/{item['section']}-{n}.{ext}"
    st.write_bytes(job, rel, data)
    result.wrote(rel)
    sub = {"section": item["section"], "subject": item["subject"], "query": query}
    return {**_item(sub, rel, pick), "skipped": skip, "by": by[:40]}


def fetch(job: str, force: bool = False) -> dict:
    """Fetch the job's pictures → {subjects, found, missing, kept, file}. Nothing to show = nothing written."""
    from libs.platform import result
    st = artifacts.store()                              # the job's files through the store (ADR-0021)
    script = st.read_json(job, "script.json")
    want = subjects(script)
    if not want:
        return {"subjects": 0, "found": 0, "missing": 0, "kept": 0, "file": None}
    before = {} if force else (st.read_json(job, FILE, default=None) or {})
    old = {(i["section"], i["query"]): i for i in before.get("items", [])}
    # what a person chose on the app (K2: đổi / bỏ ảnh) stays while the line still shows that subject
    chosen = {(i["section"], i["subject"].casefold()): i for i in before.get("items", []) if i.get("by")}
    dropped = {(m["section"], m["subject"].casefold()): m for m in before.get("missing", []) if m.get("by")}
    items, missing, kept = [], [], 0
    for sub in want:
        key = (sub["section"], sub["subject"].casefold())
        if key in dropped:
            missing.append({**dropped[key], "query": sub["query"]})
            continue
        prev = old.get((sub["section"], sub["query"])) or chosen.get(key)
        if prev and st.exists(job, prev["file"]) and (not prev.get("video") or st.exists(job, prev["video"])):
            items.append({**prev, "subject": sub["subject"]})
            kept += 1
            continue
        if sub.get("video"):                           # K2b: a clip; none → the picture below
            try:
                items.append(fetch_clip(job, sub, _free_stem(st, job, sub["section"], None)))
                continue
            except CommonsError as exc:
                result.warn(f"{sub['section']} “{sub['subject']}”: không có đoạn phim ({exc}) — dùng ảnh")
        sub = _plain_sub(sub)
        try:
            pick = search(sub["query"])
            if not pick:
                missing.append({**sub, "reason": "Commons không có ảnh giấy phép tự do hợp khung (CC0 / PD / CC BY / CC BY-SA)"})
                continue
            info = pick["info"]
            data = _get_bytes(check_url(info["thumburl"]))
            ext = _kind(data)
            if not ext:
                raise CommonsError("tệp tải về không phải ảnh jpeg / png")
            rel = f"{DIR}/{sub['section']}.{ext}"
            st.write_bytes(job, rel, data)
            result.wrote(rel)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, CommonsError) as exc:
            missing.append({**sub, "reason": f"lỗi khi tải: {str(exc)[:200]}"})
            continue
        items.append(_item(sub, rel, pick))
    st.write_json(job, FILE, {"source": "wikimedia_commons", "items": items, "missing": missing}, schema="illustrations")
    result.wrote(FILE)
    for m in missing:
        result.warn(f"{m['section']} “{m['subject']}”: {m['reason']}")
    out = {"subjects": len(want), "found": len(items), "missing": len(missing), "kept": kept, "file": FILE}
    result.data(**out)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Tải ảnh minh hoạ (Wikimedia Commons, giấy phép tự do) cho thẻ hoạt hình")
    ap.add_argument("job_id")
    ap.add_argument("--force", action="store_true", help="tải lại mọi ảnh")
    a = ap.parse_args(argv)
    from libs.platform import result
    result.job(a.job_id)
    try:
        r = fetch(a.job_id, force=a.force)
    except (OSError, ValueError) as exc:
        result.fail("missing_input", f"Cần script.json hợp lệ: {exc}")
        print(f"✘ Cần script.json hợp lệ của job {a.job_id}: {exc}")
        return 1
    if not r["subjects"]:
        print(f"Job {a.job_id}: kịch bản không có `show` — không có gì để tải.")
        return 0
    print(f"{'✅' if not r['missing'] else '⚠'} Ảnh minh hoạ {a.job_id}: {r['found']}/{r['subjects']} "
          f"(giữ {r['kept']}) → {FILE}" + (f" · {r['missing']} chưa có ảnh: dùng thẻ chữ" if r["missing"] else ""))
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("commons", main))
