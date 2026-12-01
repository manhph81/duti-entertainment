"""Machine-readable result of a studio tool — so the runner knows WHAT happened, not only the exit code.

Every tool's entry point runs through `run(tool, main)`:

  python -m services.media.edit 0002            human output, as before
  python -m services.media.edit 0002 --json     human output → stderr, ONE JSON document → stdout
  STUDIO_RESULT=<file> …                      one JSON line appended to <file> (also through assets.sh / render.sh:
                                              the env var reaches every tool they start) — services/orchestrator/runner.py sets it

Record: {"tool", "job", "ok", "rc", "kind", "message", "wrote": [paths relative to the job], "data": {...},
         "warnings": [...], "elapsed_s"}
kind (when not ok): tool_error (a crash) · missing_tool (ffmpeg / model / venv) · missing_input (a file the step needs)
                    · qa_failed (made, but its QA failed) · incomplete (some parts missing) · user_input (bad argument)
Inside a tool: `from studio import result` then result.wrote(path) · result.data(k=v) · result.warn(msg) ·
result.fail(kind, msg). Calling them outside run() does nothing (tests call main() directly).
"""

from __future__ import annotations

import contextlib
import contextvars
import json
import os
import re
import sys
import time
import traceback
from pathlib import Path
from typing import Callable

KINDS = ("tool_error", "missing_tool", "missing_input", "qa_failed", "incomplete", "user_input")
ENV = "STUDIO_RESULT"
_current: contextvars.ContextVar[dict | None] = contextvars.ContextVar("studio_result", default=None)


def _rec() -> dict | None:
    return _current.get()


def job(job_id: str) -> None:
    r = _rec()
    if r is not None:
        r["job"] = job_id


def wrote(path: Path | str) -> None:
    r = _rec()
    if r is None:
        return
    p = str(path).replace(os.sep, "/")
    job_id = r.get("job")
    if job_id and f"/{job_id}/" in f"/{p}":                   # relative to THIS job's folder (last occurrence wins:
        r["wrote"].append(f"/{p}".rsplit(f"/{job_id}/", 1)[1])   # a data dir like …/2026/projects/ is not the job)
        return
    m = re.search(r"(?:^|/)\d{4}/((?:(?!\d{4}/)[^/]+/)*[^/]+)$", p)    # no job known: the last 4-digit folder
    r["wrote"].append(m.group(1) if m else p)


def data(**kv) -> None:
    r = _rec()
    if r is not None:
        r["data"].update(kv)


def warn(msg: str) -> None:
    r = _rec()
    if r is not None:
        r["warnings"].append(str(msg)[:500])


def fail(kind: str, msg: str) -> None:
    r = _rec()
    if r is not None:
        r["kind"], r["message"] = (kind if kind in KINDS else "tool_error"), str(msg)[:1500]


def _kind_of_exit(msg: str) -> str:
    low = msg.lower()
    if re.search(r"\b(ffmpeg|ffprobe|mflux|whisper|venv|uv)\b.*(not found|chưa cài|không có)|chưa cài|not installed", low):
        return "missing_tool"
    if re.search(r"not found|không thấy|thiếu|chưa có|no such file", low):
        return "missing_input"
    return "tool_error"


_FAIL_LINE = re.compile(r"^\s*(✘|⛔|❌|⚠ Còn thiếu|error:|lỗi:)", re.I)


class _Tee:
    """Passes writes through; remembers the last line that says why a tool failed ("✘ …"), and argparse's "error:"."""

    def __init__(self, stream):
        self.stream, self.buf, self.last_fail, self.usage_error = stream, "", "", ""

    def write(self, s: str) -> int:
        self.buf += s
        *done, self.buf = self.buf.split("\n")
        for ln in done:
            t = ln.strip()
            if _FAIL_LINE.match(t):
                self.last_fail = t
            if re.match(r"^[\w.-]+: error: ", t):          # argparse: "prog: error: the following arguments are required"
                self.usage_error = t
        return self.stream.write(s)

    def flush(self):
        return self.stream.flush()

    def __getattr__(self, name):
        return getattr(self.stream, name)


