"""Build docs/STUDIO-GUIDE.md: the business / operating sections of AI-film-studio's README + its PLAN at the baseline,
word for word, module names rewritten by ADR-0016. The new README keeps the architecture; this file keeps the rest.

Usage: python tools/port/studio_guide.py [<source>]   (default: $PORT_SOURCE, else the baseline snapshot in docs/port/)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from port import layout  # noqa: E402

OUT = ROOT / "docs/STUDIO-GUIDE.md"
# README sections kept here (the rest is rewritten in README.md: §1, §2 diagram, §5, §8)
KEEP = ["### 2.1.", "## 3.", "## 4.", "## 6.", "## 7.", "## 9.", "## 10."]
HEADER = """# Hướng dẫn studio (nghiệp vụ + vận hành) — kế thừa từ AI-film-studio

> **Nguyên văn** các mục nghiệp vụ / vận hành của README và PLAN của AI-film-studio ở commit baseline `{commit}`
> ([docs/port/BASELINE.md](port/BASELINE.md)); chỉ đổi tên module theo [ADR-0016](adr/0016-python-package-layout.md)
> (`studio/…`, `gateway/…` → `services/…`, `libs/…`). Sinh bằng `python tools/port/studio_guide.py` — đừng sửa tay,
> sửa nghiệp vụ thì ghi ở [SPEC.md](../SPEC.md) / ADR. Kiến trúc mới (Orchestrator + Saga, service, profile) ở
> [README.md](../README.md). Đường dẫn `~/AI-film-studio` trong ví dụ là thư mục repo cũ: ở đây là thư mục repo này.

**Mục lục:** {toc}

---
"""


def sections(text: str) -> list[tuple[str, str]]:
    """README → [(heading line, block until the next heading of the same or higher level)]."""
    lines = text.splitlines(keepends=True)
    heads = [i for i, ln in enumerate(lines) if re.match(r"^#{2,3} ", ln)]
    out = []
    for n, i in enumerate(heads):
        level = len(lines[i]) - len(lines[i].lstrip("#"))
        end = next((j for j in heads[n + 1:] if len(lines[j]) - len(lines[j].lstrip("#")) <= level), len(lines))
        out.append((lines[i].strip(), "".join(lines[i:end])))
    return out


def build(source: "Path | str | None") -> str:
    files = layout.extract(source, layout.BASELINE, ["README.md", "PLAN.md"])
    readme = files["README.md"].decode("utf-8")
    plan = files["PLAN.md"].decode("utf-8")
    blocks = []
    for head, body in sections(readme):
        if any(head.startswith(k + " ") for k in KEEP):          # the section itself (its subsections come with it)
            blocks.append(body.rstrip() + "\n")
    picked = [b.splitlines()[0] for b in blocks]
    missing = [k for k in KEEP if not any(p.startswith(k) for p in picked)]
    if missing:
        raise SystemExit(f"README sections not found at the baseline: {missing}")
    plan_block = "## Phụ lục — PLAN của AI-film-studio tại baseline (trạng thái P1 · P3 · Đăng bài)\n\n" + \
                 re.sub(r"^# ", "### ", plan, flags=re.M)
    toc = " · ".join(re.sub(r"^#+\s*", "", p) for p in picked) + " · Phụ lục PLAN"
    body = HEADER.format(commit=layout.BASELINE, toc=toc) + "\n" + "\n".join(blocks) + "\n" + plan_block
    body = layout.rewrite_text(body, python=False)
    # links of the source README are relative to its root; this file lives in docs/
    body = re.sub(r"\]\((?!https?://|#|\.\./|port/|adr/)(docs/)?([^)]+)\)",
                  lambda m: f"]({m.group(2)})" if m.group(1) else f"](../{m.group(2)})", body)
    return body


def main(argv: list[str]) -> int:
    source = argv[0] if argv else None          # None: $PORT_SOURCE, else the baseline snapshot in docs/port/ (ADR-0052)
    OUT.write_text(build(source), encoding="utf-8")
    print(f"→ {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
