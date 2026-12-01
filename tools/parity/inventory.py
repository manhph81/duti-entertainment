"""Build the parity inventory of AI-film-studio (SPEC P-1) as Markdown, from the pinned baseline commit.

Usage:
    python tools/parity/inventory.py [<git checkout of the source>] <out.md> [--rev <sha>] [--allow-removed]
    (no checkout and no PORT_SOURCE: the baseline snapshot docs/port/source-<BASELINE>.tar.gz, ADR-0052)

- Files are read from git at --rev (default: the "Commit baseline" in docs/port/BASELINE.md), never from the
  working tree, so uncommitted changes in the source cannot leak into the baseline.
- Router prefixes come from the code (`APIRouter(prefix=...)` of the router a route is declared on), not from
  line numbers.
- Re-running keeps each item's ID and its filled "Đích" / "Parity" cells (matched by the item text). New items get
  the next free ID of their group; IDs are never reused. Removed items are listed, and the run fails (exit 1,
  nothing written) when a removed item was already done, unless --allow-removed.
"""
from __future__ import annotations

import argparse
import ast
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from port import layout  # noqa: E402  (open_source: the baseline snapshot in docs/port/ or a git checkout — ADR-0052)

BASELINE_DOC = ROOT / "docs/port/BASELINE.md"
CELL = re.compile(r"(?<!\\)\|")
ROW_ID = re.compile(r"([A-Z]+)-(\d{3})")
METHODS = ("get", "post", "put", "delete", "patch")
GROUPS = {
    "EP": "1. HTTP endpoints (gateway/*.py)",
    "TK": "2. Loại tác vụ nền (gateway/tasks.py `@kind`)",
    "LN": "3. Lệnh LINE (gateway/commands.py)",
    "UI": "4. Route web UI (ui/js/routes.js)",
    "CLI": "5. Lệnh CLI / script",
    "SC": "6. JSON schema (hợp đồng artifact)",
    "SK": "7. Skill / manifest (prompt nghiệp vụ)",
    "CF": "8. Khoá cấu hình (config/studio.yaml, mục cấp 1)",
    "ENV": "9. Biến môi trường (.env.example)",
    "DOC": "10. Tài liệu",
    "T": "11. Bộ test (số hàm test, trước khi parametrize)",
}
LINE_COMMANDS = [
    "`video <chủ đề> | <đối tượng> | <giây>`", "`series <chủ đề> | <số tập> | <đối tượng> | <giây>` · `series` (danh sách)",
    "`status [#id]`", "`resume #id`", "`tạm dừng / pause #id`", "`cancel / hủy #id` (+ xác nhận)", "`duyệt / ok / approve #id`",
    "`sửa / góp ý #id <góp ý>` (ảnh: `s03,s07`)", "`nhạc #id` · `nhạc #id ai` · `nhạc #id <n> <từ> <dài>`",
    "`giữ nhạc cũ #id` / `hủy đổi nhạc #id`", "`cách sửa #id`", "`quota`", "`help` / trợ giúp", "tin nhắn không rõ → help",
    "postback `pick` · `approve` · `revise` · `redo` · `cancel` · `music` · `series` · `fix`",
    "nhận file nhạc/audio gửi qua LINE → `library/music`",
]
UI_EXTRA = [
    "`#/beat/<id>/sing` — trang hát karaoke",
    "`#/jobs/<id>` drawer job (PipelineSteps, ArtifactTabs, ApprovalPanel, StepPanel, ReleaseBar…)",
    "`ui/duti_pain.html` — game Duti Paint (iframe sandbox, CSP)", "`/remote/login` — đăng nhập từ xa",
]


class InventoryError(Exception):
    pass


@dataclass
class Row:
    group: str
    num: int
    item: str
    target: str = ""
    status: str = "⬜"

    @property
    def id(self) -> str:
        return f"{self.group}-{self.num:03d}"

    def done(self) -> bool:
        return self.status == "✅"


class Source:
    """The source tree at one git revision, paths relative to the source directory."""

    def __init__(self, src: Path | None, rev: str):
        try:
            self.origin = layout.open_source(src)
            self.files = self.origin.files(rev)
        except (layout.SourceNotFound, subprocess.CalledProcessError) as exc:
            raise InventoryError(f"cannot list {rev} in {src or 'the snapshot'}: {exc}") from exc
        self.src, self.rev = src, rev
        if not self.files:
            raise InventoryError(f"no files at {rev} in {self.origin}")

    def read(self, path: str) -> str:
        try:
            return self.origin.read(self.rev, path).decode("utf-8")
        except (FileNotFoundError, subprocess.CalledProcessError) as exc:
            raise InventoryError(f"{path} not found at {self.rev}") from exc


