"""Creative stages through local-ai-agent's `chat.sh` (Ollama) when Claude Code CLI is not logged in.

`chat.sh` is Q&A only: the model cannot read or write files, run commands or browse. So this module

  1. builds ONE self-contained prompt (director skill + rules + input artifacts + JSON schema + feedback/QA issues),
  2. calls `bash <local-ai-agent>/chat.sh -- "<prompt>"` (single shot, no session),
  3. parses `<<<FILE name>>> … <<<END>>>` blocks from the answer and writes them into projects/<job>/ itself.

The runner then validates the artifacts exactly as it does for `claude -p` (schema, QA script, retries).
Limits to expect from a small local model: weaker Vietnamese copy, and no web access → research facts are
written from model knowledge only (the prompt tells it to say so in `caveats`).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Callable

import yaml

from libs.platform import PROJECT_ROOT, artifacts, capabilities
from libs.common import ports                      # media: the job's character (ADR-0018)
from libs.platform.env import get_secret, http_url, save_json
from libs.platform.platform import data_dir
from libs.contracts.schemas import SCHEMA_DIR, has_schema
from libs.common.script_timing import (assign_timings, count_syllables, curiosity_gaps, is_dialogue,  # noqa: F401
                                       scene_overhead)
from libs.common.script_timing import brief_language, count_units   # English video (ADR-0049)
from libs.contracts.studio_config import speaking_rate

FILE_RE = re.compile(r"<<<FILE\s+([^\s>]+)\s*>>>[ \t]*\n(.*?)\n?[ \t]*<<<END>>>", re.S)
THINK_RE = re.compile(r"<think>.*?</think>", re.S | re.I)
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|[⠀-⣿]")
FENCE_RE = re.compile(r"^\s*```[A-Za-z0-9_-]*[ \t]*\n(.*?)\n?\s*```\s*$", re.S)

STAGE_NOTES = {
    "intake": "brief.json hiện có ở trên: trả lại bản hoàn thiện theo skill và schema (giữ nguyên topic, audience, duration).",
    "research": "Bạn KHÔNG có internet. Chỉ ghi fact bạn chắc chắn đúng, kèm URL gốc bạn biết chắc là có thật "
                "(Wikipedia, WHO, NIH, Nature…). Tuyệt đối không bịa số liệu hay URL; ghi rõ trong `caveats` "
                "rằng nguồn chưa được mở lại để kiểm chứng.",
    "proposal": "Ghi đúng 3 concept_options khác nhau thật, selected_concept = góc bạn đề xuất, "
                "approval.status = \"pending\". Người dùng sẽ chọn góc qua nút LINE.",
    "script": "Để start_s và end_s của mọi section = 0 (runner tự tính thời gian rồi chấm QA). duration_s ghi đúng thời lượng brief.",
    "scene_plan": "Chỉ dùng ai_image và text_card (không có key stock). ai_image là MẶC ĐỊNH: ít nhất {ai_pct}% số cảnh là ai_image, "
                  "mỗi cảnh ai_image có `prompt` tiếng Anh ≥ 15 từ (chủ thể + hành động → bối cảnh → góc máy → ánh sáng), "
                  "cảnh có nhân vật chép nguyên văn mô tả trong style_bible.characters. text_card chỉ cho cảnh có con số lớn (tối đa {card_pct}%). "
                  "Để start_s và end_s của mọi cảnh = 0.",
    "package": "captions.md là Markdown thường (không phải JSON): CHỈ 6 mục sáng tạo ở khối “CAPTION — VIẾT GÌ” bên dưới; "
               "Thông số / Checklist / Nguồn nghiên cứu do studio tự điền.",
}


def _line_cfg() -> dict:
    cfg = yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")) or {}
    return cfg.get("line") or {}


def agent_dir() -> Path:
    """local-ai-agent checkout (repo root): $STUDIO_LOCAL_AGENT_DIR > .env > line.local_agent_dir > ~/local-ai-agent.
    A path ending in /scripts (old setting) means its parent."""
    raw = (os.environ.get("STUDIO_LOCAL_AGENT_DIR") or get_secret("STUDIO_LOCAL_AGENT_DIR")
           or _line_cfg().get("local_agent_dir") or "~/local-ai-agent")
    d = Path(raw).expanduser()
    return d.parent if d.name == "scripts" and not (d / "scripts").is_dir() else d


def chat_script() -> Path:
    """chat.sh: scripts/chat.sh since local-ai-agent 0.1.1 (repo root before)."""
    d = agent_dir()
    return next((p for p in (d / "scripts" / "chat.sh", d / "chat.sh") if p.is_file()), d / "scripts" / "chat.sh")


def available() -> bool:
    return chat_script().is_file()


# ---- local-ai-agent gateway (POST /api/complete): Ollama + API providers, 429 waits, quota guard — docs/ENGINE-PLAN.md
def agent_url() -> str:
    return http_url(os.environ.get("STUDIO_LOCAL_AGENT_URL") or _line_cfg().get("local_agent_url") or "http://127.0.0.1:8888", 8888)


def agent_token() -> str:
    """X-Agent-Token: $STUDIO_LOCAL_AGENT_TOKEN (.env) or the file the gateway writes (<agent>/.logs/complete-token)."""
    tok = os.environ.get("STUDIO_LOCAL_AGENT_TOKEN") or get_secret("STUDIO_LOCAL_AGENT_TOKEN")
    if tok:
        return tok.strip()
    f = agent_dir() / ".logs" / "complete-token"
    try:
        return f.read_text(encoding="utf-8").strip() if f.is_file() else ""
    except OSError:
        return ""


def agent_get(path: str, timeout: float = 5.0):
    """GET a JSON endpoint of the local-ai-agent gateway (model lists). None when disabled or not running."""
    if not capabilities.enabled("ai.local"):
        return None
    import urllib.request
    try:
        with urllib.request.urlopen(f"{agent_url()}{path}", timeout=timeout) as r:
            return json.loads(r.read())
    except (OSError, ValueError):
        return None


class GatewayDown(Exception):
    """local-ai-agent gateway not reachable (not started) — Ollama models can fall back to chat.sh."""


def _complete_http(prompt: str, timeout_s: int, model: str, job: str | None, stage: str | None) -> dict:
    capabilities.require("ai.local")
    import urllib.error
    import urllib.request
    token = agent_token()
    if not token:
        raise GatewayDown("chưa có token (.logs/complete-token) — gateway local-ai-agent chưa từng chạy bản có /api/complete")
    # stream (owner 2026-12-07, series S11): timeout_s = how long the model may stay SILENT, total_s = the cap while it is
    # still writing. An older gateway ignores both and keeps timeout_s as its total limit (the old behaviour).
    total = max(int(timeout_s), model_total_timeout_s())
    body = {"prompt": prompt, "model": model or None, "timeout_s": max(5, min(int(timeout_s), 7200)), "client": "ai-film",
            "job": job, "stage": stage, "think": False, "stream": True, "total_s": max(5, min(total, 7200))}
    req = urllib.request.Request(f"{agent_url()}/api/complete", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-Agent-Token": token})
    try:
        with urllib.request.urlopen(req, timeout=timeout_s + 30) as r:      # stream: a progress line every ~10 s
            if ((getattr(r, "headers", None) or {}).get("Content-Type") or "").startswith("application/x-ndjson"):
                return _read_stream(r, model)
            return json.loads(r.read())
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise GatewayDown("gateway local-ai-agent chưa có /api/complete (bản cũ)") from exc
        detail = exc.read().decode("utf-8", "replace")[:300]
        kind = "auth" if exc.code == 401 else "error"
        return {"ok": False, "text": "", "model": model, "error_kind": kind,
                "error": f"local-ai-agent trả HTTP {exc.code}: {detail}" + (" — token sai: xoá STUDIO_LOCAL_AGENT_TOKEN hoặc khởi động lại dev_ui.sh" if exc.code == 401 else "")}
    except (urllib.error.URLError, ConnectionError) as exc:
        raise GatewayDown(str(exc)) from exc
    except TimeoutError:
        return {"ok": False, "text": "", "model": model, "error_kind": "timeout", "error": f"local-ai-agent không trả lời sau {timeout_s}s"}


def _read_stream(r, model: str) -> dict:
    """NDJSON of a gateway with stream: progress lines while the model writes, then one "done" line = the result."""
    for raw in r:
        try:
            row = json.loads(raw)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("type") == "done":
            row.pop("type", None)
            return row
    return {"ok": False, "text": "", "model": model, "error_kind": "network",
            "error": "local-ai-agent đóng kết nối trước khi model trả lời xong (gateway vừa khởi động lại?)"}


API_TIMEOUT_S = 300   # line.api_timeout_s: an API model SILENT for 5 min (no new text) is stuck (429 / 503 waits) → next model;
                      # on an old gateway without stream it is the total limit
MODEL_TOTAL_TIMEOUT_S = 1800   # line.model_total_timeout_s: a model still writing (stream) is cut only at this cap


def model_total_timeout_s() -> int:
    return int(_line_cfg().get("model_total_timeout_s", MODEL_TOTAL_TIMEOUT_S))


def api_timeout_s() -> int:
    return int(_line_cfg().get("api_timeout_s", API_TIMEOUT_S))


def _complete_one(prompt: str, timeout_s: int, model: str, ctx: dict) -> dict:
    """One call to one model. Gateway first (any model); gateway down + Ollama model → chat.sh (as before P2); API model →
    error with how to start it. Every call is counted (services/creative/usage.py), also the failed ones."""
    if model.startswith("api:"):                                   # /no_think is a Qwen switch: noise for API models
        # local_timeout_s (30 min) is for a slow Ollama model on this machine; a provider that keeps an API call waiting
        # that long is out of quota / overloaded (job 0032: 976 s then 429) — give the next model its turn sooner
        timeout_s = min(int(timeout_s), api_timeout_s())
        prefix = _line_cfg().get("local_prompt_prefix", "/no_think")
        if prefix and prompt.startswith(prefix):
            prompt = prompt[len(prefix):].lstrip()
    try:
        r = _complete_http(prompt, timeout_s, model, ctx.get("job"), ctx.get("stage"))
    except GatewayDown as exc:
        if model.startswith("api:"):
            return {"ok": False, "text": "", "model": model, "error_kind": "network",
                    "error": f"Model API cần gateway local-ai-agent ({exc}). Bật: cd {agent_dir()} && bash scripts/dev_ui.sh"}
        ok, text = _run_chat_sh(prompt, timeout_s, model)
        r = {"ok": ok, "text": text if ok else "", "model": model or "auto", "error_kind": None if ok else "error",
             "error": None if ok else text, "via": "chat.sh"}
    if r.get("ok"):
        r["text"] = clean_output(r.get("text") or "")
    from services.creative import usage                                       # tokens / seconds per job (danh sách video)
    usage.record(ctx.get("job"), ctx.get("stage"), "local", r.get("model") or model or None, r.get("usage"),
                 r.get("elapsed_s"), bool(r.get("ok")))
    return r


def _short(model: str) -> str:
    return (model or "auto").split(":")[-1]


def _label(model: str) -> str:
    """Model name for an error line: `gemini-2.5-pro (tài khoản 3e36b943)` — the same model id can live on several accounts."""
    parts = (model or "").split(":")
    if len(parts) >= 3 and parts[0] == "api":
        return f"{':'.join(parts[2:])} (tài khoản {parts[1][:8]})"
    return model or "auto"


def complete(prompt: str, timeout_s: int) -> dict:
    """One creative call with the model chosen for this stage (services.creative.engine.using). → {ok, text, model, error_kind, error}.

    Model dự phòng (engine.using(fallbacks=…)): when the model fails in a way another model may not (503 / overloaded,
    5xx, rate limit, timeout, day quota / credit — engine.should_switch), the next one is tried at once, in order. Then
    r["fallback_from"] / ctx["fallback_from"] = the model that failed; ctx["fallback_note"] = one line for logs / UI."""
    from services.creative import engine
    ctx = engine.current()
    model = ctx.get("model") or _line_cfg().get("local_model") or ""
    chain = [model, *[m for m in (ctx.get("fallbacks") or []) if m and m != model]]
    failed: list[str] = []
    for i, m in enumerate(chain):
        r = _complete_one(prompt, timeout_s, m, ctx)
        if r.get("ok") or i == len(chain) - 1 or not engine.should_switch(f"{r.get('error_kind') or ''} {r.get('error') or ''}"):
            break
        failed.append(f"{_label(m)}: {(r.get('error') or r.get('error_kind') or 'lỗi')[:120]}")
        print(f"  ⚠ model {_label(m)} lỗi ({(r.get('error') or '')[:120]}) → chuyển sang model dự phòng {_label(chain[i + 1])}", flush=True)
    if failed and r.get("ok"):
        r["fallback_from"] = model
    if not r.get("ok"):                                            # say WHICH model failed (a 404 → don't pick it again)
        r = {**r, "error": f"{_label(m)} — {r.get('error') or 'lỗi'}" + (f" · trước đó: {'; '.join(failed)}" if failed else "")}
    if ctx:                                                        # (never write into the ContextVar's shared default)
        ctx["used_model"] = r.get("model") or m                    # engines.json records what really ran
        if failed and r.get("ok"):
            ctx["fallback_from"] = model
            ctx["fallback_note"] = f"model chính {_short(model)} lỗi → đã dùng model dự phòng {_short(r.get('model') or m)} ({failed[0]})"
    return r


def run_local_agent(prompt: str, timeout_s: int) -> tuple[bool, str]:
    """(ok, answer-or-error-text) — stage.sh / tests use this shape."""
    r = complete(prompt, timeout_s)
    return (True, r["text"]) if r.get("ok") else (False, f"[{r.get('error_kind') or 'error'}] {r.get('error') or 'lỗi'}")


WRAP_MIN = 60   # `ollama run` breaks lines at ~75 columns even when piped; shorter lines are real newlines


def unwrap_ollama(text: str) -> str:
    """Undo `ollama run`'s word wrap (chat.sh has no --nowordwrap): it breaks long lines and re-prints the cut word
    ("…in the task is⏎is to create", "18–2⏎18–25"), which puts newlines and duplicates inside JSON strings.
    A line of ≥ WRAP_MIN chars is treated as wrapped when it ends with a space or when the next line starts with its last word."""
    out: list[str] = []
    for line in text.split("\n"):
        if out and len(out[-1]) >= WRAP_MIN:
            prev = out[-1]
            last = prev.rsplit(" ", 1)[-1]
            if last and line.startswith(last):                  # cut word printed again on the next line
                out[-1] = prev[: len(prev) - len(last)] + line
                continue
            if prev.endswith(" ") and line:                      # broke at a space
                out[-1] = prev + line
                continue
        out.append(line)
    return "\n".join(out)


def clean_output(text: str) -> str:
    """Strip ANSI/spinner, \r and reasoning. Qwen3 on `ollama run` often prints reasoning WITHOUT an opening <think>,
    so everything up to the last </think> is dropped too (it also contains drafts of the <<<FILE>>> blocks)."""
    text = ANSI_RE.sub("", text or "").replace("\r", "")
    if "</think>" in text:
        text = text.rsplit("</think>", 1)[1]
    return THINK_RE.sub("", text).strip()


def _run_chat_sh(prompt: str, timeout_s: int, model: str = "") -> tuple[bool, str]:
    """One single-shot `chat.sh` call (Ollama only). Returns (ok, answer-or-error-text)."""
    capabilities.require("ai.local")
    d = agent_dir()
    chat = chat_script()
    if not chat.is_file():
        return False, f"Không thấy {chat} — đặt STUDIO_LOCAL_AGENT_DIR hoặc line.local_agent_dir trong config/studio.yaml"
    bash = shutil.which("bash")
    if not bash:
        return False, "Không tìm thấy bash"
    cmd = [bash, str(chat)]
    if model:
        cmd += ["-m", str(model)]
    cmd += ["--", prompt]
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    try:
        p = subprocess.run(cmd, cwd=d, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout_s, env=env)
    except subprocess.TimeoutExpired:
        return False, f"local-ai-agent chạy quá {timeout_s}s — đã dừng"
    out, err = clean_output(unwrap_ollama(clean_output(p.stdout))), clean_output(p.stderr)   # clean first: ANSI/\\r at line ends hide the wrap
    if p.returncode != 0:
        return False, (err or out or f"chat.sh thoát với mã {p.returncode}")[-600:]
    if not out:
        return False, "chat.sh không trả lời gì (model chưa nạp xong?). " + err[-300:]
    return True, out


def _sample_pattern(pattern: str) -> str:
    """A string that matches the simple regexes used in schemas/ (^f[0-9]{2}$, ^a[0-9]$, ^[a-z0-9_-]+$)."""
    out = ""
    for cls, _q, n, lit in re.findall(r"(\[[^\]]+\])(\{(\d+)\}|\+|\*)?|([^\^\$])", pattern):
        if lit:
            out += lit
        else:
            ch = "1" if "0-9" in cls and "a-z" not in cls else "a"
            out += (("0" * (int(n) - 1) if cls.startswith("[0-9") else ch * (int(n) - 1)) + ch) if n else ch
    return out if re.fullmatch(pattern, out) else "x1"


def schema_guide(schema: dict) -> tuple[object, list[str]]:
    """Minimal valid instance of a JSON Schema + notes on constraints small models get wrong (patterns, min items).

    Required properties only, one item per array — a concrete example teaches a 4B model far better than the schema.
    An if/else schema (research_brief: ≥ 3 facts unless it is a story episode) is shown as its default (`else`) branch."""
    notes: list[str] = []

    def merge(a: dict, b: dict) -> dict:
        out = dict(a)
        for k, v in b.items():
            out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
        return out

    if isinstance(schema.get("else"), dict):
        schema = merge({k: v for k, v in schema.items() if k not in ("if", "then", "else")}, schema["else"])

    def walk(node: dict, path: str):
        t = node.get("type")
        if isinstance(t, list):
            t = next((x for x in t if x != "null"), None)
        if "enum" in node:
            return node["enum"][0]
        if t == "object":
            props = node.get("properties", {})
            return {k: walk(props.get(k, {}), f"{path}.{k}" if path else k) for k in node.get("required", [])}
        if t == "array":
            n = int(node.get("minItems", 0))
            if n > 1:
                notes.append(f"{path or 'root'}: cần ít nhất {n} phần tử (ví dụ chỉ cho 1 phần tử)")
            return [walk(node.get("items", {}), path + "[]")] if n >= 1 or node.get("items", {}).get("type") == "object" else []
        if t == "string":
            if "pattern" in node:
                sample = _sample_pattern(node["pattern"])
                notes.append(f"{path}: phải khớp {node['pattern']} (ví dụ \"{sample}\")")
                return sample
            if node.get("format") == "date":
                return "2026-01-31"
            if node.get("format") == "uri":
                return "https://example.org/bai-viet"
            n = int(node.get("minLength", 0))
            return "…" if n <= 1 else ("nội dung " * n)[:n].strip()
        if t in ("integer", "number"):
            return node.get("minimum", node.get("exclusiveMinimum", 0) + 1 if "exclusiveMinimum" in node else 1)
        if t == "boolean":
            return True
        return "…"

    return walk(schema, ""), notes


HOOK_MAX_S, BEAT_MAX_S, TOL = 5.0, 8.0, 0.10      # same limits as services/qa/qa_script.py
GAP_S = 0.25                                       # pause between sections (services/qa/script_timing.py)


STORY_QUESTIONS_MAX = 1     # questions allowed in the story scenes (curiosity + value) — same limit as qa_script


def script_budget(brief: dict, story: bool = False) -> str:
    """Concrete syllable budget for the script prompt: small models can't convert seconds into word counts.
    story = an episode of a story series: a beat is something that HAPPENS — a small model told to "make every section
    curious" and "write exactly 3 sentences" pads each scene with "Liệu … không?" instead of telling the story (S06)."""
    if is_dialogue(brief=brief):
        return dialogue_budget(brief)
    en = brief_language(brief) == "en"                        # English video (ADR-0049): WORDS at tts.en.words_per_s
    rate, dur = speaking_rate(language="en" if en else "vi"), float(brief.get("duration_s", 60))
    n = max(8, round(dur / 6.5))                              # sections of ~6 s each
    target = round((dur - GAP_S * (n - 1)) * rate)
    lo, hi = round((dur * (1 - TOL) - GAP_S * (n - 1)) * rate), round((dur * (1 + TOL) - GAP_S * (n - 1)) * rate)
    hook = int(HOOK_MAX_S * rate) - 1
    each = int((BEAT_MAX_S - 1) * rate)
    u = "từ" if en else "âm tiết"
    head = (f"NGÂN SÁCH TỪ (video tiếng Anh: đếm từng từ tiếng Anh cách nhau bởi dấu cách, \"don't\" = 1 từ; tốc độ đọc "
            f"{rate:g} từ/giây, video {dur:g}s):\n" if en else
            f"NGÂN SÁCH ÂM TIẾT (1 âm tiết = 1 từ cách nhau bởi dấu cách; tốc độ đọc {rate:g} âm tiết/giây, video {dur:g}s):\n")
    easy = ((f"- DỄ ĐẾM: mỗi section (trừ hook) 2–3 câu kể CHUYỆN, mỗi câu 5–9 từ tiếng Anh. Thiếu chữ thì thêm hành động, "
             f"cảm xúc, câu thoại của nhân vật — KHÔNG thêm câu hỏi.\n" if story else
             f"- DỄ ĐẾM: mỗi section (trừ hook) viết ĐÚNG 2 câu, mỗi câu 7–10 từ tiếng Anh. hook 1–2 câu ngắn.\n") if en else
            (f"- DỄ ĐẾM: mỗi section (trừ hook) 2–3 câu kể CHUYỆN, mỗi câu 9–14 từ. Thiếu chữ thì thêm hành động, cảm xúc, "
             f"câu thoại của nhân vật — KHÔNG thêm câu hỏi.\n" if story else
             f"- DỄ ĐẾM: mỗi section (trừ hook) viết ĐÚNG 3 câu, mỗi câu 9–12 từ. hook 2 câu ngắn. Đừng viết 1 câu cho mỗi section — quá ngắn.\n"))
    return (head
            + f"- TỔNG narration phải {lo}–{hi} {u} (mục tiêu {target}). Ít hơn là video quá ngắn → bị loại.\n"
            f"- Khoảng {n} section: 1 hook, 1 curiosity, {n - 4} value, 1 open_loop, 1 cta. Mỗi section {int(target / n) - (3 if en else 5)}–{each} {u}.\n"
            + easy
            + f"- hook tối đa {hook} {u} (đọc ≤ {HOOK_MAX_S:g}s). Section nào cũng ≤ {each} {u}.\n"
            f"- Đặt curiosity_beat=true cho MỌI section trừ cta: mỗi section dài ~{round(target / n / rate)}s nên khoảng cách giữa 2 beat mới ≤ {BEAT_MAX_S:g}s (QA đo từ đầu section này tới đầu section beat kế tiếp).\n"
            + (f"- TRUYỆN: curiosity beat là một điều MỚI XẢY RA trong section đó — twist, câu thoại bất ngờ, bí mật hé lộ, nhân vật "
               f"suýt bị phát hiện. KHÔNG phải câu hỏi tu từ (“Liệu … không?”, “… không đây?”). Cả các section curiosity + value "
               f"chỉ được tối đa {STORY_QUESTIONS_MAX} câu hỏi; câu hỏi để dành cho hook / open_loop.\n" if story else "")
            + NO_REPEAT_LINE
            + "- Mọi section đều ghi subtitle_text (= narration nhưng số viết bằng chữ số, vd \"40%\").")


