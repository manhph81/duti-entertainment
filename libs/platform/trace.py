"""Observability (ADR-0031, PLAN G6.1): OpenTelemetry spans of a job across every process, JSON logs beside the text ones.

  trace.setup("gateway")                       # once per process (the gateway's lifespan, rpc.serve, result.run)
  with trace.job_span("0005", "stage script", stage="script"):   # a job's spans share ONE trace: job_trace_id(job)
      ...
  with trace.span("rpc qa.script_review"):     # child of whatever is current (a job's span → same trace)
  headers |= trace.inject()  /  with trace.extracted(headers): …     # W3C traceparent across RPC (libs/common/rpc.py)
  env["TRACEPARENT"] = trace.traceparent()     # a child tool (assets.sh, python -m services…) continues the trace
  trace.log("gateway", "↻ khởi động lại", job="0005")               # projects/_logs/<day>.jsonl, with the trace ids

Spans go to projects/_traces/<YYYY-MM-DD>.jsonl (one per line; several processes append, each line under a lock),
kept DUTI_TRACE_KEEP_DAYS days (14). OTEL_EXPORTER_OTLP_ENDPOINT set and opentelemetry-exporter-otlp installed: also
sent there. DUTI_TRACE=0 turns everything off (tests/conftest.py does) — then every function here is a no-op.

Attributes are an allow-list (ALLOWED): never a prompt, an answer, a token / key, a URL with its query, .env — rule 8.
Only the studio's own spans are recorded: a library that traces by itself (FastAPI: one span per request with its
url.query — an OAuth callback's ?code=&state=, a signed /media link) gets a no-op tracer; the exporter keeps ALLOWED
attributes only, whatever made the span.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import json
import os
import threading
import time
from pathlib import Path
from typing import Iterator

ALLOWED = {"job", "stage", "engine", "model", "fallback_from", "service", "method", "tool", "kind", "lane", "status",
           "ok", "error", "reason", "code", "tokens_in", "tokens_out", "tokens", "cost_usd", "elapsed_s", "attempt",
           "rc", "bytes", "calls", "count"}
MAX_TEXT = 200
_lock = threading.Lock()
_ready: dict[str, object] = {}                         # "provider" → TracerProvider, "service" → name


def enabled() -> bool:
    return os.environ.get("DUTI_TRACE", "1").strip() not in ("0", "false", "no", "off")


def _dirs() -> tuple[Path, Path]:
    from libs.platform.platform import data_dir
    return data_dir() / "_traces", data_dir() / "_logs"


def trace_dir() -> Path:
    """projects/_traces/ — where the spans are (services/orchestrator/trace.py reads it)."""
    return _dirs()[0]


def _day_file(folder: Path, when: float | None = None) -> Path:
    day = dt.datetime.fromtimestamp(when or time.time()).strftime("%Y-%m-%d")
    return folder / f"{day}.jsonl"


def _append(f: Path, line: str) -> None:
    """One line, whole, even when several processes write the same file (gateway + 7 services + tools)."""
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f, "a", encoding="utf-8") as fh:
        try:
            import fcntl                                  # POSIX (macOS / WSL2) — rule 4: lives in libs/platform
            fcntl.flock(fh, fcntl.LOCK_EX)
        except ImportError:
            pass
        fh.write(line + "\n")


def job_trace_id(job: str) -> int:
    """The trace of a job: the first 128 bits of sha256("duti-job:<job>") — the same in every process, every day."""
    return int(hashlib.sha256(f"duti-job:{job}".encode()).hexdigest()[:32], 16) or 1


def _clean(attrs: dict) -> dict:
    out = {}
    for k, v in attrs.items():
        if k not in ALLOWED or v is None:
            continue
        if isinstance(v, (bool, int, float)):
            out[k] = v
        else:
            out[k] = str(v)[:MAX_TEXT]
    return out


class FileExporter:
    """SpanExporter: one JSON object per span → projects/_traces/<day of its end>.jsonl."""

    def export(self, spans):
        from opentelemetry.sdk.trace.export import SpanExportResult
        trace_dir, _ = _dirs()
        for s in spans:
            ctx, parent = s.get_span_context(), s.parent
            if not s.instrumentation_scope or s.instrumentation_scope.name != "duti":
                continue                                  # not ours (see setup): never written
            row = {"trace_id": f"{ctx.trace_id:032x}", "span_id": f"{ctx.span_id:016x}",
                   "parent_id": f"{parent.span_id:016x}" if parent else None, "name": s.name,
                   "service": s.resource.attributes.get("service.name"), "pid": os.getpid(),
                   "start": s.start_time / 1e9, "end": (s.end_time or s.start_time) / 1e9,
                   "status": s.status.status_code.name,
                   "attrs": {k: v for k, v in (s.attributes or {}).items() if k in ALLOWED}}
            _append(_day_file(trace_dir, row["end"]), json.dumps(row, ensure_ascii=False))
        return SpanExportResult.SUCCESS

    def shutdown(self):
        pass

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True


def _studio_only_provider():
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.trace import NoOpTracer

    class StudioOnly(TracerProvider):
        """The studio's tracer ("duti") records; any other library's (FastAPI…) is a no-op — its spans carry what the
        allow-list exists to keep out (url.query)."""

        def get_tracer(self, instrumenting_module_name, *args, **kwargs):
            if instrumenting_module_name != "duti":
                return NoOpTracer()
            return super().get_tracer(instrumenting_module_name, *args, **kwargs)
    return StudioOnly


def setup(service: str) -> None:
    """Once per process: the provider of `service` (no-op when DUTI_TRACE=0 or already done)."""
    if not enabled():
        return
    with _lock:
        if "provider" in _ready:
            return
        from opentelemetry import trace as ot
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor
        _StudioOnly = _studio_only_provider()
        provider = _StudioOnly(resource=Resource.create({"service.name": service}))
        provider.add_span_processor(SimpleSpanProcessor(FileExporter()))   # a killed process loses nothing it ended
        if os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
            try:
                from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
                provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
            except ImportError:
                print("⚠ OTEL_EXPORTER_OTLP_ENDPOINT đặt nhưng chưa cài opentelemetry-exporter-otlp-proto-http — chỉ ghi file",
                      flush=True)
        ot.set_tracer_provider(provider)
        _ready.update(provider=provider, service=service)
    _prune()


def _prune() -> None:
    keep = int(os.environ.get("DUTI_TRACE_KEEP_DAYS") or 14)
    cutoff = (dt.date.today() - dt.timedelta(days=keep)).strftime("%Y-%m-%d")
    for folder in _dirs():
        for f in folder.glob("*.jsonl") if folder.is_dir() else []:
            if f.stem < cutoff:
                with contextlib.suppress(OSError):
                    f.unlink()


def _tracer():
    from opentelemetry import trace as ot
    return ot.get_tracer("duti")


@contextlib.contextmanager
def span(name: str, kind: str = "internal", **attrs) -> Iterator[object]:
    """A span under the current one (a job's span → the job's trace). Yields it (set_attributes(trace.clean(...)))."""
    if not enabled() or "provider" not in _ready:
        yield None
        return
    from opentelemetry.trace import SpanKind, Status, StatusCode
    k = {"client": SpanKind.CLIENT, "server": SpanKind.SERVER}.get(kind, SpanKind.INTERNAL)
    with _tracer().start_as_current_span(name, kind=k, attributes=_clean(attrs), record_exception=False,
                                         set_status_on_exception=False) as s:
        try:
            yield s
        except BaseException as exc:                      # the class only — its text may carry a prompt / path
            s.set_status(Status(StatusCode.ERROR))
            s.set_attribute("error", type(exc).__name__)
            raise


@contextlib.contextmanager
def job_span(job: str | None, name: str, **attrs) -> Iterator[object]:
    """A span in the trace of : under the current span when that one is already in it, else a new piece of the
    job's trace (its trace id derived from the job id — the parent is the job itself, not a span)."""
    if not enabled() or "provider" not in _ready or not job:
        with span(name, **attrs) as s:
            yield s
        return
    with _job_context(job), span(name, job=job, **attrs) as s:
        yield s


