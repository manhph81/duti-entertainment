"""Internal RPC between service processes (ADR-0024): one port = one process, called like the in-process adapter.

Server (`python -m services.<svc>.serve --port <p>`, built by `serve()` below):
  GET  /healthz          → {"ok": true, "service", "pid", "store"}
  POST /rpc/<method>     {"args": {<parameter>: <value>}} → 200 {"result": …} | 500 {"error": {type, module, message, args}}
  Both need the header X-Duti-Service-Token = env DUTI_SERVICE_TOKEN (random per gateway start); else 401. It listens on
  127.0.0.1 only and exits when its parent (the gateway's supervisor, services/edge/supervisor.py) is gone.

Client: `remote_adapter(svc, Protocol)` — a class with every method of the Protocol, same parameters (tests/harness/
test_ports.py checks it like an in-process adapter). URL from env DUTI_SVC_<SVC>_URL, token from DUTI_SERVICE_TOKEN
(the supervisor sets both; child processes of the gateway inherit them). A service that does not answer raises
ServiceUnavailable — it never runs in-process instead. An error of the service comes back as the same class with the
same arguments when it is a builtin / subprocess / json / libs.* exception; a class of services.* comes back as its
nearest base that is one (services.publish PublishHTTPError → libs.contracts PublishError, ADR-0026: the caller's
`except` still catches it), with the same text and attributes; else RemoteError with the same text.

Values: JSON, plus Path {"$path"}, set {"$set"}, tuple {"$tuple"}, bytes {"$bytes": base64}, datetime / date / timedelta
{"$datetime": ISO 8601 with its zone} {"$date"} {"$timedelta": seconds} (ADR-0026), a dict whose keys are not plain
strings {"$dict"}, and a dataclass of libs.* {"$type": "module:Name", "fields"} (e.g.
libs.contracts.music_library.Suggestion).

Call context (ADR-0027): the contextvars of libs.* listed in CONTEXT go with every request (their dict value), are set
for that call in the service, and come back — the caller's dict is updated in place (e.g. libs.contracts.engines'
creative_call: model, fallbacks in; fallback_from / fallback_note out). Nothing else travels implicitly.
Timeout: a call with a timeout_s / timeout / budget_s argument waits that long + 60 s; else config/services.yaml.
Output: what a call prints (stdout of its own thread, in the service) comes back with the answer and is written to the
caller's stdout — a caller that captures it (bff's redirect_stdout around stage_cli_approve_message, result.run of a
CLI) sees what it saw in-process.

Which ports are remote: config/services.yaml `remote: [...]` (children the gateway starts) + `gateway: [...]` (served
by the gateway itself on its internal socket, ADR-0025: edge), both overridden by env DUTI_SERVICES_REMOTE ("a,b";
"" = none). A process never calls itself remotely (env DUTI_SERVICE_SELF: the service's own process; the gateway sets
"edge"). libs/common/ports.py asks `remote_services()` + `address()`.
"""

# no "from __future__ import annotations": FastAPI must see the real Request class of make_app()
import dataclasses
import base64
import contextvars
import datetime as dt
import functools
import hmac
import importlib
import inspect
import json
import io
import os
import sys
import threading
import time
from pathlib import Path, PurePath
from typing import Any, Callable

import yaml

from libs.platform import PROJECT_ROOT
from libs.platform.env import get_secret

HEADER = "X-Duti-Service-Token"
TOKEN_ENV = "DUTI_SERVICE_TOKEN"
REMOTE_ENV = "DUTI_SERVICES_REMOTE"
SELF_ENV = "DUTI_SERVICE_SELF"          # this process's own services ("catalog"; the gateway: "edge,orchestrator")
CALLER_HEADER = "X-Duti-Caller"          # which service calls (ADR-0028: the gateway frees what a dead one held)
HOST = "127.0.0.1"                      # never the LAN, never a public port
CONFIG = PROJECT_ROOT / "config" / "services.yaml"
DEFAULT_TIMEOUT_S = 30.0
# contextvars that travel with a call, both ways (ADR-0027): name → "module:attribute" of libs.*
CONTEXT = {"creative_call": "libs.contracts.engines:_CALL"}
TIMEOUT_ARGS = ("timeout_s", "timeout", "budget_s")       # a call that says how long it may take: + TIMEOUT_MARGIN_S
TIMEOUT_MARGIN_S = 60.0
_MISSING = object()
_caller = contextvars.ContextVar("rpc_caller", default=None)
# exceptions rebuilt as themselves on the caller's side (anything else: RemoteError with the same text)
SAFE_ERROR_MODULES = ("builtins", "subprocess", "json.decoder")


