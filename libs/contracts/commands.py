"""Parse LINE text messages and postback data into commands — the command contract between edge, notify, bff and the
orchestrator (ADR-0018). Moved word for word from services/notify/commands.py (AI-film-studio gateway/commands.py),
which re-exports it; pure functions, no IO.

Text:
  video <chủ đề> | <đối tượng> | <giây>      (đối tượng, giây tùy chọn)
  status [#0002]   resume #0002   cancel #0002   quota   help
  sửa #0002 <góp ý>                          (góp ý cho stage đang chờ duyệt)
  nhạc #0002 [ai | <số bài> [từ] [dài]]      (chọn / đổi nhạc nền; không tham số → gửi lại danh sách)
  giữ nhạc cũ #0002 · hủy nhạc #0002         (bỏ việc đổi nhạc của video đã xong)
  series <chủ đề> | <số tập> | <đối tượng> | <giây>   (docs/SERIES-PLAN.md S4; chỉ "series" = danh sách series)
Postback (from buttons): action=<pick|approve|revise|redo|cancel|music>&job=0002[&angle=a1|&scenes=s03,s07|&pick=ai|1]
                         action=series&series=S01&do=approve|cancel
"""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass, field


@dataclass
class Command:
    name: str                       # video | status | resume | reopen (app only) | pause | cancel | quota | help | feedback | pick | approve | revise | redo | unknown
    job: str | None = None
    args: dict = field(default_factory=dict)


_JOB = re.compile(r"#?(\d{1,4})\b")


def _job(text: str) -> str | None:
    m = _JOB.search(text)
    return f"{int(m.group(1)):04d}" if m else None


def parse_text(raw: str) -> Command:
    t = raw.strip()
    low = t.lower()
    if low.startswith(("cách sửa", "cach sua")):                  # the fixes of a failed job again (Runner._fix, no fix id)
        job = _job(t)
        return Command("fix", job=job, args={}) if job else Command("help", args={"error": "Ví dụ: cách sửa #0017"})
    if low == "series" or low.startswith("series ") or low.startswith("series:"):
        parts = [p.strip() for p in t[6:].strip(" :").split("|")]
        if not parts or not parts[0]:
            return Command("series", args={"do": "list"})
        args = {"topic": parts[0]}
        if len(parts) > 1 and parts[1]:
            if not parts[1].isdigit() or not 3 <= int(parts[1]) <= 10:
                return Command("help", args={"error": "Số tập 3–10. Ví dụ: series Quản lý tiền cho Gen Z | 5"})
            args["episodes"] = int(parts[1])
        if len(parts) > 2 and parts[2]:
            args["audience"] = parts[2]
        if len(parts) > 3 and parts[3]:
            if not parts[3].isdigit() or not 15 <= int(parts[3]) <= 180:
                return Command("help", args={"error": "Độ dài mỗi tập phải là số giây 15–180"})
            args["duration"] = int(parts[3])
        return Command("series", args=args)
    if low.startswith("video"):
        parts = [p.strip() for p in t[5:].strip(" :").split("|")]
        topic = parts[0] if parts else ""
        if not topic:
            return Command("help", args={"error": "Thiếu chủ đề. Ví dụ: video 5 mẹo ngủ ngon | Gen Z | 60"})
        args = {"topic": topic}
        if len(parts) > 1 and parts[1]:
            args["audience"] = parts[1]
        if len(parts) > 2 and parts[2]:
            if not parts[2].isdigit() or not 15 <= int(parts[2]) <= 180:
                return Command("help", args={"error": "Độ dài phải là số giây 15–180"})
            args["duration"] = int(parts[2])
        return Command("video", args=args)
    # before "hủy …" (= cancel the whole job): undo only the music change of a finished job
    m = re.match(r"^(?:giữ nhạc cũ|giu nhac cu|(?:hủy|huỷ|huy) (?:đổi )?(?:nhạc|nhac))\s+#?(\d{1,4})\s*$", t, re.I) or \
        re.match(r"^(?:nhạc|nhac|music)\s+#?(\d{1,4})\s+(?:hủy|huỷ|huy|giữ|giu|cũ|cu|keep|cancel)\s*$", t, re.I)
    if m:
        return Command("music", job=f"{int(m.group(1)):04d}", args={"pick": "keep"})
    for name, words in (("approve", ("duyệt", "duyet", "ok", "approve")), ("status", ("status", "trạng thái")), ("resume", ("resume", "tiếp tục", "chạy tiếp")),
                        ("pause", ("pause", "tạm dừng", "tam dung")), ("cancel", ("cancel", "hủy", "huỷ")), ("quota", ("quota",)), ("help", ("help", "hướng dẫn", "?"))):
        if any(low == w or low.startswith(w + " ") for w in words):
            rest = t[len(next(w for w in words if low.startswith(w))):]
            args = {"confirm": "1"} if name == "cancel" and re.search(r"\b(ok|yes|chắc|chac|có|co)\s*$", rest, re.I) else {}
            return Command(name, job=_job(rest), args=args)
    m = re.match(r"^(sửa|sua|góp ý|gop y)\s+#?(\d{1,4})\s+(.+)$", t, re.I | re.S)
    if m:
        return Command("feedback", job=f"{int(m.group(2)):04d}", args={"text": m.group(3).strip()})
    m = re.match(r"^(nhạc|nhac|music)\s+#?(\d{1,4})(?:\s+(.*))?$", t, re.I | re.S)
    if m:
        job, rest = f"{int(m.group(2)):04d}", (m.group(3) or "").split()
        if not rest:
            return Command("music", job=job, args={"pick": "list"})
        args = {"pick": "ai" if rest[0].lower() in ("ai", "0") else rest[0]}
        if args["pick"] != "ai" and not rest[0].isdigit():
            return Command("help", args={"error": "Ví dụ: nhạc #0003 ai · nhạc #0003 1 · nhạc #0003 1 0:45 65"})
        if len(rest) > 1:
            args["from"] = rest[1]
        if len(rest) > 2:
            args["length"] = rest[2]
        return Command("music", job=job, args=args)
    return Command("unknown", args={"text": t})