# owner 2026-12-06 (job 0007: the topic said again in most sections, "…khiến bạn bất ngờ" at the end of 4)
NO_REPEAT_LINE = ("- MỖI section nói một ý MỚI, nối tiếp section trước: không nhắc lại chủ đề / câu hook ở các section sau, "
                  "một cụm 3 từ không dùng ở quá 2 section. Curiosity beat = chi tiết mới, đảo chiều hoặc câu hỏi cụ thể — "
                  "KHÔNG phải câu dẫn sáo “bất ngờ”, “không ngờ”, “khiến bạn…”.\n")


def dialogue_budget(brief: dict) -> str:
    """A cartoon (pipelines/animation.yaml): lines going back and forth between the characters — no curiosity beats,
    no 5 hooks (qa_script leaves them out for a cartoon); the scenes' lead-in / tail come off the syllable budget."""
    rate, dur = speaking_rate(), float(brief.get("duration_s", 60))
    n = max(10, round(dur / 3.2))                             # 60 s → ~19 lines
    over = scene_overhead(n)
    lo = round((dur * (1 - TOL) - over - GAP_S * (n - 1)) * rate)
    hi = round((dur * (1 + TOL) - over - GAP_S * (n - 1)) * rate)
    return (f"NGÂN SÁCH ÂM TIẾT (hoạt hình hội thoại; 1 âm tiết = 1 từ cách nhau bởi dấu cách; tốc độ đọc {rate:g} âm tiết/giây, "
            f"video {dur:g}s gồm cả lúc vào / ra cảnh):\n"
            f"- TỔNG narration của mọi câu {lo}–{hi} âm tiết (mục tiêu {round((lo + hi) / 2)}). Ít hơn là video quá ngắn → bị loại.\n"
            f"- Khoảng {n - 3}–{n + 3} câu thoại qua lại, mỗi câu 5–15 âm tiết (câu kể fact tới 20); xen câu phản ứng ngắn (\"Thật hả?!\").\n"
            "- Câu đầu (kind hook): một nhân vật nói với bạn mình về điều lạ ngay trước mắt. Câu cuối (kind cta): câu kết của cảnh giữa "
            "các nhân vật. Các câu giữa: kind value (curiosity khi là câu hỏi / bất ngờ giữa hai nhân vật).\n"
            "- KHÔNG cần curiosity_beat, KHÔNG cần hook_options (hoạt hình không chấm hook).\n"
            "- Mọi câu đều ghi who và subtitle_text (= narration nhưng số viết bằng chữ số, vd \"40%\").")