def record(name: str, start: float, end: float, job: str | None = None, **attrs) -> None:
    """A span that already happened (a model call counted after it ended): start / end in seconds since the epoch,
    in the trace of `job` (under the current span when that one is in it)."""
    if not enabled() or "provider" not in _ready:
        return
    with _job_context(job):
        s = _tracer().start_span(name, start_time=int(start * 1e9), attributes=_clean({"job": job, **attrs}))
        s.end(end_time=int(end * 1e9))


@contextlib.contextmanager
def _job_context(job: str | None) -> Iterator[None]:
    if not job:
        yield
        return
    from opentelemetry import context, trace as ot
    from opentelemetry.trace import NonRecordingSpan, SpanContext, TraceFlags
    tid = job_trace_id(job)
    cur = ot.get_current_span().get_span_context()
    if cur.is_valid and cur.trace_id == tid:
        yield
        return
    root = SpanContext(trace_id=tid, span_id=int(hashlib.sha256(f"duti-job-root:{job}".encode()).hexdigest()[:16], 16),
                       is_remote=True, trace_flags=TraceFlags(TraceFlags.SAMPLED))
    token = context.attach(ot.set_span_in_context(NonRecordingSpan(root)))
    try:
        yield
    finally:
        context.detach(token)


def set_attributes(s, **attrs) -> None:
    if s is not None:
        s.set_attributes(_clean(attrs))