class ServiceUnavailable(RuntimeError):
    """The service process does not answer (not started, crashed, wrong token)."""

    def __init__(self, svc: str, why: str = ""):
        super().__init__(svc, why)                  # args = (svc, why): rebuilt as itself when it crosses RPC again
        self.svc, self.why = svc, why

    def __str__(self) -> str:
        return f"Service {self.svc} không trả lời{': ' + self.why if self.why else ''}"


class RemoteError(RuntimeError):
    """An error of the service whose class cannot be rebuilt here (e.g. a class of services.*)."""

    def __init__(self, svc: str, kind: str, message: str):
        super().__init__(message)
        self.svc, self.kind = svc, kind


# ---- which ports are remote ----------------------------------------------------------------------------------------

@functools.lru_cache(maxsize=1)
def config() -> dict:
    try:
        return yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}
    except OSError:
        return {}


def remote_services() -> set[str]:
    raw = os.environ.get(REMOTE_ENV)
    if raw is not None:
        names = [x.strip() for x in raw.split(",")]
    else:
        names = [*(config().get("remote") or []), *(config().get("gateway") or [])]
    return {n for n in names if n} - own()


def own() -> set[str]:
    """The services this process is (env DUTI_SERVICE_SELF, comma separated): never called over RPC from here."""
    return {x.strip() for x in os.environ.get(SELF_ENV, "").split(",") if x.strip()}


_caller: "contextvars.ContextVar[str | None]"


def caller() -> str | None:
    """Inside a /rpc call: the service that made it (its DUTI_SERVICE_SELF); None in-process or unnamed."""
    return _caller.get()


def children() -> set[str]:
    """What the gateway starts as child processes: the remote services it does not serve itself."""
    return remote_services() - set(config().get("gateway") or [])


def hosted() -> set[str]:
    """The remote services the gateway serves itself on its internal socket (edge, ADR-0025)."""
    return remote_services() & set(config().get("gateway") or [])


def url_env(svc: str) -> str:
    return f"DUTI_SVC_{svc.upper()}_URL"


def address(svc: str) -> str | None:
    """http://127.0.0.1:<port> of a running service, set by the supervisor; None in a process it did not start (a CLI
    run by hand is its own composition root: its ports stay in-process)."""
    return os.environ.get(url_env(svc)) or None


def bind_host() -> str:
    """Host RPC servers bind: 127.0.0.1 in `local`; DUTI_RPC_HOST (e.g. 0.0.0.0) inside container networks."""
    raw = (os.environ.get("DUTI_RPC_HOST") or "").strip()
    return raw if raw in (HOST, "0.0.0.0") else HOST


def hosted_port(svc: str) -> int | None:
    """Optional fixed port for a gateway-hosted RPC service (env DUTI_SVC_<SVC>_PORT, used in compose)."""
    raw = (os.environ.get(f"DUTI_SVC_{svc.upper()}_PORT") or "").strip()
    try:
        p = int(raw)
        return p if 1 <= p <= 65535 else None
    except ValueError:
        return None


def service_token() -> str:
    return os.environ.get(TOKEN_ENV) or get_secret(TOKEN_ENV) or ""


def timeout_s(svc: str, method: str, args: dict | None = None) -> float:
    t = config().get("timeout_s") or {}
    base = float(t.get(f"{svc}.{method}", t.get("default", DEFAULT_TIMEOUT_S)))
    for name in TIMEOUT_ARGS:
        v = (args or {}).get(name)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
            return max(base, float(v) + TIMEOUT_MARGIN_S)
    return base