def script_hints(script: dict, brief: dict, story: bool = False) -> list[str]:
    """Actionable syllable-level fixes for a script that failed QA (the QA messages are in seconds)."""
    lang = brief_language(brief)                              # "en" (ADR-0049): English words at tts.en.words_per_s
    rate, dur = speaking_rate(language=lang), float(brief.get("duration_s", 60))
    u = "từ" if lang == "en" else "âm tiết"
    secs = script["sections"]
    syl = [count_units(x["narration"], lang) for x in secs]
    total, n = sum(syl), len(secs)
    cartoon = is_dialogue(script, brief)                     # a cartoon: + scene lead-in / tail; no hook / beat hints
    over = scene_overhead(n) if cartoon else 0.0
    lo, hi = round((dur * (1 - TOL) - over - GAP_S * (n - 1)) * rate), round((dur * (1 + TOL) - over - GAP_S * (n - 1)) * rate)
    out = [f"Đếm {u}: " + ", ".join(f"{x['id']}={c}" for x, c in zip(secs, syl)) + f" → TỔNG {total} (cần {lo}–{hi})"]
    if total < lo:
        out.append(f"THIẾU ~{round((lo + hi) / 2 - total)} {u}: " + (
            "thêm vài lượt thoại qua lại (phản ứng, câu đùa, hành động, hiểu lầm) hoặc đưa fact chưa dùng vào tình huống — "
            "mỗi câu vẫn 5–15 âm tiết, KHÔNG nói với người xem." if cartoon else
            "kể kỹ hơn từng cảnh (hành động, cảm xúc, câu thoại trong ngoặc kép) hoặc tách 1 beat thành 2 section — KHÔNG thêm câu hỏi."
            if story else f"viết dài hơn mỗi section value ({'15–18 từ' if lang == 'en' else '30–35 âm tiết'}) "
                          "hoặc thêm section value mới từ fact còn chưa dùng."))
    elif total > hi:
        out.append(f"THỪA ~{total - round((lo + hi) / 2)} {u}: cắt bớt câu thừa.")
    if cartoon:
        return out
    hook = next((c for x, c in zip(secs, syl) if x["kind"] == "hook"), None)
    if hook is not None and hook / rate > HOOK_MAX_S:
        out.append(f"hook {hook} {u} = {hook / rate:.1f}s: rút còn ≤ {int(HOOK_MAX_S * rate) - 1} {u}.")
    for x, c in zip(secs, syl):
        if c / rate > BEAT_MAX_S:
            out.append(f"{x['id']} {c} {u} = {c / rate:.1f}s: tách đôi hoặc rút còn ≤ {int((BEAT_MAX_S - 1) * rate)} {u}.")
    timed = json.loads(json.dumps(secs))
    assign_timings(timed, rate, language=lang)
    beats = [x for x in timed if x.get("curiosity_beat") or x["kind"] == "hook"]
    for a, b in zip(beats, beats[1:]):
        if b["start_s"] - a["start_s"] > BEAT_MAX_S:
            out.append(f"Từ {a['id']} tới {b['id']} cách nhau {b['start_s'] - a['start_s']:.1f}s không có beat: đặt curiosity_beat=true cho section ở giữa.")
    return out


