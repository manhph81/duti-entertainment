"""Đăng video lên YouTube / Facebook Page / TikTok (docs/PUBLISH-PLAN.md).

  uv run python -m services.publish.publish accounts                 # mã app + kết nối của 3 nền tảng (không in giá trị)
  uv run python -m services.publish.publish connect youtube          # đăng nhập 1 lần → token vào .env
                                                     # facebook | tiktok: cần gateway đang chạy (./run.sh)
  uv run python -m services.publish.publish disconnect youtube       # gỡ quyền + xoá token
  uv run python -m services.publish.publish post <job> [--dry-run] [--to youtube] [--caption 2] [--privacy youtube=public]
        [--at 2026-11-26T19:00:00+07:00] [--edit sua.json] [--confirm-checklist] [--again] [--yes] [--json]
  uv run python -m services.publish.publish status <job> [--refresh] # các lần đăng của job (publish.json)
  uv run python -m services.publish.publish schedule <job> <post_id> --at 2026-11-27T20:00 | --cancel   # đổi giờ / huỷ hẹn
  uv run python -m services.publish.publish post-due <job> <post_id> # bài TikTok đã hẹn, đăng ngay (gateway gọi đúng giờ)

--edit sua.json = {"youtube": {"title": "…", "text": "…"}, "tiktok": {"text": "…"}} (sửa tay trước khi đăng).
Đăng thật luôn hỏi lại "Đăng? [y/N]" trừ khi có --yes (người đã xác nhận ở nơi khác, vd web UI).
Exit: 0 = xong / đăng được · 1 = có mục chặn / đăng lỗi · 2 = sai tham số / chưa hỗ trợ · 3 = người dùng không đồng ý.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

from services.publish import LABEL, PLATFORMS, connect, http, oauth, parse_platforms, preflight, publisher, record, run, state, tokens
from services.publish.draft import DraftError
from services.publish.http import redact


def _privacy(values: list[str]) -> dict:
    out = {}
    for item in values or []:
        k, sep, v = item.partition("=")
        if not sep or k.strip() not in PLATFORMS or not v.strip():
            raise ValueError(f"--privacy dạng nền_tảng=giá_trị (vd youtube=public), đang là {item!r}")
        out[k.strip()] = v.strip()
    return out


def _edits(path: Path | None) -> dict:
    if not path:
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    from services.publish import take_edit_file
    take_edit_file(path)                                       # the web UI task's temp file: read once, then gone
    if not isinstance(data, dict) or any(k not in PLATFORMS or not isinstance(v, dict) for k, v in data.items()):
        raise ValueError(f"{path}: cần dạng {{\"youtube\": {{\"title\": …, \"text\": …}}, …}}")
    return data


def _slot(args) -> str:
    slot = tokens.check_slot(getattr(args, "channel", None) or "")
    from libs.contracts import channels as channel          # read side (ADR-0018)
    if slot and not channel.path(slot).is_file():
        raise SystemExit(f"Không có kênh {slot} (library/channels/{slot}/channel.json)")
    return slot


def cmd_accounts(args) -> int:
    slot = _slot(args)
    with tokens.using(slot):
        accs = state.accounts()
        st_all = tokens.status()
    if slot:
        print(f"Tài khoản riêng của kênh {slot} (nền tảng chưa kết nối riêng: đăng bằng tài khoản chung của studio)")
    for p, st in st_all.items():
        app = "có mã app" if st["app"] else f"THIẾU {', '.join(st['missing'])}"
        conn = "chưa kết nối"
        if st["connected"]:
            name = (accs.get(p) or {}).get("name")
            conn = f"đã kết nối{f' · {name}' if name else ''}"
        print(f"{LABEL[p]:<16} {app} · {conn}")
    return 0


def _gateway_up(port: int) -> bool:
    try:
        return httpx.get(f"http://127.0.0.1:{port}/healthz", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


def cmd_connect(args) -> int:
    p = args.platform
    slot = _slot(args)
    if args.page_id and (p != "facebook" or not slot):
        print("--page-id chỉ dùng với: connect facebook --channel <kênh>", file=sys.stderr)
        return 2
    try:
        if p == "youtube":                                    # loopback server of this process
            with http.client() as c, tokens.using(slot):
                acc = publisher(p).connect(c)
        else:                                                 # the redirect goes to the gateway (Meta / TikTok URIs)
            port = connect.gateway_port()
            if not _gateway_up(port):
                print(f"Kết nối {LABEL[p]} cần gateway đang chạy (./run.sh): {LABEL[p]} gửi về địa chỉ của gateway "
                      f"(cổng {port}{', qua địa chỉ public VS Code → Ports' if p == 'tiktok' else ''}).", file=sys.stderr)
                return 1
            before = connect.result(p, slot)
            url = connect.start(p, slot, args.page_id)["url"]
            print(f"Mở link sau trong trình duyệt, đăng nhập và cho phép:\n\n{url}\n")
            end = time.monotonic() + connect.TTL_S
            while time.monotonic() < end:
                now = connect.result(p, slot)
                if now and now != before:
                    if not now["ok"]:
                        raise oauth.OAuthError(now["message"])
                    break
                time.sleep(1)
            else:
                raise oauth.OAuthError("hết 10 phút mà chưa đăng nhập xong — chạy lại lệnh connect")
            acc = state.accounts(slot).get(p) or {"name": "?"}
    except (oauth.OAuthError, http.PublishHTTPError) as exc:
        print(f"Không kết nối được: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nĐã huỷ.", file=sys.stderr)
        return 3
    print(f"\n✓ Đã kết nối {LABEL[p]}{f' cho kênh {slot}' if slot else ''}: {acc['name']} (token đã ghi vào .env)")
    return 0


def cmd_playlists(_args) -> int:
    try:
        with http.client() as c:
            items = publisher("youtube").playlists(c)
    except (http.PublishHTTPError, oauth.OAuthError) as exc:
        print(f"Không đọc được danh sách phát: {exc}", file=sys.stderr)
        return 1
    for it in items:
        print(f"{it['id']}  {it['title']}  ({it.get('count') or 0} video · {it.get('privacy') or '?'})")
    if not items:
        print("Kênh chưa có danh sách phát nào — tạo mới trong hộp thoại Đăng bài.")
    return 0


def cmd_disconnect(args) -> int:
    with http.client() as c, tokens.using(_slot(args)):
        ok = publisher(args.platform).disconnect(c)
    print(f"✓ Đã xoá token {LABEL[args.platform]} khỏi .env"
          + ("" if ok else " (chưa gỡ được quyền phía nền tảng — gỡ tay ở trang quản lý quyền, site/data-deletion.html)"))
    return 0


def _print(res: dict) -> None:
    print(f"Job {res['job']} · bản phát hành v{res['release'] or '?'}")
    for b in res["blocks"]:
        print(f"  ✘ {b}")
    for w in res["warnings"]:
        print(f"  ⚠ {w}")
    if res["checklist"]:
        print("  Checklist trước khi đăng:")
        for item in res["checklist"]:
            print(f"    [ ] {item}")
    lab = res.get("ai_label") or {}
    if lab.get("platforms"):
        how = {"auto": "studio tự bật", "app": "bật trong app TikTok lúc đăng", "manual": "bật tay sau khi đăng"}
        print("  Nhãn nội dung AI" + (f" (do AI tạo: {lab['made']})" if lab.get("made") else "") + ": "
              + " · ".join(f"{LABEL[p]} {how[h]}" for p, h in lab["platforms"].items()))
    if res.get("after"):
        print("  Sau khi đăng:")
        for item in res["after"]:
            print(f"    • {item}")
    for p, r in res["posts"].items():
        print(f"\n── {LABEL[p]} — {'✓ đăng được' if r['ok'] else '✘ chưa đăng được'}")
        for b in r["blocks"]:
            print(f"  ✘ {b}")
        for w in r["warnings"]:
            print(f"  ⚠ {w}")
        post = r["post"]
        if post:
            if post["title"]:
                print(f"  Tiêu đề: {post['title']}")
            print("  Nội dung:\n" + "\n".join(f"    {ln}" for ln in post["text"].splitlines()))
            extra = [f"caption {post['caption']}", f"quyền xem {post['privacy'] or '—'}",
                     f"nhãn AI {'tự bật' if post['ai_label'] else 'bật tay'}"]
            if post["publish_at"]:
                extra.append(f"hẹn {post['publish_at']}")
            if post.get("made_for_kids"):                                   # ADR-0053 K5
                extra.append("Dành cho trẻ em: Có")
            print("  " + " · ".join(extra))
        for i, step in enumerate(r["requests"], 1):
            head = f"  {i}. {step['step']}"
            if step.get("method"):
                head += f" — {step['method']} {step['url']}"
            print(head)
            for k in ("headers", "data", "json"):
                if step.get(k):
                    body = json.dumps(step[k], ensure_ascii=False, indent=2)
                    print("\n".join(f"       {ln}" for ln in body.splitlines()))
            if step.get("body"):
                print(f"       {step['body']}")
            if step.get("caption"):
                print("\n".join(f"       {ln}" for ln in step["caption"].splitlines()))


def cmd_post(args) -> int:
    try:
        platforms = parse_platforms(args.to)
        if args.caption is not None and not 1 <= args.caption <= 5:
            raise ValueError(f"--caption phải từ 1 đến 5, đang là {args.caption}")
        privacy = _privacy(args.privacy)
        edits = _edits(args.edit)
        yt = {**({"thumbnail": args.thumbnail} if args.thumbnail else {}), **({"playlist_id": args.playlist} if args.playlist else {})}
        if yt:
            edits["youtube"] = {**edits.get("youtube", {}), **yt}
    except (ValueError, OSError) as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 2
    if not preflight.job_exists(args.job):
        print(f"Lỗi: không có job {args.job}", file=sys.stderr)
        return 2
    try:
        res = preflight.check(args.job, platforms, caption=args.caption, privacy=privacy, edits=edits, at=args.at,
                              again=args.again, confirmed=args.confirm_checklist)
    except DraftError as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(redact(json.dumps(res, ensure_ascii=False, indent=2)))
    else:
        _print(res)
    if args.dry_run:
        return 0 if res["ok"] else 1
    not_yet = [p for p in platforms if p not in run.LIVE]
    if not_yet:
        print(f"\nĐăng thật chưa có cho {', '.join(LABEL[p] for p in not_yet)} (PB3 Facebook · PB4 TikTok) — "
              f"dùng --to {','.join(run.LIVE)}, hoặc --dry-run để xem trước.", file=sys.stderr)
        return 2
    if not res["ok"]:
        print("\n✘ Chưa đăng: còn mục chặn ở trên.", file=sys.stderr)
        return 1
    if not args.yes:
        try:
            answer = input(f"\nĐăng lên {', '.join(LABEL[p] for p in platforms)}? Bài đăng ra ngoài, không rút lại tự "
                           "động được. [y/N] ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes", "co", "có"):
            print("Không đăng.")
            return 3
    code = 0
    for p in platforms:
        def progress(done, total, p=p):
            print(f"\r  {LABEL[p]}: {done * 100 // max(total, 1)}% ({done // 1048576}/{total // 1048576} MB)",
                  end="", flush=True)
        try:
            post = run.post(args.job, p, caption=args.caption, privacy=privacy.get(p), edit=edits.get(p), at=args.at,
                            again=args.again, progress=progress)
        except (http.PublishHTTPError, oauth.OAuthError, DraftError) as exc:
            print(f"\n✘ {LABEL[p]}: {exc}", file=sys.stderr)
            code = 1
            continue
        except KeyboardInterrupt:
            print(f"\n⏸ {LABEL[p]}: dừng giữa chừng — chạy lại đúng lệnh này để tải tiếp.", file=sys.stderr)
            return 3
        if post["state"] == "scheduled" and p == "tiktok":
            print(f"\n⏰ {LABEL[p]}: đã hẹn {post['publish_at']} — gateway tự đăng đúng giờ (./run.sh phải đang chạy)")
            continue
        print(f"\n✓ {LABEL[p]}: {post['state']} · {post.get('url') or ''}")
        if post.get("note"):
            print(f"  ⚠ {post['note']}")
    return code


def cmd_status(args) -> int:
    if not preflight.job_exists(args.job):
        print(f"Lỗi: không có job {args.job}", file=sys.stderr)
        return 2
    if args.refresh:
        for post in record.load(args.job)["posts"]:
            try:
                run.refresh(args.job, post["id"])
            except (http.PublishHTTPError, oauth.OAuthError) as exc:
                print(f"⚠ {LABEL[post['platform']]}: không đọc được trạng thái — {exc}", file=sys.stderr)
    posts = record.load(args.job)["posts"]
    if not posts:
        print(f"Job {args.job} chưa đăng lần nào.")
    for post in posts:
        print(f"{post['id']}  {post['at'][:16].replace('T', ' ')}  {LABEL[post['platform']]:<16} v{post['release']}  "
              f"{post['state']}" + (f" (hẹn {post['publish_at'][:16].replace('T', ' ')})" if post.get("publish_at") else "")
              + (f"  {post['url']}" if post.get("url") else "") + (f"  lỗi: {post['error']}" if post.get("error") else "")
              + (f"  ⚠ {post['note']}" if post.get("note") else ""))
    return 0


def cmd_schedule(args) -> int:
    if not preflight.job_exists(args.job):
        print(f"Lỗi: không có job {args.job}", file=sys.stderr)
        return 2
    try:
        post = (run.cancel(args.job, args.post) if args.cancel else run.reschedule(args.job, args.post, args.at))
    except (run.ScheduleError, KeyError, DraftError) as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 2
    except (http.PublishHTTPError, oauth.OAuthError) as exc:
        print(f"✘ {exc}", file=sys.stderr)
        return 1
    print(f"✓ {LABEL[post['platform']]}: {'đã huỷ hẹn' if args.cancel else 'hẹn lại ' + post['publish_at']}"
          + (f" — {post['note']}" if post.get("note") else ""))
    return 0


def cmd_post_due(args) -> int:
    try:
        post = run.post_due(args.job, args.post)
    except (run.ScheduleError, KeyError) as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 2
    except (http.PublishHTTPError, oauth.OAuthError, DraftError) as exc:
        print(f"✘ {LABEL['tiktok']}: {exc}", file=sys.stderr)
        return 1
    print(f"✓ {LABEL[post['platform']]}: {post['state']}" + (f" — {post['note']}" if post.get("note") else ""))
    return 0


def cmd_series_post(args) -> int:
    from services.publish import series_publish as sp
    try:
        out = sp.post_episode(args.sid, args.n)
    except (sp.SeriesPublishError, FileNotFoundError, ValueError) as exc:
        print(f"✘ {exc}", file=sys.stderr)
        return 1
    except (http.PublishHTTPError, oauth.OAuthError, DraftError) as exc:
        print(f"✘ {exc} — tự đăng của series đã tạm dừng", file=sys.stderr)
        return 1
    print(f"✓ Series {args.sid} tập {out['n']} (#{out['job']}): "
          + (f"đã lên lịch {', '.join(LABEL[p] for p in out['posted'])} lúc {out.get('at')}" if out["posted"]
             else "đã đủ trên mọi nền tảng"))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="publish", description="Đăng video lên YouTube / Facebook Page / TikTok")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("accounts", help="mã app + kết nối của từng nền tảng")
    a.add_argument("--channel", help="tài khoản riêng của kênh (library/channels/<id>)")
    a.set_defaults(fn=cmd_accounts)
    sub.add_parser("playlists", help="danh sách phát của kênh YouTube (mã để dùng với --playlist)").set_defaults(fn=cmd_playlists)
    for name, fn, what in (("connect", cmd_connect, "đăng nhập 1 lần, token vào .env"),
                           ("disconnect", cmd_disconnect, "gỡ quyền + xoá token khỏi .env")):
        x = sub.add_parser(name, help=what)
        x.add_argument("platform", choices=PLATFORMS)
        x.add_argument("--channel", help="tài khoản riêng của kênh (docs/CHANNEL-PLAN.md P3); bỏ trống = tài khoản chung")
        if name == "connect":
            x.add_argument("--page-id", help="Facebook: Page của kênh (ghi FACEBOOK_PAGE_ID__<KÊNH> vào .env)")
        x.set_defaults(fn=fn)
    p = sub.add_parser("post", help="kiểm tra + xem trước (--dry-run) / đăng")
    p.add_argument("job")
    p.add_argument("--to", help="youtube,facebook,tiktok (mặc định: publish.platforms trong config)")
    p.add_argument("--caption", type=int, help="caption số mấy trong captions.md (1–5)")
    p.add_argument("--privacy", action="append", metavar="NỀN_TẢNG=GIÁ_TRỊ", help="vd youtube=public")
    p.add_argument("--at", help="hẹn giờ đăng, ISO 8601 (vd 2026-11-26T19:00:00+07:00)")
    p.add_argument("--edit", type=Path, help="file JSON sửa tiêu đề / nội dung từng nền tảng")
    p.add_argument("--thumbnail", help="YouTube: ảnh cảnh làm hình thu nhỏ (vd s01) | none (mặc định: config, s01)")
    p.add_argument("--playlist", help="YouTube: mã danh sách phát có sẵn (xem: publish.sh playlists)")
    p.add_argument("--confirm-checklist", action="store_true", help="đã đọc và làm xong checklist trước khi đăng")
    p.add_argument("--again", action="store_true", help="đăng lại dù bản này đã đăng lên nền tảng đó")
    p.add_argument("--dry-run", action="store_true", help="chỉ kiểm tra + in nội dung sẽ gửi, không gọi mạng")
    p.add_argument("--json", action="store_true", help="in kết quả dạng JSON")
    p.add_argument("--yes", action="store_true", help="không hỏi lại trước khi đăng (người đã xác nhận ở nơi khác)")
    p.set_defaults(fn=cmd_post)
    s = sub.add_parser("status", help="các lần đăng của job")
    s.add_argument("job")
    s.add_argument("--refresh", action="store_true", help="hỏi lại nền tảng trạng thái các bài đang xử lý / hẹn giờ")
    s.set_defaults(fn=cmd_status)
    sc = sub.add_parser("schedule", help="đổi giờ / huỷ một bài đang hẹn giờ")
    sc.add_argument("job")
    sc.add_argument("post", help="mã bài (pXXXXXXXX, xem status)")
    g = sc.add_mutually_exclusive_group(required=True)
    g.add_argument("--at", help="giờ mới, ISO 8601 (không múi giờ = publish.timezone)")
    g.add_argument("--cancel", action="store_true")
    sc.set_defaults(fn=cmd_schedule)
    sp_ = sub.add_parser("series-post", help="series tự đăng: lên lịch tập n (gateway gọi)")
    sp_.add_argument("sid")
    sp_.add_argument("n", type=int)
    sp_.set_defaults(fn=cmd_series_post)
    pd = sub.add_parser("post-due", help="bài TikTok đã hẹn: đăng ngay")
    pd.add_argument("job")
    pd.add_argument("post")
    pd.set_defaults(fn=cmd_post_due)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("publish", main, rc_kinds={2: "qa_failed"}, own_json=True))