@functools.lru_cache(maxsize=None)
def _context_var(name: str):
    module, _, attr = CONTEXT[name].partition(":")
    return getattr(importlib.import_module(module), attr)


def context_out() -> dict:
    """The CONTEXT values of this call (only those set: a ContextVar's shared default is never sent nor written)."""
    out = {}
    for name in CONTEXT:
        v = _context_var(name).get(_MISSING)               # the method's default wins over the variable's own
        if v is not _MISSING and isinstance(v, dict) and v:
            out[name] = encode(v)
    return out


def context_back(sent: dict, back: dict | None) -> None:
    """The service's values after the call → the caller's dicts, in place (what was not sent stays as it is)."""
    for name, value in (back or {}).items():
        if name not in sent or name not in CONTEXT:
            continue
        cur = _context_var(name).get()
        if isinstance(cur, dict):
            new = decode(value)
            cur.clear()
            cur.update(new)


# ---- values --------------------------------------------------------------------------------------------------------

def encode(v: Any) -> Any:
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, PurePath):
        return {"$path": str(v)}
    if isinstance(v, (bytes, bytearray)):
        return {"$bytes": base64.b64encode(bytes(v)).decode("ascii")}
    if isinstance(v, dt.datetime):                          # before date: a datetime is a date
        return {"$datetime": v.isoformat()}
    if isinstance(v, dt.date):
        return {"$date": v.isoformat()}
    if isinstance(v, dt.timedelta):
        return {"$timedelta": v.total_seconds()}
    if isinstance(v, (set, frozenset)):
        return {"$set": [encode(x) for x in sorted(v, key=repr)]}
    if isinstance(v, tuple):
        return {"$tuple": [encode(x) for x in v]}
    if isinstance(v, list):
        return [encode(x) for x in v]
    if isinstance(v, dict):
        if all(isinstance(k, str) and not k.startswith("$") for k in v):
            return {k: encode(x) for k, x in v.items()}
        return {"$dict": [[encode(k), encode(x)] for k, x in v.items()]}
    if dataclasses.is_dataclass(v) and not isinstance(v, type):
        cls = type(v)
        if not cls.__module__.startswith("libs."):
            raise TypeError(f"RPC: {cls.__module__}.{cls.__qualname__} is not a type of libs.* (move it to libs/contracts)")
        return {"$type": f"{cls.__module__}:{cls.__qualname__}",
                "fields": {f.name: encode(getattr(v, f.name)) for f in dataclasses.fields(v)}}
    raise TypeError(f"RPC cannot send {type(v).__name__}")


def decode(v: Any) -> Any:
    if isinstance(v, list):
        return [decode(x) for x in v]
    if not isinstance(v, dict):
        return v
    if len(v) == 1:
        (k, x), = v.items()
        if k == "$path":
            return Path(x)
        if k == "$bytes":
            return base64.b64decode(x)
        if k == "$datetime":
            return dt.datetime.fromisoformat(x)
        if k == "$date":
            return dt.date.fromisoformat(x)
        if k == "$timedelta":
            return dt.timedelta(seconds=x)
        if k == "$set":
            return {decode(i) for i in x}
        if k == "$tuple":
            return tuple(decode(i) for i in x)
        if k == "$dict":
            return {decode(a): decode(b) for a, b in x}
    if set(v) == {"$type", "fields"}:
        module, _, name = v["$type"].partition(":")
        if not module.startswith("libs."):
            raise TypeError(f"RPC: refusing type {v['$type']}")
        cls = getattr(importlib.import_module(module), name)
        if not dataclasses.is_dataclass(cls):
            raise TypeError(f"RPC: {v['$type']} is not a dataclass")
        return cls(**{k: decode(x) for k, x in v["fields"].items()})
    return {k: decode(x) for k, x in v.items()}