# ---- propagation ----------------------------------------------------------------------------------------------------
def inject() -> dict:
    """{"traceparent": …} of the current span (empty when tracing is off or nothing is current)."""
    if not enabled() or "provider" not in _ready:
        return {}
    from opentelemetry.propagate import inject as _inject
    carrier: dict = {}
    _inject(carrier)
    return carrier


def traceparent() -> str:
    return inject().get("traceparent", "")


@contextlib.contextmanager
def extracted(carrier: dict | None) -> Iterator[None]:
    """The caller's span as the current one (an RPC request's headers, or {"traceparent": env TRACEPARENT})."""
    if not enabled() or "provider" not in _ready or not carrier:
        yield
        return
    from opentelemetry import context
    from opentelemetry.propagate import extract
    tp = carrier.get("traceparent") or carrier.get("Traceparent")
    if not tp:
        yield
        return
    token = context.attach(extract({"traceparent": tp}))
    try:
        yield
    finally:
        context.detach(token)


def from_env() -> contextlib.AbstractContextManager:
    """A child tool: continue the trace of whoever started it (env TRACEPARENT)."""
    return extracted({"traceparent": os.environ.get("TRACEPARENT", "")})


# ---- JSON logs ------------------------------------------------------------------------------------------------------
def log(service: str | None, msg: str, job: str | None = None, stage: str | None = None, level: str = "info") -> None:
    """One line of projects/_logs/<day>.jsonl, beside the text line (dev.sh / gateway.log are unchanged). service None =
    this process's (setup())."""
    if not enabled():
        return
    row = {"ts": dt.datetime.now().astimezone().isoformat(timespec="milliseconds"), "level": level,
           "service": service or _ready.get("service") or "cli",
           "pid": os.getpid(), "job": job, "stage": stage, "msg": msg}
    if "provider" in _ready:
        from opentelemetry import trace as ot
        c = ot.get_current_span().get_span_context()
        if c.is_valid:
            row["trace_id"], row["span_id"] = f"{c.trace_id:032x}", f"{c.span_id:016x}"
    if job and "trace_id" not in row:
        row["trace_id"] = f"{job_trace_id(job):032x}"
    try:
        _append(_day_file(_dirs()[1]), json.dumps(row, ensure_ascii=False))
    except OSError:
        pass                                              # a log line must never stop the studio


def _reset_for_tests() -> None:
    """Forget the provider (tests turn tracing on in one test only)."""
    _ready.clear()
    from opentelemetry import trace as ot
    ot._TRACER_PROVIDER_SET_ONCE = type(ot._TRACER_PROVIDER_SET_ONCE)()     # noqa: SLF001 — tests only
    ot._TRACER_PROVIDER = None                                              # noqa: SLF001