def qa_hints(job: str) -> list[str]:
    """Hints for the job's current script.json; [] if it can't be read."""
    try:
        from services.creative import story
        return script_hints(json.loads((data_dir() / job / "script.json").read_text(encoding="utf-8")),
                            json.loads((data_dir() / job / "brief.json").read_text(encoding="utf-8")), story=story.is_story_job(job))
    except (OSError, KeyError, TypeError, ValueError):
        return []


def fill_subtitles(job: str) -> None:
    """script.schema: subtitle_text 'defaults to narration' — fill the ones the model left out (QA warns on each)."""
    f = data_dir() / job / "script.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    for sec in d.get("sections", []):
        if isinstance(sec, dict) and not sec.get("subtitle_text") and sec.get("narration"):
            sec["subtitle_text"] = sec["narration"]
    save_json(f, d)


REWRITE_RE = re.compile(r"^\s*(NARRATION|SUBTITLE)\s*[:：]\s*(.+?)\s*$", re.M | re.I)


def _rewrite_context(doc: dict, i: int) -> dict:
    """Where section i sits in the video (owner 2026-12-06, job 0007): one rewrite per section saw nothing else, so
    every section said the topic again and ended on "…khiến bạn bất ngờ". The neighbours + the phrases said too often."""
    from libs.common import repetition as rep
    secs = [x for x in doc.get("sections", []) if isinstance(x, dict) and x.get("narration")]
    me = doc["sections"][i]
    k = next((n for n, x in enumerate(secs) if x is me), 0)
    return {"k": k + 1, "n": len(secs),
            "prev": secs[k - 1]["narration"] if k > 0 else "",
            "next": secs[k + 1]["narration"] if k + 1 < len(secs) else "",
            "said": [p for p, _ in rep.repeated_phrases([x["narration"] for x in secs], most=1)]}