def run(tool: str, main: Callable[[list[str] | None], int], argv: list[str] | None = None, ok_rc: tuple[int, ...] = (0,),
        rc_kinds: dict[int, str] | None = None, own_json: bool = False) -> int:
    """_run under a span (ADR-0031): in the trace of whoever started this tool (env TRACEPARENT), else of its job."""
    from libs.platform import trace
    if tool == "trace":                                    # the viewer of traces adds nothing to the trace it shows
        return _run(tool, main, argv, ok_rc, rc_kinds, own_json)
    trace.setup(tool)
    job = next((a for a in (sys.argv[1:] if argv is None else argv) if re.fullmatch(r"\d{4}", str(a))), None)
    with trace.from_env(), trace.job_span(job, f"tool {tool}", tool=tool) as sp:
        rc = _run(tool, main, argv, ok_rc, rc_kinds, own_json)
        trace.set_attributes(sp, rc=rc, ok=rc in ok_rc)
    return rc


def _run(tool: str, main: Callable[[list[str] | None], int], argv: list[str] | None = None, ok_rc: tuple[int, ...] = (0,),
         rc_kinds: dict[int, str] | None = None, own_json: bool = False) -> int:
    """Run a tool's main(argv) and report its result (see module doc). Returns the exit code.
    rc_kinds: what a non-zero exit code means for this tool (default 2 = qa_failed); without an explicit result.fail()
    the message is the tool's last "✘ …" line."""
    args = list(sys.argv[1:] if argv is None else argv)
    # own_json: the tool's own argparse has --json (video_qa, hookscore, retention, publish) → it keeps it; --json-result = ours
    as_json = "--json-result" in args or ("--json" in args and not own_json)
    args = [a for a in args if a != "--json-result" and not (a == "--json" and as_json)]
    rec = {"tool": tool, "job": next((a for a in args if re.fullmatch(r"\d{4}", a)), None), "ok": False, "rc": 1,
           "kind": None, "message": "", "wrote": [], "data": {}, "warnings": []}
    token = _current.set(rec)
    t0 = time.perf_counter()
    rc = 1
    out = _Tee(sys.stderr if as_json else sys.stdout)
    err = _Tee(sys.stderr)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = main(args) or 0
    except SystemExit as exc:                                   # tools stop with SystemExit("lý do")
        if isinstance(exc.code, int) or exc.code is None:
            rc = exc.code or 0
        else:
            rc = 1
            msg = str(exc.code)
            print(msg, file=sys.stderr)
            if not rec["kind"]:
                fail(_kind_of_exit(msg), msg)
    except KeyboardInterrupt:
        rc = 130
        fail("tool_error", "bị dừng (Ctrl+C / runner dừng job)")
    except Exception as exc:                                    # a crash: keep the traceback in the log, say what in the result
        traceback.print_exc()
        rc = 1
        fail("tool_error", f"{type(exc).__name__}: {exc}")
    finally:
        _current.reset(token)
    rec["rc"] = int(rc)
    rec["ok"] = rc in ok_rc and not rec["kind"]
    if not rec["ok"] and not rec["kind"]:
        usage = err.usage_error or out.usage_error
        if usage and rc == 2:
            rec["kind"], rec["message"] = "user_input", usage[:1500]
        else:
            rec["kind"] = (rc_kinds or {}).get(rc) or ("qa_failed" if rc == 2 else "tool_error")
            said = out.last_fail or err.last_fail
            rec["message"] = (said.lstrip("✘⛔❌ ").strip() if said else "") or f"{tool} thoát với mã {rc}"
    rec["elapsed_s"] = round(time.perf_counter() - t0, 2)
    _emit(rec, as_json)
    return rc


def _emit(rec: dict, as_json: bool) -> None:
    line = json.dumps(rec, ensure_ascii=False)
    target = os.environ.get(ENV)
    if target:
        try:
            p = Path(target)
            p.parent.mkdir(parents=True, exist_ok=True)
            with open(p, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass
    if as_json:
        print(line, flush=True)


def read(path: Path) -> list[dict]:
    """Records of one runner call (several tools when it ran assets.sh / render.sh)."""
    if not path or not Path(path).is_file():
        return []
    out = []
    for ln in Path(path).read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(ln))
        except ValueError:
            continue
    return out


def explain(records: list[dict]) -> str | None:
    """One line for LINE / the job page: the first failed tool and why; None when every tool was ok (or none reported)."""
    bad = [r for r in records if not r.get("ok")]
    if not bad:
        return None
    r = bad[0]
    more = f" (+{len(bad) - 1} bước lỗi khác)" if len(bad) > 1 else ""
    return f"{r['tool']}: {r.get('message') or r.get('kind')}{more}"
