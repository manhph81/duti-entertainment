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
from libs.platform.env import get_secret, save_json
from libs.platform.platform import data_dir
from libs.contracts.schemas import SCHEMA_DIR, has_schema
from libs.common.script_timing import assign_timings, count_syllables, curiosity_gaps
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
    return (os.environ.get("STUDIO_LOCAL_AGENT_URL") or _line_cfg().get("local_agent_url") or "http://127.0.0.1:8888").rstrip("/")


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
    body = {"prompt": prompt, "model": model or None, "timeout_s": max(5, min(int(timeout_s), 7200)), "client": "ai-film",
            "job": job, "stage": stage, "think": False}
    req = urllib.request.Request(f"{agent_url()}/api/complete", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-Agent-Token": token})
    try:
        with urllib.request.urlopen(req, timeout=timeout_s + 30) as r:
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


def _complete_one(prompt: str, timeout_s: int, model: str, ctx: dict) -> dict:
    """One call to one model. Gateway first (any model); gateway down + Ollama model → chat.sh (as before P2); API model →
    error with how to start it. Every call is counted (services/creative/usage.py), also the failed ones."""
    if model.startswith("api:"):                                   # /no_think is a Qwen switch: noise for API models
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
        print(f"  ⚠ model {_short(m)} lỗi ({(r.get('error') or '')[:120]}) → chuyển sang model dự phòng {_short(chain[i + 1])}", flush=True)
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
    rate, dur = speaking_rate(), float(brief.get("duration_s", 60))
    n = max(8, round(dur / 6.5))                              # sections of ~6 s each
    target = round((dur - GAP_S * (n - 1)) * rate)
    lo, hi = round((dur * (1 - TOL) - GAP_S * (n - 1)) * rate), round((dur * (1 + TOL) - GAP_S * (n - 1)) * rate)
    hook = int(HOOK_MAX_S * rate) - 1
    each = int((BEAT_MAX_S - 1) * rate)
    return (f"NGÂN SÁCH ÂM TIẾT (1 âm tiết = 1 từ cách nhau bởi dấu cách; tốc độ đọc {rate:g} âm tiết/giây, video {dur:g}s):\n"
            f"- TỔNG narration phải {lo}–{hi} âm tiết (mục tiêu {target}). Ít hơn là video quá ngắn → bị loại.\n"
            f"- Khoảng {n} section: 1 hook, 1 curiosity, {n - 4} value, 1 open_loop, 1 cta. Mỗi section {int(target / n) - 5}–{each} âm tiết.\n"
            + (f"- DỄ ĐẾM: mỗi section (trừ hook) 2–3 câu kể CHUYỆN, mỗi câu 9–14 từ. Thiếu chữ thì thêm hành động, cảm xúc, "
               f"câu thoại của nhân vật — KHÔNG thêm câu hỏi.\n" if story else
               f"- DỄ ĐẾM: mỗi section (trừ hook) viết ĐÚNG 3 câu, mỗi câu 9–12 từ. hook 2 câu ngắn. Đừng viết 1 câu cho mỗi section — quá ngắn.\n")
            + f"- hook tối đa {hook} âm tiết (đọc ≤ {HOOK_MAX_S:g}s). Section nào cũng ≤ {each} âm tiết.\n"
            f"- Đặt curiosity_beat=true cho MỌI section trừ cta: mỗi section dài ~{round(target / n / rate)}s nên khoảng cách giữa 2 beat mới ≤ {BEAT_MAX_S:g}s (QA đo từ đầu section này tới đầu section beat kế tiếp).\n"
            + (f"- TRUYỆN: curiosity beat là một điều MỚI XẢY RA trong section đó — twist, câu thoại bất ngờ, bí mật hé lộ, nhân vật "
               f"suýt bị phát hiện. KHÔNG phải câu hỏi tu từ (“Liệu … không?”, “… không đây?”). Cả các section curiosity + value "
               f"chỉ được tối đa {STORY_QUESTIONS_MAX} câu hỏi; câu hỏi để dành cho hook / open_loop.\n" if story else "")
            + "- Mọi section đều ghi subtitle_text (= narration nhưng số viết bằng chữ số, vd \"40%\").")


def script_hints(script: dict, brief: dict, story: bool = False) -> list[str]:
    """Actionable syllable-level fixes for a script that failed QA (the QA messages are in seconds)."""
    rate, dur = speaking_rate(), float(brief.get("duration_s", 60))
    secs = script["sections"]
    syl = [count_syllables(x["narration"]) for x in secs]
    total, n = sum(syl), len(secs)
    lo, hi = round((dur * (1 - TOL) - GAP_S * (n - 1)) * rate), round((dur * (1 + TOL) - GAP_S * (n - 1)) * rate)
    out = [f"Đếm âm tiết: " + ", ".join(f"{x['id']}={c}" for x, c in zip(secs, syl)) + f" → TỔNG {total} (cần {lo}–{hi})"]
    if total < lo:
        out.append(f"THIẾU ~{round((lo + hi) / 2 - total)} âm tiết: " + (
            "kể kỹ hơn từng cảnh (hành động, cảm xúc, câu thoại trong ngoặc kép) hoặc tách 1 beat thành 2 section — KHÔNG thêm câu hỏi."
            if story else "viết dài hơn mỗi section value (30–35 âm tiết) hoặc thêm section value mới từ fact còn chưa dùng."))
    elif total > hi:
        out.append(f"THỪA ~{total - round((lo + hi) / 2)} âm tiết: cắt bớt câu thừa.")
    hook = next((c for x, c in zip(secs, syl) if x["kind"] == "hook"), None)
    if hook is not None and hook / rate > HOOK_MAX_S:
        out.append(f"hook {hook} âm tiết = {hook / rate:.1f}s: rút còn ≤ {int(HOOK_MAX_S * rate) - 1} âm tiết.")
    for x, c in zip(secs, syl):
        if c / rate > BEAT_MAX_S:
            out.append(f"{x['id']} {c} âm tiết = {c / rate:.1f}s: tách đôi hoặc rút còn ≤ {int((BEAT_MAX_S - 1) * rate)} âm tiết.")
    timed = json.loads(json.dumps(secs))
    assign_timings(timed, rate)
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


def _rewrite_prompt(brief: dict, research: dict, sec: dict, lo: int, hi: int, beat: bool, note: str = "") -> str:
    facts = {f["id"]: f for f in research.get("facts", [])}
    used = [facts[x] for x in sec.get("sources", []) if x in facts] or list(facts.values())[:3]
    shrink = count_syllables(sec["narration"]) > hi
    k = max(1, round(hi / 11))
    prefix = _line_cfg().get("local_prompt_prefix", "/no_think")
    lines = [
        *([prefix] if prefix else []),
        f"Bạn viết lời thoại video TikTok tiếng Việt về \"{brief.get('topic', '')}\" cho {brief.get('audience', 'người xem trẻ')}.",
        (f"RÚT GỌN đoạn dưới đây còn 1–2 câu, TỔNG {lo}–{hi} từ, giữ ý gây sốc/tò mò." if shrink else
         f"Viết lại đoạn dưới đây thành {k} câu, TỔNG {lo}–{hi} từ (đếm từng từ cách nhau bởi dấu cách)."),
        "Giữ đúng ý và số liệu đang có. Được thêm giải thích, ví dụ đời thường hoặc cảm giác của người xem; KHÔNG thêm số liệu mới.",
        "Câu ngắn (mỗi câu ≤ 20 từ), giọng nói chuyện với bạn thân, không thuật ngữ.",
    ]
    if beat:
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
    rate = speaking_rate()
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
    syl = [count_syllables(x["narration"]) for _, x in secs]
    n, total = len(secs), sum(syl)
    lo, hi = round((dur * (1 - TOL) - GAP_S * (n - 1)) * rate), round((dur * (1 + TOL) - GAP_S * (n - 1)) * rate)
    hook_syl = next((c for (_, x), c in zip(secs, syl) if x.get("kind") == "hook"), 0)
    per = max(15, min(each_max, round(((lo + hi) / 2 - min(hook_syl, hook_max)) / max(1, n - 1))))
    work = []
    for (i, x), c in zip(secs, syl):
        if x.get("kind") == "hook":
            if c > hook_max:
                work.append([i, max(10, hook_max - 8), hook_max])
        elif c > each_max or (total < lo and c < per - 4):
            work.append([i, per - 3, min(per + 3, each_max)])
    if not work:
        st["done"] = True
        return st
    st["say"].append(f"↳ chỉnh độ dài {len(work)} section (tổng {total} âm tiết, cần {lo}–{hi}; mỗi section ~{per})")
    st.update(doc=d, work=work, item=0, attempt=0, note="", changed=False)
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
    st["prompt"] = _rewrite_prompt(brief, research, x, a, b, x.get("kind") not in ("cta",), st["note"])
    return st


def fit_take(job: str, st: dict, ok: bool, text: str) -> dict:
    """The model's answer to st["prompt"]: keep the rewrite (or ask once more / skip), end the round (script.json is
    written only at the end of a round that changed something, as before), plan the next one."""
    st.setdefault("say", [])
    i, a, b = st["work"][st["item"]]
    x = st["doc"]["sections"][i]
    _brief, _research, _rate, hook_max, each_max = _fit_limits(job)
    beat = x.get("kind") not in ("cta",)
    old_c, mid = count_syllables(x["narration"]), (a + b) / 2
    cap = (hook_max if x.get("kind") == "hook" else each_max) + 3
    attempt = st["attempt"]
    st["prompt"] = None
    if not ok:
        st["say"].append(f"  ✘ {x['id']}: {text[-200:]}")
        st["done"] = True                                   # nothing of this round is written
        return st
    got = _parse_rewrite(text)
    new_c = count_syllables(got[0]) if got else 0
    if got and abs(new_c - mid) < abs(old_c - mid) and new_c <= cap:
        x["narration"], x["subtitle_text"] = got
        if beat:
            x["curiosity_beat"] = True
        st["changed"] = True
        st["say"].append(f"  ✔ {x['id']}: {old_c} → {new_c} âm tiết" + (" (lần 2)" if attempt else ""))
        return _fit_next_item(job, st)
    if attempt == 0 and got and new_c > cap:              # an overshoot (gemini flash-lite: 37–39 for 29–35, job 0011)
        st["note"] = (f"Bản bạn vừa viết có {new_c} từ — QUÁ DÀI. Viết lại NGẮN hơn: đúng {a}–{b} từ (đếm lại trước khi trả lời). "
                      f"Bản vừa rồi: {got[0]}")          # gets ONE more try
        st["attempt"] = 1
        return st
    st["say"].append(f"  · {x['id']}: bỏ qua bản viết lại ({new_c} âm tiết)")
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


def scene_plan_issues(job: str) -> list[str]:
    """director skill: most scenes ai_image, each with a real English prompt. Schema alone lets a model pick text_card for every scene."""
    try:
        plan = json.loads((data_dir() / job / "scene_plan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    scenes = plan.get("scenes", [])
    if not scenes:
        return ["scene_plan không có cảnh nào"]
    ai = [x for x in scenes if x.get("visual_type") == "ai_image"]
    out = []
    pct = round(ai_image_min() * 100)
    need = -(-pct * len(scenes) // 100)
    if len(ai) < need:
        out.append(f"Chỉ {len(ai)}/{len(scenes)} cảnh là ai_image — cần ≥ {need}. Đổi các cảnh không có con số lớn sang ai_image và viết prompt.")
    weak = [x["id"] for x in ai if len(str(x.get("prompt", "")).split()) < 15]
    if weak:
        out.append(f"Cảnh ai_image thiếu prompt tiếng Anh ≥ 15 từ: {', '.join(weak)}")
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


def build_prompt(job: str, stage: dict, feedback: str | None = None, qa_issues: list[str] | None = None) -> str:
    from services.creative import story
    stage = story.stage_spec(job, stage)                          # story-series episode: its skill / rules (services/creative/story.py)
    name = stage["name"]
    jdir = data_dir() / job
    outs = [_rel(o) for o in stage["outputs"]]
    prefix = _line_cfg().get("local_prompt_prefix", "/no_think")      # Qwen3 soft switch: no reasoning → much faster
    parts = [
        *([prefix] if prefix else []),
        "Bạn là agent sản xuất video Shorts/Reels/TikTok tiếng Việt. CHẾ ĐỘ LINE: không có người dùng trong phiên này — "
        "KHÔNG hỏi lại, tự quyết định hợp lý theo brief.",
        "Bạn KHÔNG có công cụ: không đọc/ghi file, không chạy lệnh, không lên web. Mọi thứ cần thiết nằm trong prompt này. "
        "Bỏ qua mọi bước 'chạy lệnh' hay 'ghi checkpoint' trong skill — runner tự làm.",
        f"# VIỆC CẦN LÀM — job {job}, stage `{name}`",
        f"Tạo: {', '.join(outs)} và line/{name}.txt (tóm tắt tiếng Việt ≤ 700 ký tự để gửi qua LINE).",
    ]
    if STAGE_NOTES.get(name):
        pct = round(ai_image_min() * 100)
        parts.append(STAGE_NOTES[name].format(ai_pct=pct, card_pct=100 - pct))
    if name == "scene_plan" and character_block(job):
        parts.append(character_block(job))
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