def _rewrite_prompt(brief: dict, research: dict, sec: dict, lo: int, hi: int, beat: bool, note: str = "", speaker: str = "",
                    context: dict | None = None) -> str:
    facts = {f["id"]: f for f in research.get("facts", [])}
    used = [facts[x] for x in sec.get("sources", []) if x in facts] or list(facts.values())[:3]
    en = brief_language(brief) == "en"                            # English video (ADR-0049): English words
    shrink = count_units(sec["narration"], "en" if en else "vi") > hi
    k = max(1, round(hi / 11))
    prefix = _line_cfg().get("local_prompt_prefix", "/no_think")
    hook = sec.get("kind") == "hook"
    lines = [
        *([prefix] if prefix else []),
        (f"Bạn sửa 1 câu thoại của nhân vật {speaker} trong phim hoạt hình tiếng Việt về \"{brief.get('topic', '')}\": vẫn là lời "
         f"{speaker} nói với bạn mình, đúng giọng và tính cách, KHÔNG thành lời dẫn chuyện." if speaker else
         f"Bạn viết lời đọc TIẾNG ANH (English tự nhiên như người bản xứ kể chuyện, KHÔNG một chữ tiếng Việt) cho video truyện "
         f"về \"{brief.get('topic', '')}\"; đếm độ dài bằng TỪ tiếng Anh." if en else
         f"Bạn viết lời thoại video TikTok tiếng Việt về \"{brief.get('topic', '')}\" cho {brief.get('audience', 'người xem trẻ')}."),
        (f"RÚT GỌN đoạn dưới đây còn 1–2 câu, TỔNG {lo}–{hi} từ, giữ ý "
         + ("gây sốc/tò mò." if hook or context is None else "chính của đoạn.") if shrink else
         f"Viết lại đoạn dưới đây thành {k} câu, TỔNG {lo}–{hi} từ (đếm từng từ cách nhau bởi dấu cách)."),
        "Giữ đúng ý và số liệu đang có. Được thêm giải thích, ví dụ đời thường hoặc cảm giác của người xem; KHÔNG thêm số liệu mới.",
        "Câu ngắn (mỗi câu ≤ 20 từ), giọng nói chuyện với bạn thân, không thuật ngữ.",
    ]
    if context:
        from libs.common.repetition import TEASER_CLICHES
        lines.append(f"Đây là đoạn {context['k']}/{context['n']} của MỘT video liền mạch, người xem vừa nghe đoạn trước.")
        if context.get("prev"):
            lines.append(f"Đoạn trước: {context['prev']}")
        if context.get("next"):
            lines.append(f"Đoạn sau: {context['next']}")
        if not hook:
            lines.append("Nối tiếp đoạn trước: KHÔNG nhắc lại chủ đề, KHÔNG mở bằng tên vấn đề, KHÔNG lặp ý / câu của đoạn trước — "
                         "đi thẳng vào ý riêng của đoạn này.")
        if context.get("said"):
            lines.append("Các cụm đã lặp ở nhiều đoạn, KHÔNG dùng lại (đổi cách nói): " + " | ".join(context["said"][:6]))
        if beat:
            lines.append("Câu cuối mở sang ý của đoạn sau bằng một chi tiết mới, một đảo chiều hoặc một câu hỏi cụ thể. "
                         "KHÔNG dùng câu dẫn sáo: " + ", ".join(f"“{c}”" for c in TEASER_CLICHES) + ".")
    elif beat:
        lines.append("Câu cuối phải gây tò mò hoặc bất ngờ, dẫn sang ý tiếp theo.")
    if used:
        lines.append("Dữ kiện được dùng: " + " | ".join(f"{f['claim_vi']} ({f.get('caveats', '')})" for f in used))
    st = research.get("story") or {}
    if st:                                                  # story-series episode (services/creative/story.py): fiction, keep the plot
        lines.append("Đây là TRUYỆN HƯ CẤU: giữ đúng nhân vật, diễn biến và thoại; không thêm số liệu, không “sự thật”. Nhân vật: "
                     + ", ".join(f"{c['name']} ({c.get('role', '')})" for c in st.get("characters", [])[:4]))
    if research.get("avoid"):
        lines.append("KHÔNG dùng các ý sau: " + " | ".join(a["claim"] for a in research["avoid"]))
    if note:
        lines.append(note)
    lines += [f"Đoạn hiện tại ({sec['kind']}): {sec['narration']}",
              "Trả lời ĐÚNG 2 dòng, không viết gì khác:",
              "NARRATION: <lời đọc, số viết bằng chữ>",
              "SUBTITLE: <cùng nội dung, số viết bằng chữ số>"]
    return "\n".join(lines)


def _parse_rewrite(text: str) -> tuple[str, str] | None:
    got = {k.upper(): v.strip().strip('"“”') for k, v in REWRITE_RE.findall(clean_output(text))}
    narration = got.get("NARRATION")
    if not narration:
        lines = [ln.strip() for ln in clean_output(text).splitlines() if ln.strip() and not ln.strip().startswith(("<", "#"))]
        narration = max(lines, key=len) if lines else ""
    return (narration, got.get("SUBTITLE") or narration) if narration else None


def fit_script(job: str, call: Callable[[str, int], tuple[bool, str]], timeout_s: int,
               say: Callable[[str], None] = lambda _m: None, rounds: int = 2) -> None:
    """Small models write sections that are far too short (job 0001: 123–164 syllables for 60 s).
    Instead of re-asking for the whole script, rewrite only the sections that are too short/long, one small call each.
    Each rewrite asks for a curiosity line at the end, so the section is then marked curiosity_beat honestly.

    Runs on fit_start / fit_next / fit_take (ADR-0029): the runner drives the same steps over the port with its own
    model call (stoppable, live log); stage.sh comes here with its own `call`."""
    st = fit_start(job, rounds)
    while True:
        st = fit_next(job, st)
        for m in st.pop("say", []):
            say(m)
        if st.get("prompt") is None:
            return
        ok, text = call(st["prompt"], timeout_s)
        st = fit_take(job, st, ok, text)
        for m in st.pop("say", []):
            say(m)


def _fit_limits(job: str) -> tuple[dict, dict, float, int, int]:
    st = artifacts.store()                                  # the job's files through the store (ADR-0021)
    brief = st.read_json(job, "brief.json")
    research = st.read_json(job, "research_brief.json", default={})
    rate = speaking_rate(language=brief_language(brief))         # English video: words / s (ADR-0049)
    return brief, research, rate, int(HOOK_MAX_S * rate) - 1, int((BEAT_MAX_S - 1) * rate)


def fit_start(job: str, rounds: int = 2) -> dict:
    """The state of a fit (JSON: it crosses the RPC): round 0 of `rounds`, planned at once."""
    return _fit_plan(job, {"round": 0, "rounds": int(rounds), "done": False, "say": [], "prompt": None})


def _fit_plan(job: str, st: dict) -> dict:
    """A new round: which sections are too short / too long (the round loop of fit_script before ADR-0029)."""
    if st["round"] >= st["rounds"]:
        st["done"] = True
        return st
    brief, _research, rate, hook_max, each_max = _fit_limits(job)
    dur = float(brief.get("duration_s", 60))
    d = artifacts.store().read_json(job, "script.json")
    secs = [(i, x) for i, x in enumerate(d.get("sections", [])) if isinstance(x, dict) and x.get("narration")]
    if not secs:
        st["done"] = True
        return st
    dialogue = bool(d.get("cast"))           # a cartoon: short replies ("Ba lô? Nằm ở trong má á?") are the point
    names = {}
    if dialogue:
        from libs.common import ports                      # media: the puppets (ADR-0018)
        from libs.contracts.animation import AnimError
        for c in d["cast"]:
            try:
                names[c["puppet"]] = ports.media().puppet_load(c["puppet"])[0]["name"]
            except (AnimError, KeyError):
                names[c.get("puppet")] = c.get("puppet")
    lang = brief_language(brief)
    syl = [count_units(x["narration"], lang) for _, x in secs]     # English: words (ADR-0049)
    n, total = len(secs), sum(syl)
    over = scene_overhead(n) if dialogue else 0.0             # a cartoon's scenes add their lead-in / tail
    lo, hi = round((dur * (1 - TOL) - over - GAP_S * (n - 1)) * rate), round((dur * (1 + TOL) - over - GAP_S * (n - 1)) * rate)
    hook_syl = next((c for (_, x), c in zip(secs, syl) if x.get("kind") == "hook"), 0)
    per = max(15, min(each_max, round(((lo + hi) / 2 - min(hook_syl, hook_max)) / max(1, n - 1))))
    work = []
    for (i, x), c in zip(secs, syl):
        if x.get("kind") == "hook":
            if c > hook_max:
                work.append([i, max(10, hook_max - 8), hook_max])
        elif c > each_max:
            work.append([i, per - 3, min(per + 3, each_max)] if not dialogue else [i, max(8, each_max - 10), each_max])
        elif not dialogue and total < lo and c < per - 4:
            work.append([i, per - 3, min(per + 3, each_max)])
    if not work:
        st["done"] = True
        return st
    unit = "từ" if lang == "en" else "âm tiết"
    st["say"].append(f"↳ chỉnh độ dài {len(work)} section (tổng {total} {unit}, cần {lo}–{hi}; mỗi section ~{per})")
    st.update(doc=d, work=work, item=0, attempt=0, note="", changed=False, dialogue=dialogue, names=names)
    return st