def parse_postback(data: str) -> Command:
    q = {k: v[0] for k, v in urllib.parse.parse_qs(data).items()}
    action = q.pop("action", "unknown")
    job = q.pop("job", None)
    return Command(action if action in {"pick", "approve", "revise", "redo", "cancel", "music", "series", "fix"} else "unknown", job=job, args=q)


# ---- the message form of a Command (ADR-0020): libs/contracts/messages/Command.v1.schema.json. In process the
# dataclass is passed as it is; this is what goes into a Temporal signal / activity from G4.
VERSION = 1


def to_message(cmd: Command) -> dict:
    return {"version": VERSION, "name": cmd.name, "job": cmd.job, "args": dict(cmd.args)}


def from_message(msg: dict) -> Command:
    if msg.get("version") != VERSION:
        raise ValueError(f"Command version {msg.get('version')!r} is not read here (reads {VERSION})")
    return Command(msg["name"], job=msg.get("job"), args=dict(msg.get("args") or {}))


HELP = """🎬 AI Film Studio — lệnh:
• video <chủ đề> | <đối tượng> | <giây>
  vd: video Đêm nay khi bạn ngủ, não bạn làm gì? | Gen Z | 60
• status [#0002] — tiến độ
• resume #0002 — chạy tiếp job đang dừng
• tạm dừng #0002 — dừng job ngay (bước đang chạy bỏ dở, Chạy tiếp thì làm lại bước đó)
• cancel #0002 — hủy CẢ job (bot hỏi lại để xác nhận)
• duyệt #0002 — duyệt bước đang chờ
• sửa #0002 <góp ý> — sửa bước đang chờ duyệt (ảnh: sửa #0002 s03,s07)
• nhạc #0002 ai | nhạc #0002 1 0:45 65 — chọn/đổi nhạc nền (bài 1, từ 0:45, dài 65s)
• giữ nhạc cũ #0002 — bỏ đổi nhạc, giữ video đã có (cancel #0002 = hủy CẢ job)
• cách sửa #0002 — các cách sửa job lỗi (⭐ = nhanh nhất), bấm để làm
• quota — số video hôm nay
• series <chủ đề> | <số tập> — series nhiều tập (tự duyệt các tập; kế hoạch gửi về đây để duyệt)
  vd: series Quản lý tiền cho Gen Z | 5   ·   series — danh sách series"""