def _error(exc: BaseException) -> dict:
    raw = list(exc.args)
    if isinstance(exc, OSError) and exc.filename is not None and len(raw) == 2:   # the path is not in args
        raw = [exc.errno, exc.strerror, exc.filename, *([None, exc.filename2] if exc.filename2 is not None else [])]
    try:
        args = encode(raw)
    except TypeError:
        args = [str(exc)]
    attrs, lost = {}, []
    for k, v in vars(exc).items():                         # e.g. PublishHTTPError.status / .body (already redacted)
        try:
            attrs[k] = encode(v)
        except TypeError:
            lost.append(k)                                 # cannot cross: the caller must not rebuild without __init__
    mro = [f"{c.__module__}:{c.__qualname__}" for c in type(exc).__mro__ if issubclass(c, BaseException)]
    return {"type": type(exc).__qualname__, "module": type(exc).__module__, "message": str(exc), "args": args,
            "attrs": attrs, "mro": mro, **({"lost": lost} if lost else {})}


def _safe_class(module: str, name: str):
    if module not in SAFE_ERROR_MODULES and not module.startswith("libs."):
        return None
    try:
        cls = getattr(importlib.import_module(module), name)
    except (ImportError, AttributeError):
        return None
    if isinstance(cls, type) and issubclass(cls, BaseException) and cls not in (KeyboardInterrupt, GeneratorExit):
        return cls
    return None


def _restore_attrs(exc: BaseException, err: dict) -> None:
    """The attributes the service's exception had (e.g. CapabilityDisabled.capability / .code)."""
    for k, v in (err.get("attrs") or {}).items():
        try:
            setattr(exc, k, decode(v))
        except Exception:
            pass


def _rebuild(cls: type, args: list, complete: bool = True) -> BaseException | None:
    """cls(*args); a class whose constructor wants other arguments than its .args (CapabilityDisabled(capability,
    reason) keeps only (reason,)) is made without calling __init__, as pickle does — still the same class, but only
    when every attribute came back (`complete`): else None, and the caller falls back to the nearest base class."""
    try:
        return cls(*args)
    except Exception:
        pass
    if not complete:
        return None
    try:
        exc = cls.__new__(cls)
        exc.args = tuple(args)
        return exc
    except Exception:
        return None


def _raise(svc: str, err: dict) -> None:
    module, kind, message = err.get("module", ""), err.get("type", ""), err.get("message", "")
    cls = _safe_class(module, kind)
    if cls is not None:                                     # the class itself: same arguments, same attributes
        exc = _rebuild(cls, decode(err.get("args") or []), complete=not err.get("lost"))
        if exc is not None:
            _restore_attrs(exc, err)
            raise exc
    for ref in (err.get("mro") or [])[1:]:                  # a class of services.*: its nearest importable base
        base = _safe_class(*ref.split(":", 1))
        if base is None or base in (BaseException, Exception):
            continue
        try:
            exc = base(message)
        except Exception:
            continue
        _restore_attrs(exc, err)
        exc.remote_type = f"{module}.{kind}"
        raise exc
    raise RemoteError(svc, f"{module}.{kind}", message)


def public_methods(proto: type) -> dict[str, inspect.Signature]:
    return {n: inspect.signature(getattr(proto, n)) for n in dir(proto)
            if not n.startswith("_") and callable(getattr(proto, n))}


def _invoke(fn: Callable, sig: inspect.Signature, args: dict) -> Any:
    """Call `fn` (bound method) with the arguments the client bound by name against the same signature."""
    pos, kw = [], {}
    for name, p in sig.parameters.items():
        if name == "self" or name not in args:
            continue
        if p.kind is p.POSITIONAL_ONLY:
            pos.append(args[name])
        elif p.kind is p.VAR_POSITIONAL:
            pos.extend(args[name])
        elif p.kind is p.VAR_KEYWORD:
            kw.update(args[name])
        else:
            kw[name] = args[name]
    unknown = set(args) - set(sig.parameters)
    if unknown:
        raise TypeError(f"unexpected arguments {sorted(unknown)}")
    return fn(*pos, **kw)