def fit_next(job: str, st: dict) -> dict:
    """The next rewrite to ask: st["prompt"] (None = the fit is over). st["say"]: lines to log first."""
    st.setdefault("say", [])
    if st.get("done"):
        st["prompt"] = None
        return st
    i, a, b = st["work"][st["item"]]
    x = st["doc"]["sections"][i]
    brief, research, *_ = _fit_limits(job)
    beat = x.get("kind") not in ("cta",) and not st.get("dialogue")
    st["prompt"] = _rewrite_prompt(brief, research, x, a, b, beat, st["note"],
                                   speaker=(st.get("names") or {}).get(x.get("who"), ""),
                                   context=None if st.get("dialogue") else _rewrite_context(st["doc"], i))
    return st


def fit_take(job: str, st: dict, ok: bool, text: str) -> dict:
    """The model's answer to st["prompt"]: keep the rewrite (or ask once more / skip), end the round (script.json is
    written only at the end of a round that changed something, as before), plan the next one."""
    st.setdefault("say", [])
    i, a, b = st["work"][st["item"]]
    x = st["doc"]["sections"][i]
    brief, _research, _rate, hook_max, each_max = _fit_limits(job)
    lang = brief_language(brief)
    dialogue = bool(st.get("dialogue"))
    beat = x.get("kind") not in ("cta",) and not dialogue
    old_c, mid = count_units(x["narration"], lang), (a + b) / 2
    cap = (hook_max if x.get("kind") == "hook" else each_max) + 3
    attempt = st["attempt"]
    st["prompt"] = None
    if not ok:
        st["say"].append(f"  ✘ {x['id']}: {text[-200:]}")
        st["done"] = True                                   # nothing of this round is written
        return st
    got = _parse_rewrite(text)
    new_c = count_units(got[0], lang) if got else 0
    fits = (3 <= new_c <= b) if dialogue else (abs(new_c - mid) < abs(old_c - mid) and new_c <= cap)
    if got and fits:                     # a dialogue line only had to get shorter (not as long as a narration)
        x["narration"], x["subtitle_text"] = got
        if beat:
            x["curiosity_beat"] = True
        st["changed"] = True
        st["say"].append(f"  ✔ {x['id']}: {old_c} → {new_c} {'từ' if lang == 'en' else 'âm tiết'}" + (" (lần 2)" if attempt else ""))
        return _fit_next_item(job, st)
    if attempt == 0 and got and new_c > cap:              # an overshoot (gemini flash-lite: 37–39 for 29–35, job 0011)
        st["note"] = (f"Bản bạn vừa viết có {new_c} từ — QUÁ DÀI. Viết lại NGẮN hơn: đúng {a}–{b} từ (đếm lại trước khi trả lời). "
                      f"Bản vừa rồi: {got[0]}")          # gets ONE more try
        st["attempt"] = 1
        return st
    st["say"].append(f"  · {x['id']}: bỏ qua bản viết lại ({new_c} {'từ' if lang == 'en' else 'âm tiết'})")
    return _fit_next_item(job, st)


def _fit_next_item(job: str, st: dict) -> dict:
    st.update(item=st["item"] + 1, attempt=0, note="")
    if st["item"] < len(st["work"]):
        return st
    if not st["changed"]:                                    # a round that changed nothing: done
        st["done"] = True
        return st
    artifacts.store().write_json(job, "script.json", st["doc"])     # the bytes of save_json (libs/platform/artifacts.py)
    st["round"] += 1
    return _fit_plan(job, st)


SCENE_EXAMPLE = {   # concrete shape for small models: the auto example (required fields only) has no prompt → model chose text_card everywhere
    "style_bible": {"look": "cinematic photoreal, vertical 9:16, soft natural light, shallow depth of field, no text, no letters, no watermark",
                    "palette": "#1E3A5F, #F2A541",
                    "characters": [{"name": "Linh", "description": "Linh, a 20-year-old Vietnamese university student, shoulder-length black hair, oversized grey hoodie"}]},
    "scenes": [
        {"id": "s01", "section_id": "hook", "start_s": 0, "end_s": 0, "visual_type": "ai_image",
         "description": "Linh ngồi trước laptop lúc 3 giờ sáng, mắt đỏ",
         "prompt": "Linh, a 20-year-old Vietnamese university student, shoulder-length black hair, oversized grey hoodie, staring at a laptop "
                   "in a dark dorm room at 3 a.m., close-up from a low angle, cold blue screen light on her tired face",
         "camera": "close-up", "motion": "zoom_in", "highlight_words": ["3 giờ sáng"]},
        {"id": "s02", "section_id": "v1", "start_s": 0, "end_s": 0, "visual_type": "text_card",
         "description": "Thẻ số: 40%", "prompt": "", "camera": "none", "motion": "none", "highlight_words": ["40%"]}]}
AI_IMAGE_MIN = 0.6   # default share of ai_image scenes (9/14 passes); override: line.scene_ai_image_min in config/studio.yaml


def ai_image_min() -> float:
    try:
        return float(_line_cfg().get("scene_ai_image_min", AI_IMAGE_MIN))
    except (TypeError, ValueError):
        return AI_IMAGE_MIN


def reused_images(scenes: list[dict]) -> tuple[set[str], list[str]]:
    """same_image_as (ADR-0050): (ids of scenes that validly reuse an earlier picture, "sNN → sMM" for broken links).
    Valid = an ai_image scene pointing to an EARLIER ai_image scene that has its own picture (no same_image_as) — the
    same rule services/media/images.reuse_sources follows (a broken link is drawn as a new picture there)."""
    own: set[str] = set()
    ok: set[str] = set()
    bad: list[str] = []
    for x in scenes:
        src = x.get("same_image_as")
        if src:
            if x.get("visual_type") == "ai_image" and src in own:
                ok.add(x.get("id"))
                continue
            bad.append(f"{x.get('id')} → {src}")
        if x.get("visual_type") == "ai_image":
            own.add(x.get("id"))
    return ok, bad


