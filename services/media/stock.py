"""Stock B-roll for `stock_video` scenes from the Pexels API (free key in .env).

  python -m services.media.stock 0001 [--force]

Picks a portrait clip at least as long as the scene, closest to 1080×1920.
Writes assets/stock/<scene_id>.mp4 and assets/stock/credits.json (author + URL).
"""

from __future__ import annotations

import argparse
import json
import urllib.parse
import urllib.request

from libs.platform.env import get_secret, job_path, load_json, save_json

API = "https://api.pexels.com/videos/search"
UA = "ai-film-studio/0.1"


def _get(url: str, key: str) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": key, "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def pick_file(videos: list[dict], min_duration: float) -> tuple[dict, dict] | None:
    """Best (video, file): portrait, long enough, height closest to 1920 (prefer ≥1280)."""
    best, best_score = None, None
    for v in videos:
        if v.get("duration", 0) < min_duration:
            continue
        for f in v.get("video_files", []):
            w, h = f.get("width") or 0, f.get("height") or 0
            if not (h > w and f.get("file_type") == "video/mp4"):
                continue
            score = (h < 1280, abs(h - 1920))
            if best_score is None or score < best_score:
                best, best_score = (v, f), score
    return best


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("job_id")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args(argv)

    job = job_path(args.job_id)
    plan = load_json(job / "scene_plan.json")
    scenes = [s for s in plan["scenes"] if s["visual_type"] == "stock_video"]
    if not scenes:
        print("  ↷ Không có cảnh stock_video — bỏ qua (không cần PEXELS_API_KEY)")
        return 0
    key = get_secret("PEXELS_API_KEY")
    if not key:
        raise SystemExit("Thiếu PEXELS_API_KEY trong .env (Pexels có thể đang ngừng cấp key mới) — "
                         "hoặc đổi các cảnh stock_video sang ai_image trong scene_plan.json")
    out_dir = job / "assets" / "stock"
    out_dir.mkdir(parents=True, exist_ok=True)
    credits_path = out_dir / "credits.json"
    credits = load_json(credits_path) if credits_path.is_file() else {}

    print(f"▶ Stock Pexels: {len(scenes)} cảnh")
    for sc in scenes:
        out = out_dir / f"{sc['id']}.mp4"
        if out.is_file() and not args.force:
            print(f"  ↷ {sc['id']} đã có, bỏ qua")
            continue
        need = sc["end_s"] - sc["start_s"]
        q = urllib.parse.urlencode({"query": sc["prompt"], "orientation": "portrait", "per_page": 15})
        found = pick_file(_get(f"{API}?{q}", key).get("videos", []), need)
        if not found:
            print(f"  ✘ {sc['id']}: không tìm được clip dọc ≥ {need:.1f}s cho “{sc['prompt']}” — sửa prompt trong scene_plan")
            return 1
        video, file = found
        req = urllib.request.Request(file["link"], headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120) as resp, open(out, "wb") as fh:
            while chunk := resp.read(1 << 20):
                fh.write(chunk)
        credits[sc["id"]] = {"pexels_id": video["id"], "author": video.get("user", {}).get("name"),
                             "url": video.get("url"), "width": file["width"], "height": file["height"],
                             "duration_s": video.get("duration")}
        print(f"  ✔ {sc['id']} {file['width']}×{file['height']} · {video.get('duration')}s · {video.get('user', {}).get('name')}")
    save_json(credits_path, credits)
    print("✅ Stock xong")
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("stock", main))