class _ThreadStdout(io.TextIOBase):
    """sys.stdout of a service process: what a call's own thread prints goes to that call's buffer (sent back with its
    answer); everything else (uvicorn, other threads) to the real stdout, as before."""

    def __init__(self, real):
        self.real = real
        self.local = threading.local()

    def write(self, s: str) -> int:
        buf = getattr(self.local, "buf", None)
        return buf.write(s) if buf is not None else self.real.write(s)

    def flush(self) -> None:
        if getattr(self.local, "buf", None) is None:
            self.real.flush()

    def __getattr__(self, name):
        return getattr(self.real, name)


def _invoke_in_context(fn: Callable, sig: inspect.Signature, args: dict, ctx_in: dict, ctx_back: dict,
                       who: str | None = None, traceparent: str = "", name: str = "") -> Any:
    """_invoke with the caller's CONTEXT set for this call only (in the worker thread); ctx_back = their values after,
    ctx_back["$stdout"] = what the call printed (service processes: serve() installs _ThreadStdout)."""
    out = sys.stdout if isinstance(sys.stdout, _ThreadStdout) else None
    if out is not None:
        out.local.buf = io.StringIO()
    tokens = [(name, _context_var(name).set(dict(value))) for name, value in ctx_in.items()]
    who_token = _caller.set(who)
    from libs.platform import trace
    try:
        with trace.extracted({"traceparent": traceparent}), \
                trace.span(f"rpc {name}", kind="server", service=name.split(".")[0], method=name.split(".")[-1]):
            return _invoke(fn, sig, args)
    finally:
        _caller.reset(who_token)
        for name, tok in reversed(tokens):
            ctx_back[name] = encode(_context_var(name).get())
            _context_var(name).reset(tok)
        if out is not None:
            text = out.local.buf.getvalue()
            out.local.buf = None
            if text:
                ctx_back["$stdout"] = text


# ---- client --------------------------------------------------------------------------------------------------------

class RemoteAdapter:
    """Base of the classes remote_adapter() builds: one HTTP client, URL / token read at each call (the supervisor may
    restart the service on another port)."""

    def __init__(self, svc: str):
        import httpx
        self.svc = svc
        self._client = httpx.Client()

    def _call(self, method: str, args: dict) -> Any:
        import httpx
        url, token = address(self.svc), service_token()
        if not url:
            raise ServiceUnavailable(self.svc, f"chưa có {url_env(self.svc)} (gateway chưa bật service)")
        ctx = context_out()
        payload = {"args": encode(args), **({"ctx": ctx} if ctx else {})}
        from libs.platform import trace
        with trace.span(f"rpc {self.svc}.{method}", kind="client", service=self.svc, method=method):   # ADR-0031
            try:
                r = self._client.post(f"{url}/rpc/{method}", content=json.dumps(payload),
                                      headers={HEADER: token, "Content-Type": "application/json",
                                               CALLER_HEADER: os.environ.get(SELF_ENV, "") or "gateway-child",
                                               **trace.inject()},
                                      timeout=timeout_s(self.svc, method, args))
            except httpx.TransportError as exc:
                raise ServiceUnavailable(self.svc, f"{type(exc).__name__}: {exc}") from exc
        try:
            body = json.loads(r.content)
        except ValueError:
            body = {}
        if isinstance(body, dict):
            context_back(ctx, body.get("ctx"))
            if body.get("stdout"):                          # what the call printed over there: here, where it would be
                sys.stdout.write(body["stdout"])
                sys.stdout.flush()
        if r.status_code == 200 and "result" in body:
            return decode(body["result"])
        if r.status_code == 500 and isinstance(body.get("error"), dict):
            _raise(self.svc, body["error"])
        raise ServiceUnavailable(self.svc, f"HTTP {r.status_code} ở /rpc/{method}")


def remote_adapter(svc: str, proto: type) -> RemoteAdapter:
    """An object with every public method of `proto` (same signature), each one a POST /rpc/<method>."""
    ns: dict[str, Any] = {"__doc__": f"{proto.__name__} over RPC (ADR-0024)."}
    for name, sig in public_methods(proto).items():
        ns[name] = _remote_method(name, sig, getattr(proto, name).__doc__)
    return type(f"Remote{proto.__name__}", (RemoteAdapter,), ns)(svc)