def scene_plan_issues(job: str) -> list[str]:
    """director skill: most scenes ai_image, each with a real English prompt. Schema alone lets a model pick text_card for every scene."""
    try:
        plan = json.loads((data_dir() / job / "scene_plan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    scenes = plan.get("scenes", [])
    if not scenes:
        return ["scene_plan không có cảnh nào"]
    ai = [x for x in scenes if x.get("visual_type") == "ai_image"]     # a scene reusing a picture still counts here
    out = []
    pct = round(ai_image_min() * 100)
    need = -(-pct * len(scenes) // 100)
    if len(ai) < need:
        out.append(f"Chỉ {len(ai)}/{len(scenes)} cảnh là ai_image — cần ≥ {need}. Đổi các cảnh không có con số lớn sang ai_image và viết prompt.")
    copies, bad = reused_images(scenes)                                 # long story (ADR-0050): same_image_as
    if bad:
        out.append("same_image_as phải trỏ tới cảnh ai_image ĐỨNG TRƯỚC có ảnh riêng (không phải cảnh cũng dùng lại ảnh): "
                   + ", ".join(bad))
    ai = [x for x in ai if x.get("id") not in copies]                   # the scenes that get a new AI picture
    weak = [x["id"] for x in ai if len(str(x.get("prompt", "")).split()) < 15]
    if weak:
        out.append(f"Cảnh ai_image thiếu prompt tiếng Anh ≥ 15 từ: {', '.join(weak)}")
    from services.creative import story
    if story.is_long_story(job):
        cap = story.long_image_cap(story.brief_duration(job))
        if len(ai) > cap:
            out.append(f"Truyện dài: tối đa {cap} ảnh AI mới (đang có {len(ai)}) — cảnh khác dùng lại ảnh bằng same_image_as")
    ch = ports.media().character_for_job(job)
    if ch and ai:
        with_ch = [x for x in ai if ports.media().character_uses(str(x.get("prompt", "")), ch)]
        need = -(-len(ai) * CHAR_MIN_PCT // 100)
        if len(with_ch) < need:
            out.append(f"Chỉ {len(with_ch)}/{len(ai)} cảnh ai_image có nhân vật {ch['name']} — cần ≥ {need}. "
                       f"Prompt các cảnh có người phải BẮT ĐẦU bằng \"{ch['name']}, …\" (mô tả nguyên văn).")
    return out


CHAR_MIN_PCT = 60   # share of ai_image scenes that must show the job's character


def apply_character(job: str) -> int:
    """After the model wrote scene_plan.json: force the job's character into style_bible and every prompt naming it;
    a story episode: every character's face (not a fixed outfit) into the prompts naming it (services/creative/story.py)."""
    from services.creative import story
    ch = ports.media().character_for_job(job)
    chars = story.characters_of(job)
    f = data_dir() / job / "scene_plan.json"
    if not (ch or chars) or not f.is_file():
        return 0
    plan = json.loads(f.read_text(encoding="utf-8"))
    n = story.enforce_faces(plan, [c for c in chars if not ch or c["name"] != ch["name"]])
    n = ports.media().character_enforce_plan(plan, ch) if ch else n
    save_json(f, plan)
    return n


def cast_block(job: str, stage: str) -> str:
    """Cartoon job (brief.cast): each puppet's name, species, personality, traits, voice — and for the scene plan its
    poses / faces + the backgrounds. '' for any other job / step."""
    if stage not in ("script", "animation_plan", "package"):
        return ""
    store = artifacts.store()                               # the job's files through the store (ADR-0021)
    try:
        brief = store.read_json(job, "brief.json")
    except (OSError, ValueError):
        return ""
    if brief.get("pipeline") != "animation" or not brief.get("cast"):
        return ""
    from libs.contracts.animation import BACKGROUNDS, AnimError     # media owns the puppets (ADR-0018)
    lines = ["# DÀN NHÂN VẬT (library/puppets — đây là toàn bộ thông tin, không cần mở file)"]
    for pid in brief["cast"]:
        try:
            m = ports.media().puppet_load(pid)[0]
        except AnimError:
            continue
        bits = [f"loài: {m['species']}" if m.get("species") else "", f"tính cách: {', '.join(m.get('personality') or [])}" if m.get("personality") else "",
                f"đặc điểm: {', '.join(m.get('traits') or [])}" if m.get("traits") else "", m.get("tagline") or "", m.get("description") or ""]
        lines.append(f"- `{pid}` = {m['name']} · " + " · ".join(b for b in bits if b))
        if stage == "animation_plan":
            lines.append(f"  tư thế: {', '.join(m['poses'])} · biểu cảm: {', '.join(m['expressions'])}")
    if stage == "animation_plan":
        lines.append(f"- Phông có sẵn: {', '.join(sorted(f.stem for f in BACKGROUNDS.glob('*.svg')))} · khổ {brief.get('aspect') or '9:16'}")
        if store.exists(job, "script.json"):
            script = store.read_json(job, "script.json")
            lines.append("# ÁNH XẠ NGƯỜI NÓI (script.json là nguồn chuẩn; không sửa script.json)")
            lines.extend(f"- `{s['id']}` → puppet `{s.get('who')}`"
                         for s in script.get("sections", []) if s.get("id"))
        lines.append("Trong animation.json, `lines[].who` là chỉ số 0-based trong `scenes[].characters`; "
                     "chọn đúng phần tử có `puppet` trùng với `who` của section tương ứng trong script.json.")
    elif stage == "script":
        lines.append("Trong script.json, `sections[].who` là puppet id trong ngoặc ở trên.")
    return "\n".join(lines)


def character_block(job: str) -> str:
    ch = ports.media().character_for_job(job)
    if not ch:
        return ""
    return (f"# NHÂN VẬT CHÍNH (bắt buộc): {ch['name']}\n"
            f"- style_bible.characters = [{{\"name\": \"{ch['name']}\", \"description\": \"{ch['description']}\"}}]\n"
            f"- Mọi cảnh có người là {ch['name']}; ít nhất {CHAR_MIN_PCT}% cảnh ai_image có {ch['name']}.\n"
            f"- Prompt của cảnh có {ch['name']} BẮT ĐẦU bằng nguyên văn: \"{ch['description']}, \" rồi mới tới hành động, bối cảnh, góc máy, ánh sáng.\n"
            f"- Không mô tả lại ngoại hình khác (tóc, kính, áo) — giữ đúng mô tả trên để mọi cảnh cùng một người.")


def _compact(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        text = json.dumps(json.loads(text), ensure_ascii=False, separators=(",", ":"))
    return text


def _rel(name: str) -> str:
    return "captions.md" if name == "captions" else f"{name}.json"


def build_prompt(job: str, stage: dict, feedback: str | None = None, qa_issues: list[str] | None = None,
                 engine: str = "local") -> str:
    """The self-contained prompt of a creative stage, shared by the `local` engine and `claude` over the Claude API
    (engine="claude_api", ADR-0013 §3): same skill, rules, inputs, schema and `<<<FILE>>>` answer format. claude_api: no
    Qwen switch line, and the research step has Claude's web search (services/creative/claude_api.py)."""
    from services.creative import story
    stage = story.stage_spec(job, stage)                          # story-series episode: its skill / rules (services/creative/story.py)
    name = stage["name"]
    jdir = data_dir() / job
    outs = [_rel(o) for o in stage["outputs"]]
    api = engine == "claude_api"
    prefix = "" if api else _line_cfg().get("local_prompt_prefix", "/no_think")      # Qwen3 soft switch: no reasoning → much faster
    tools = ("Công cụ duy nhất của bạn là web search: dùng nó để tìm và kiểm nguồn thật — mọi URL bạn ghi phải là trang "
             "bạn đã thấy trong kết quả tìm kiếm. Không đọc/ghi file, không chạy lệnh." if api and name == "research"
             else "Bạn KHÔNG có công cụ: không đọc/ghi file, không chạy lệnh, không lên web.")
    parts = [
        *([prefix] if prefix else []),
        "Bạn là agent sản xuất video Shorts/Reels/TikTok tiếng Việt. CHẾ ĐỘ LINE: không có người dùng trong phiên này — "
        "KHÔNG hỏi lại, tự quyết định hợp lý theo brief.",
        f"{tools} Mọi thứ cần thiết nằm trong prompt này. "
        "Bỏ qua mọi bước 'chạy lệnh' hay 'ghi checkpoint' trong skill — runner tự làm.",
        f"# VIỆC CẦN LÀM — job {job}, stage `{name}`",
        f"Tạo: {', '.join(outs)} và line/{name}.txt (tóm tắt tiếng Việt ≤ 700 ký tự để gửi qua LINE).",
    ]
    if STAGE_NOTES.get(name):
        pct = round(ai_image_min() * 100)
        parts.append(STAGE_NOTES[name].format(ai_pct=pct, card_pct=100 - pct))
    if name == "scene_plan" and character_block(job):
        parts.append(character_block(job))
    if cast_block(job, name):
        parts.append(cast_block(job, name))
    if name == "package":
        from libs.common import ports              # qa (ADR-0018)
        parts.append(ports.qa().caption_brief(job))
    from services.creative import series
    block = series.prompt_block(job, name)                         # series episode (docs/SERIES-PLAN.md S2)
    if block:
        parts.append(block)
    from libs.common import ports                                  # catalog (ADR-0018)
    chan = ports.catalog().channel_prompt_block(job, name)                        # the channel profile (library/channels/<id>)
    if chan:
        parts.append(chan)
    lesson = ports.catalog().learnings_prompt_block(name, job)                    # what real retention numbers taught (channel, then shared)
    if lesson:
        parts.append(lesson)
    if name == "script":
        try:
            parts.append(script_budget(json.loads((jdir / "brief.json").read_text(encoding="utf-8")), story=story.is_story_job(job)))
        except (OSError, ValueError, KeyError):
            pass
    skill = PROJECT_ROOT / stage["skill"]
    parts += [f"# SKILL CỦA DIRECTOR ({stage['skill']})", skill.read_text(encoding="utf-8")]
    if stage.get("rules"):
        parts += ["# QUY TẮC BẮT BUỘC", "\n".join(f"- {r}" for r in stage["rules"])]
    if stage.get("review"):
        parts += ["# TIÊU CHÍ ĐƯỢC CHẤM", "\n".join(f"- {r}" for r in stage["review"])]

    inputs = list(dict.fromkeys(["brief", *stage.get("inputs", [])]))
    for i in inputs:
        f = jdir / _rel(i)
        if f.is_file() and i not in stage["outputs"]:
            parts += [f"# INPUT: {_rel(i)}", _compact(f)]
    for o in stage["outputs"]:                              # redo / retry: show the current version to be improved
        f = jdir / _rel(o)
        if f.is_file():
            if name in ("animation_plan", "scene_plan") and (jdir / "script.json").is_file() \
                    and (jdir / "script.json").stat().st_mtime > f.stat().st_mtime:
                continue                     # a plan made for an older script: a small model copies its old lines (job 0031)
            if name in ("animation_plan", "scene_plan") and (jdir / "script.json").is_file() \
                    and (jdir / "script.json").stat().st_mtime > f.stat().st_mtime:
                continue                     # a plan made for an older script: a small model copies its old lines (job 0031)
            if name == "package":
                # captions follow the script: an old file written for another script would just be copied again
                # (job 0001: caption v1 kept after the script was rewritten) — shown only to fix it (QA issues / feedback)
                stale = (jdir / "script.json").is_file() and (jdir / "script.json").stat().st_mtime > f.stat().st_mtime
                if not (qa_issues or feedback) or (stale and not qa_issues):
                    continue
            parts += [f"# BẢN HIỆN CÓ của {_rel(o)} (sửa lại thay vì viết từ đầu nếu có góp ý/lỗi bên dưới)", _compact(f)]
    for o in stage["outputs"]:
        if has_schema(o):
            schema = json.loads((SCHEMA_DIR / f"{o}.schema.json").read_text(encoding="utf-8"))
            try:
                example, notes = schema_guide(schema)
            except (KeyError, TypeError, ValueError):          # example is a bonus: never block the stage on it
                example, notes = None, []
            if o == "scene_plan":
                example = json.loads(json.dumps(SCENE_EXAMPLE))
                ch = ports.media().character_for_job(job)
                if ch:                                          # example must show THIS character, not "Linh"
                    example["style_bible"]["characters"] = [{"name": ch["name"], "description": ch["description"]}]
                    s01 = example["scenes"][0]
                    s01["prompt"] = ch["description"] + ", staring at a laptop in a dark dorm room at 3 a.m., close-up from a low angle, cold blue screen light on her tired face"
                    s01["description"] = f"{ch['name']} ngồi trước laptop lúc 3 giờ sáng, mắt đỏ"
            parts += [f"# JSON SCHEMA của {_rel(o)} (phải hợp lệ tuyệt đối, không thêm trường lạ)", _compact(SCHEMA_DIR / f"{o}.schema.json"),
                      ]
            if example is not None:
                parts += [f"# VÍ DỤ CẤU TRÚC HỢP LỆ của {_rel(o)} (chỉ để theo đúng khóa và kiểu dữ liệu; nội dung phải là của video này)",
                          json.dumps(example, ensure_ascii=False, separators=(",", ":"))]
            if notes:
                parts += ["# RÀNG BUỘC DỄ SAI", "\n".join(f"- {n}" for n in notes)]
    if feedback:
        parts += ["# GÓP Ý CỦA NGƯỜI DÙNG (bắt buộc làm theo)", feedback]
    if qa_issues:
        parts += ["# LẦN TRƯỚC CHƯA ĐẠT — sửa các lỗi sau", "\n".join(f"- {i}" for i in qa_issues)]

    example = "\n".join(f"<<<FILE {o}>>>\n{'<nội dung markdown>' if o.endswith('.md') else '{ …JSON hợp lệ… }'}\n<<<END>>>" for o in outs)
    parts += [
        "# ĐỊNH DẠNG TRẢ LỜI (bắt buộc)",
        "Chỉ trả về các khối dưới đây, KHÔNG viết gì ngoài khối, KHÔNG bọc ``` trong khối. Tên file chính xác như mẫu:",
        f"{example}\n<<<FILE line/{name}.txt>>>\n<tóm tắt tiếng Việt ≤ 700 ký tự>\n<<<END>>>",
    ]
    return "\n\n".join(parts)


def _strip_fence(text: str) -> str:
    m = FENCE_RE.match(text)
    return (m.group(1) if m else text).strip()


def parse_files(text: str, allowed: set[str], job: str = "") -> dict[str, str]:
    """`<<<FILE name>>>…<<<END>>>` blocks → {name: content}. Names are job-relative; other names are ignored."""
    found: dict[str, str] = {}
    for name, body in FILE_RE.findall(clean_output(text)):
        name = name.strip().lstrip("./")
        if job and name.startswith(f"projects/{job}/"):
            name = name[len(f"projects/{job}/"):]
        if name in allowed:
            found[name] = _strip_fence(body)
    return found


def extract_outputs(job: str, stage: dict, answer: str) -> tuple[dict, list[str]]:
    """Parse the artifacts of `answer` WITHOUT writing anything: ({rel: parsed JSON | text}, problems).
    Used by write_outputs and by the model lab (services/creative/lab.py: try a model on a stage, nothing saved)."""
    name = stage["name"]
    outs = [_rel(o) for o in stage["outputs"]]
    summary = f"line/{name}.txt"
    text = clean_output(answer)
    files = parse_files(text, {*outs, summary}, job)
    if not any(o in files for o in outs) and len(outs) == 1:          # model forgot the markers → take a lone JSON/markdown body
        body = _strip_fence(text)
        if outs[0].endswith(".json") and "{" in body:
            files[outs[0]] = body[body.index("{"): body.rindex("}") + 1] if "}" in body else body
        elif outs[0].endswith(".md") and len(body) > 200:
            files[outs[0]] = body
    problems: list[str] = []
    parsed: dict = {}
    for rel in outs:
        if rel not in files:
            problems.append(f"Thiếu khối <<<FILE {rel}>>> trong câu trả lời")
        elif rel.endswith(".json"):
            try:
                parsed[rel] = json.loads(files[rel])
            except json.JSONDecodeError as exc:
                bad = files[rel].split("\n")[exc.lineno - 1] if 0 < exc.lineno <= len(files[rel].split("\n")) else ""
                lo = max(0, exc.colno - 80)
                problems.append(f"{rel} không phải JSON hợp lệ: {exc}. Dòng {exc.lineno} lỗi: …{bad[lo:exc.colno + 40].strip()}… "
                                "(thường do chuỗi bị lặp/ghép 2 lần, URL bị cắt dở, hoặc thiếu dấu phẩy) — viết lại dòng đó, mỗi giá trị đúng 1 lần")
        else:
            parsed[rel] = files[rel].rstrip() + "\n"
    if summary in files:
        parsed[summary] = files[summary][:700]
    return parsed, problems


def write_outputs(job: str, stage: dict, answer: str) -> list[str]:
    """Write the artifacts found in `answer` into the job dir. Return problems (empty = all outputs written)."""
    parsed, problems = extract_outputs(job, stage, answer)
    jdir = data_dir() / job
    for rel, value in parsed.items():
        if rel.endswith(".json"):
            save_json(jdir / rel, value)
        else:
            (jdir / rel).parent.mkdir(parents=True, exist_ok=True)
            (jdir / rel).write_text(value, encoding="utf-8")
    return problems


__all__ = ["agent_dir", "available", "build_prompt", "clean_output", "fill_subtitles", "fit_script", "fit_start", "fit_next", "fit_take", "apply_character", "character_block", "qa_hints", "scene_plan_issues", "script_budget", "script_hints", "parse_files", "extract_outputs", "run_local_agent", "write_outputs"]
