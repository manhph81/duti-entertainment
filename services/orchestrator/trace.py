"""The trace of a job (ADR-0031, PLAN G6.1): every span of it across the gateway, the services and the tools.

  uv run python -m services.orchestrator.trace 0005            # the tree: stage → activity → rpc → tool, with times
  uv run python -m services.orchestrator.trace 0005 --summary  # per stage: time, model calls, tokens, cost
  uv run python -m services.orchestrator.trace 0005 --json     # the spans (depth, parent) for a machine

Reads projects/_traces/*.jsonl (libs/platform/trace.py writes them; DUTI_TRACE=0 = none). --days N: only the last N
days of files (default: all that are kept). --all: also the HTTP / FastAPI spans of files written before they were left
out (2026-12-02).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path

from libs.platform import result
from libs.platform.trace import job_trace_id, trace_dir


FOREIGN = re.compile(r"^(fastapi\.|(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS) )")


def spans_of(job: str, days: int | None = None, everything: bool = False) -> list[dict]:
    folder = trace_dir()
    want = f"{job_trace_id(job):032x}"
    files = sorted(folder.glob("*.jsonl")) if folder.is_dir() else []
    if days:
        files = files[-days:]
    out = []
    for f in files:
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("trace_id") == want and (everything or not FOREIGN.match(row.get("name", ""))):
                out.append(row)
    return sorted(out, key=lambda r: (r["start"], r["end"]))


def tree(spans: list[dict]) -> list[dict]:
    """The spans in tree order, each with its depth (a span whose parent is not here is a top one)."""
    ids = {s["span_id"] for s in spans}
    kids: dict[str | None, list[dict]] = {}
    for s in spans:
        kids.setdefault(s["parent_id"] if s["parent_id"] in ids else None, []).append(s)
    out: list[dict] = []

    def walk(parent, depth):
        for s in kids.get(parent, []):
            out.append({**s, "depth": depth})
            walk(s["span_id"], depth + 1)
    walk(None, 0)
    return out


def _dur(s: dict) -> str:
    d = max(0.0, s["end"] - s["start"])
    return f"{d * 1000:.0f} ms" if d < 1 else f"{d:.1f} s" if d < 120 else f"{d / 60:.1f} phút"


def _line(s: dict) -> str:
    a = s.get("attrs") or {}
    bits = [f"{k}={a[k]}" for k in ("stage", "model", "engine", "tokens", "cost_usd", "rc", "error", "lane")
            if a.get(k) not in (None, "")]
    when = dt.datetime.fromtimestamp(s["start"]).strftime("%m-%d %H:%M:%S")
    mark = "✘ " if s.get("status") == "ERROR" or a.get("ok") is False else ""
    return f"{when}  {'  ' * s['depth']}{mark}{s['name']}  [{s.get('service')}] {_dur(s)}" + (f"  · {' '.join(bits)}" if bits else "")


def summary(spans: list[dict]) -> dict:
    by: dict[str, dict] = {}
    for s in spans:
        a = s.get("attrs") or {}
        st = a.get("stage")
        if not st:
            continue
        row = by.setdefault(st, {"stage": st, "seconds": 0.0, "model_calls": 0, "tokens": 0, "cost_usd": 0.0, "failed": 0})
        if s["name"].startswith("stage "):
            row["seconds"] += max(0.0, s["end"] - s["start"])
            row["failed"] += int(a.get("ok") is False)
        if s["name"] == "model call":
            row["model_calls"] += 1
            row["tokens"] += int(a.get("tokens") or 0)
            row["cost_usd"] += float(a.get("cost_usd") or 0)
    return {"stages": list(by.values()),
            "total": {"seconds": round(sum(r["seconds"] for r in by.values()), 1),
                      "model_calls": sum(r["model_calls"] for r in by.values()),
                      "tokens": sum(r["tokens"] for r in by.values()),
                      "cost_usd": round(sum(r["cost_usd"] for r in by.values()), 4)}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Trace của một job (ADR-0031)")
    ap.add_argument("job")
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--json", action="store_true", dest="as_json")
    ap.add_argument("--days", type=int)
    ap.add_argument("--all", action="store_true", dest="everything", help="cả span HTTP / FastAPI của file cũ")
    a = ap.parse_args(argv)
    spans = spans_of(a.job, a.days, a.everything)
    if not spans:
        print(f"✘ Chưa có trace nào của job {a.job} trong {Path('projects') / '_traces'} "
              "(DUTI_TRACE=0? hoặc job chạy trước G6.1)")
        return 1
    if a.summary:
        s = summary(spans)
        if a.as_json:
            print(json.dumps(s, ensure_ascii=False, indent=1))
            return 0
        for r in s["stages"]:
            print(f"{r['stage']:<12} {r['seconds']:8.1f} s  · {r['model_calls']} lần gọi model · {r['tokens']} token"
                  f" · ${r['cost_usd']:.4f}" + (f" · {r['failed']} lần lỗi" if r["failed"] else ""))
        t = s["total"]
        print(f"{'TỔNG':<12} {t['seconds']:8.1f} s  · {t['model_calls']} lần gọi model · {t['tokens']} token · ${t['cost_usd']:.4f}")
        return 0
    rows = tree(spans)
    if a.as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return 0
    print(f"Trace job {a.job} · {len(rows)} span · {f'{job_trace_id(a.job):032x}'}")
    for s in rows:
        print(_line(s))
    return 0


if __name__ == "__main__":
    raise SystemExit(result.run("trace", main, own_json=True))