def _remote_method(name: str, sig: inspect.Signature, doc: str | None):
    def call(self, *a, **kw):
        bound = sig.bind(self, *a, **kw)
        args = {k: v for k, v in bound.arguments.items() if k != "self"}
        return self._call(name, args)
    call.__name__ = call.__qualname__ = name
    call.__signature__ = sig
    call.__doc__ = doc
    return call


# ---- server --------------------------------------------------------------------------------------------------------

def _extras(ctx_back: dict) -> dict:
    out = {k: v for k, v in ctx_back.items() if k != "$stdout"}
    return {**({"ctx": out} if out else {}), **({"stdout": ctx_back["$stdout"]} if ctx_back.get("$stdout") else {})}


def make_app(svc: str, adapter: object, proto: type, store: Callable[[], dict] | None = None, token: str | None = None):
    """The FastAPI app of one service: /healthz + /rpc/<method> of `proto`, each calling `adapter` (the in-process one)."""
    from fastapi import FastAPI, Request, Response
    from starlette.concurrency import run_in_threadpool

    secret = token if token is not None else service_token()
    if not secret:
        raise SystemExit(f"{TOKEN_ENV} trống — service {svc} chỉ chạy dưới gateway (services/edge/supervisor.py)")
    methods = public_methods(proto)
    app = FastAPI(title=f"duti {svc}", docs_url=None, redoc_url=None, openapi_url=None)

    def _ok(req: Request) -> bool:
        return hmac.compare_digest(req.headers.get(HEADER, "").encode(), secret.encode())

    def _json(status: int, body: dict) -> Response:
        return Response(json.dumps(body, ensure_ascii=False), status_code=status, media_type="application/json")

    @app.get("/healthz")
    def healthz(request: Request):
        if not _ok(request):
            return _json(401, {"error": "token"})
        return _json(200, {"ok": True, "service": svc, "pid": os.getpid(), "store": encode(store() if store else {})})

    @app.post("/rpc/{method}")
    async def rpc(method: str, request: Request):
        if not _ok(request):
            return _json(401, {"error": "token"})
        if method not in methods:
            return _json(404, {"error": f"{svc} has no method {method}"})
        ctx_back: dict = {}
        try:
            body = json.loads(await request.body()) or {}
            args = decode(body.get("args") or {})
            ctx_in = {k: decode(v) for k, v in (body.get("ctx") or {}).items() if k in CONTEXT}
            result = await run_in_threadpool(_invoke_in_context, getattr(adapter, method), methods[method], args,
                                             ctx_in, ctx_back, (request.headers.get(CALLER_HEADER) or None),
                                             request.headers.get("traceparent") or "", f"{svc}.{method}")
            return _json(200, {"result": encode(result), **_extras(ctx_back)})
        except (Exception, SystemExit) as exc:                  # the caller gets it back (SystemExit: "ffmpeg not found")
            return _json(500, {"error": _error(exc), **_extras(ctx_back)})

    return app


def _exit_with_parent(parent: int) -> None:
    """The supervisor is gone (gateway killed with -9): a service never outlives it."""
    while True:
        time.sleep(1.0)
        if os.getppid() != parent:
            os._exit(0)


def serve(svc: str, adapter_factory: Callable[[], object], proto: type, argv: list[str] | None = None,
          store: Callable[[], dict] | None = None) -> None:
    """`python -m services.<svc>.serve --port <p>`: the service's own process, on 127.0.0.1 only."""
    import argparse

    import uvicorn

    ap = argparse.ArgumentParser(description=f"duti service {svc} (ADR-0024)")
    ap.add_argument("--port", type=int, required=True)
    a = ap.parse_args(argv)
    os.environ[SELF_ENV] = svc
    sys.stdout = _ThreadStdout(sys.stdout)                  # a call's prints go back to its caller
    from libs.platform import trace
    trace.setup(svc)                                        # ADR-0031: this service's spans
    app = make_app(svc, adapter_factory(), proto, store)
    threading.Thread(target=_exit_with_parent, args=(os.getppid(),), daemon=True, name=f"{svc}-parent").start()
    uvicorn.run(app, host=bind_host(), port=a.port, log_level="warning", access_log=False)