def _const_str(node: ast.AST) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _router_prefixes(scope: ast.AST) -> dict[str, str]:
    """name -> prefix for `name = APIRouter(...)` / `name = FastAPI(...)` assigned directly in this scope."""
    out = {}
    for stmt in getattr(scope, "body", []):
        if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call):
            fn = stmt.value.func
            fname = fn.id if isinstance(fn, ast.Name) else fn.attr if isinstance(fn, ast.Attribute) else ""
            if fname in ("APIRouter", "FastAPI"):
                prefix = next((_const_str(k.value) or "" for k in stmt.value.keywords if k.arg == "prefix"), "")
                for t in stmt.targets:
                    if isinstance(t, ast.Name):
                        out[t.id] = prefix
    return out


def endpoints(path: str, text: str) -> list[tuple[int, str, str, str]]:
    """(line, METHOD, full path, router name) for every `@<router>.<method>("<path>")` in a module."""
    tree = ast.parse(text)
    for call in ast.walk(tree):
        if isinstance(call, ast.Call) and getattr(call.func, "attr", "") == "include_router":
            if any(k.arg == "prefix" for k in call.keywords):
                raise InventoryError(f"{path}:{call.lineno}: include_router(prefix=…) is not supported by the inventory")
    found = []

    def visit(scope: ast.AST, inherited: dict[str, str]) -> None:
        prefixes = {**inherited, **_router_prefixes(scope)}
        for node in ast.iter_child_nodes(scope):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for dec in node.decorator_list:
                    if (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) and dec.func.attr in METHODS
                            and isinstance(dec.func.value, ast.Name) and dec.args and _const_str(dec.args[0]) is not None):
                        name = dec.func.value.id
                        if name not in prefixes:
                            raise InventoryError(f"{path}:{dec.lineno}: router `{name}` is not created in an enclosing scope")
                        found.append((dec.lineno, dec.func.attr.upper(), prefixes[name] + _const_str(dec.args[0]), name))
                visit(node, prefixes)
            elif isinstance(node, (ast.ClassDef, ast.If, ast.With, ast.Try)):
                visit(node, prefixes)

    visit(tree, {})
    return sorted(found)


def collect(source: Source) -> dict[str, list[str]]:
    files = source.files
    items: dict[str, list[str]] = {g: [] for g in GROUPS}
    for f in (p for p in files if p.startswith("gateway/") and p.endswith(".py")):
        for _, method, full, name in endpoints(f, source.read(f)):
            items["EP"].append(f"`{method} {full}` — `{f}` (router `{name}`)")
    for m in re.finditer(r'@kind\("([^"]+)", *"([^"]*)"(.*)', source.read("gateway/tasks.py")):
        extra = m.group(3).strip(" ,)")
        items["TK"].append(f"`{m.group(1)}` — {m.group(2)}{' · ' + extra if extra else ''}")
    items["LN"] = list(LINE_COMMANDS)
    for m in re.finditer(r"path: *'([^']+)'[^}]*?label: *'([^']+)'", source.read("ui/js/routes.js"), re.S):
        items["UI"].append(f"`#{m.group(1)}` — {m.group(2)}")
    items["UI"] += UI_EXTRA
    items["CLI"] = [f"`{f}`" for f in files if f.startswith("scripts/") or f in ("run.sh", "Makefile")]
    items["CLI"] += [f"`python -m {f[:-3].replace('/', '.')}`" for f in files
                     if f.startswith("studio/tools/") and f.endswith(".py") and "__init__" not in f]
    items["CLI"] += [f"`python -m {f[:-3].replace('/', '.')}`" for f in
                     ("gateway/stage_cli.py", "gateway/agent_work.py", "studio/channel.py", "studio/link_check.py",
                      "studio/schemas.py", "studio/platform.py") if f in files]
    items["SC"] = [f"`{f}`" for f in files if f.startswith("schemas/")]
    items["SK"] = [f"`{f}`" for f in files if f.startswith(("skills/", "pipelines/", ".claude/skills/"))]
    items["CF"] = [f"`{m.group(1)}.*`" for m in re.finditer(r"^([a-z_]+):", source.read("config/studio.yaml"), re.M)]
    items["ENV"] = [f"`{m.group(1)}`" for m in re.finditer(r"^([A-Z_]+)=", source.read(".env.example"), re.M)]
    items["DOC"] = [f"`{f}`" for f in files if f.endswith(".md")
                    and f.startswith(("docs/", "library/", "README", "SPEC", "PLAN", "MAP", "AGENTS", "CLAUDE"))]
    for f in (p for p in files if p.startswith("tests/") and p.endswith((".py", ".mjs"))):
        c = len(re.findall(r"^\s*(?:async )?def test_|^test\(|^\s*t\(", source.read(f), re.M))
        items["T"].append(f"`{f}` — {c}")
    return {g: [t.replace("|", "\\|") for t in v] for g, v in items.items()}


def read_rows(text: str) -> list[Row]:
    rows = []
    for line in text.splitlines():
        c = [x.strip() for x in CELL.split(line.strip())[1:-1]]
        m = ROW_ID.fullmatch(c[0]) if len(c) == 4 else None
        if m:
            rows.append(Row(m.group(1), int(m.group(2)), c[1], c[2], c[3]))
    return rows


def merge(old: list[Row], new: dict[str, list[str]]) -> tuple[list[Row], list[Row], list[Row]]:
    """(rows, added, removed): keep old IDs + cells by item text, append new items after the highest ID ever used."""
    by_text = {(r.group, r.item): r for r in old}
    rows, added = [], []
    for group, texts in new.items():
        top = max((r.num for r in old if r.group == group), default=0)
        for text in texts:
            r = by_text.get((group, text))
            if r is None:
                top += 1
                r = Row(group, top, text)
                added.append(r)
            rows.append(r)
    kept = {(r.group, r.item) for r in rows}
    removed = [r for r in old if (r.group, r.item) not in kept]
    return rows, added, removed


def render(rows: list[Row], rev: str) -> str:
    counts = {g: sum(r.group == g for r in rows) for g in GROUPS}
    out = ["# Baseline inventory — AI-film-studio → Duti Entertainment", "",
           "Sinh tự động bằng `make inventory` (`tools/parity/inventory.py`) từ commit nguồn "
           f"`{rev[:7]}` — xem [BASELINE.md](BASELINE.md). Mỗi dòng là 1 hạng mục phải có tương đương ở đích; "
           "cột *Đích* điền khi port, cột *Parity* ✅ khi test parity tương ứng xanh. ID không đổi khi chạy lại.", "",
           "| Nhóm | Số hạng mục |", "|---|---|"] + [f"| {g} | {n} |" for g, n in counts.items()]
    out += ["", f"Tổng: **{sum(counts.values())}** hạng mục."]
    for group, title in GROUPS.items():
        out += ["", f"## {title}", "", "| ID | Hạng mục (nguồn) | Đích (service / module) | Parity |", "|---|---|---|---|"]
        out += [f"| {r.id} | {r.item} | {r.target} | {r.status} |" for r in sorted((r for r in rows if r.group == group),
                                                                                  key=lambda r: r.num)]
    return "\n".join(out) + "\n"


def baseline_rev(doc: Path = BASELINE_DOC) -> str:
    m = re.search(r"Commit baseline \| `([0-9a-f]{40})`", doc.read_text(encoding="utf-8"))
    if not m:
        raise InventoryError(f"no 'Commit baseline' SHA in {doc}")
    return m.group(1)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", type=Path, nargs="+", metavar="[src] out",
                    help="src = git checkout of the source (default: $PORT_SOURCE, else the baseline snapshot in docs/port/)")
    ap.add_argument("--rev", help="source git revision (default: Commit baseline of docs/port/BASELINE.md)")
    ap.add_argument("--allow-removed", action="store_true", help="write even when a done item disappears")
    a = ap.parse_args(argv)
    if len(a.paths) > 2:
        ap.error("at most two paths: [src] out")
    a.src, a.out = (None, a.paths[0]) if len(a.paths) == 1 else a.paths
    try:
        rev = a.rev or baseline_rev()
        old = read_rows(a.out.read_text(encoding="utf-8")) if a.out.exists() else []
        rows, added, removed = merge(old, collect(Source(a.src, rev)))
    except InventoryError as exc:
        print(f"inventory: {exc}", file=sys.stderr)
        return 2
    for r in added:
        print(f"+ {r.id} {r.item}")
    for r in removed:
        print(f"- {r.id} {r.item} [{r.status}]")
    lost = [r for r in removed if r.done()]
    if lost and not a.allow_removed:
        print(f"inventory: {len(lost)} done item(s) would disappear — nothing written (review, then --allow-removed)",
              file=sys.stderr)
        return 1
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(render(rows, rev), encoding="utf-8")
    print(f"inventory: {len(rows)} items @ {rev[:7]} ({len(added)} added, {len(removed)} removed)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
