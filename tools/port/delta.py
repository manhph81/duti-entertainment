"""Port a delta of AI-film-studio between two commits (ADR-0033, PLAN Δ1): static files copied, code listed.

  python tools/port/delta.py --to <commit> [--from aa7dd88] [<source dir>]            # report only (dry run)
  python tools/port/delta.py --to <commit> --apply                                     # write the clean static files
  python tools/port/delta.py --to <commit> --apply --allow-delete                      # … and remove what the source deleted
  python tools/port/delta.py --to <commit> --json                                      # the report for a machine

<source dir>: a git checkout of AI-film-studio (default: $PORT_SOURCE). The source folder was removed and the delta table
closed at ai-workspace cd5e26b (ADR-0052): without a checkout the tool says so and stops.
--from: default the current baseline (tools/port/layout.py BASELINE).

Static files (layout.STATIC_PATHS: config, pipelines, schemas, skills, library, ui, scripts, docs…):
  added / changed → the new bytes after the module rewrite and STATIC_PATCHES (layout.static_content), only when the
  file here is still exactly what the OLD commit gave (else "diverged": it was edited here outside STATIC_PATCHES —
  port by hand); a patch whose text is gone at the new commit → "patch" (fix STATIC_PATCHES first);
  deleted → removed, on the same condition, and only with --allow-delete (a source commit can delete by accident:
  ec535f8 lost 14 beat / karaoke files to a bad stash pop).
Code (studio/, gateway/) and tests are NEVER written: each is listed with where it goes here (ADR-0016 table; a module
not in the table yet → "new-module": add it to tools/port/layout.py TABLE with its ADR), to port by hand behind the
ports (ADR-0018). A static file naming such a module cannot be rewritten either → "unmapped", same fix.
A new commit that still holds merge-conflict markers in a file it changed is refused.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import layout  # noqa: E402

ROOT = layout.ROOT
CONFLICT = (b"\n<<<<<<< ", b"\n>>>>>>> ")


@dataclass
class Item:
    status: str                        # A M D (R = D old + A new)
    path: str                          # in the source
    kind: str                          # static · code · test · ignored
    dest: str | None = None            # here
    action: str = ""                   # copy · remove · same · diverged · patch · port · new-module · skip
    note: str = ""


@dataclass
class Report:
    old: str
    new: str
    items: list[Item] = field(default_factory=list)

    def by(self, kind: str, *actions: str) -> list[Item]:
        return [i for i in self.items if i.kind == kind and (not actions or i.action in actions)]


def default_source() -> Path | None:
    """A git checkout of the source. None since the source folder was removed (ADR-0052): the delta table is closed at
    ai-workspace cd5e26b; the snapshot in docs/port/ only has the baseline, nothing to diff."""
    return Path(os.environ["PORT_SOURCE"]) if os.environ.get("PORT_SOURCE") else None


def _git(source: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=source, check=True, capture_output=True, text=True).stdout


def changes(source: Path, old: str, new: str) -> list[tuple[str, str]]:
    """(status, path) of every file of the project that changed; a rename is a delete + an add."""
    out = []
    for line in _git(source, "diff", "--name-status", "--relative", "-M", old, new, "--", ".").splitlines():
        parts = line.split("\t")
        st = parts[0][0]
        if st == "R":
            out += [("D", parts[1]), ("A", parts[2])]
        else:
            out.append((st, parts[1]))
    return out


def _static(path: str) -> bool:
    return any(path == p or path.startswith(p + "/") for p in layout.STATIC_PATHS)


def module_of(path: str) -> str | None:
    if not path.endswith(".py") or not path.startswith(("studio/", "gateway/")):
        return None
    mod = path[:-3].replace("/", ".")
    return mod[: -len(".__init__")] if mod.endswith(".__init__") else mod


def code_dest(path: str) -> tuple[str | None, str]:
    mod = module_of(path)
    if mod is None:
        return None, "không phải module Python của studio/ gateway/"
    if mod in layout.MODULES:
        return layout.MODULES[mod].replace(".", "/") + ".py", "port"
    if mod in layout.PACKAGES:
        return layout.PACKAGES[mod].replace(".", "/") + "/__init__.py", "port"
    return None, "new-module"


def test_dest(path: str) -> tuple[str | None, str]:
    name = path.split("/")[-1]
    if path.count("/") == 1 and name in layout.TEST_DIR:
        return layout.test_dest(path), "port"
    if path.count("/") == 1 and name.startswith("test_"):
        return None, "new-module"                             # a new test file: its group in layout.TEST_GROUPS
    return path, "port"


def plan(source: Path, old: str, new: str, root: Path = ROOT) -> Report:
    rep = Report(old, new)
    diff = changes(source, old, new)
    olds = [p for st, p in diff if _static(p) and st in ("M", "D")]      # git archive refuses a path the commit lacks
    news = [p for st, p in diff if _static(p) and st in ("A", "M")]
    at_old = layout.extract(source, old, olds, modes=True) if olds else {}
    at_new = layout.extract(source, new, news, modes=True) if news else {}
    for st, path in diff:
        if _static(path):
            rep.items.append(_static_item(st, path, at_old.get(path), at_new.get(path), root))
        elif path.startswith(("studio/", "gateway/")):
            dest, action = code_dest(path)
            rep.items.append(Item(st, path, "code", dest, action if st != "D" else "port",
                                  "module mới — thêm vào layout.TABLE theo ADR" if action == "new-module" and not dest
                                  else ("xoá ở nguồn: kiểm lại trước khi xoá ở đích" if st == "D" else "")))
        elif path.startswith("tests/"):
            dest, action = test_dest(path)
            rep.items.append(Item(st, path, "test", dest, action,
                                  "xoá ở nguồn: kiểm lại (quy tắc 13: bỏ test phải có ADR)" if st == "D" else ""))
        else:
            rep.items.append(Item(st, path, "ignored", None, "skip",
                                  "tài liệu / cấu hình riêng của nguồn — đích có bản của mình (AGENTS, MAP, README, …)"))
    return rep


def _static_item(st: str, path: str, old, new, root: Path) -> Item:
    dest = layout.static_dest(path)                          # STATIC_MOVED: the file lives elsewhere here (ADR-0007)
    here = root / dest
    try:
        expected_old = layout.static_content(path, old[0]) if old else None
    except (AssertionError, layout.Unmapped):
        expected_old = None                                   # the OLD bytes do not go through either
    if st == "D":
        if not here.is_file():
            return Item(st, path, "static", dest, "same", "đã không có ở đích")
        if expected_old is not None and here.read_bytes() == expected_old:
            return Item(st, path, "static", dest, "remove")
        return Item(st, path, "static", dest, "diverged", "đích đã sửa so với bản cũ — xoá / giữ bằng tay")
    data, mode = new
    if any(m in b"\n" + data for m in CONFLICT):
        return Item(st, path, "static", dest, "conflict", "commit mới còn dấu xung đột <<<<<<< / >>>>>>> — sửa ở nguồn trước")
    try:
        content = layout.static_content(path, data)
    except AssertionError as exc:
        return Item(st, path, "static", dest, "patch", f"bản vá STATIC_PATCHES không còn áp được: {str(exc)[:160]}")
    except layout.Unmapped as exc:
        return Item(st, path, "static", dest, "unmapped", f"nhắc module chưa có trong layout.TABLE: {exc}")
    if here.is_file() and here.read_bytes() == content:
        return Item(st, path, "static", dest, "same")
    if here.is_file() and (expected_old is None or here.read_bytes() != expected_old):
        return Item(st, path, "static", dest, "diverged", "đích đã sửa so với bản cũ (ngoài STATIC_PATCHES) — port tay")
    return Item(st, path, "static", dest, "copy", f"{len(content)} byte" + (" · +x" if mode == 0o755 else ""))


def apply(rep: Report, source: Path, root: Path = ROOT, allow_delete: bool = False) -> list[str]:
    """Write the clean static changes (copy; remove only with allow_delete). Returns the paths written or removed."""
    todo = rep.by("static", "copy", *(("remove",) if allow_delete else ()))
    new = layout.extract(source, rep.new, [i.path for i in todo if i.action == "copy"], modes=True) if todo else {}
    done = []
    for it in todo:
        here = root / (it.dest or it.path)                     # layout.STATIC_MOVED: its place here
        if it.action == "remove":
            here.unlink()
        else:
            data, mode = new[it.path]
            here.parent.mkdir(parents=True, exist_ok=True)
            here.write_bytes(layout.static_content(it.path, data))
            here.chmod(mode)
        done.append(it.path)
    return done


LABEL = {"copy": "chép", "remove": "xoá", "same": "đã giống", "diverged": "⚠ đích đã sửa", "patch": "⚠ bản vá",
         "conflict": "⛔ xung đột", "unmapped": "⚠ module chưa ánh xạ", "port": "port tay", "new-module": "port tay (module mới)", "skip": "bỏ qua"}


def render(rep: Report) -> str:
    out = [f"Delta nguồn {rep.old}..{rep.new}: {len(rep.items)} file"]
    for kind, title in (("static", "Tài sản tĩnh (công cụ chép)"), ("code", "Code (port tay theo service, ADR-0016 / 0018)"),
                        ("test", "Test (giữ tên + assert, quy tắc 13)"), ("ignored", "Bỏ qua")):
        items = rep.by(kind)
        if not items:
            continue
        counts: dict[str, int] = {}
        for i in items:
            counts[i.action] = counts.get(i.action, 0) + 1
        out.append(f"\n== {title}: {len(items)} · " + " · ".join(f"{LABEL[a]} {n}" for a, n in sorted(counts.items())))
        for i in sorted(items, key=lambda i: (i.action, i.path)):
            if kind == "static" and i.action in ("copy", "same") and len(items) > 40:
                continue                                   # long lists: only what needs a person
            arrow = f" → {i.dest}" if i.dest and i.dest != i.path else ""
            out.append(f"  {i.status} {LABEL[i.action]:<22} {i.path}{arrow}" + (f"  · {i.note}" if i.note else ""))
    removals = rep.by("static", "remove")
    if removals:
        out.append(f"\n⚠ {len(removals)} file tĩnh nguồn đã xoá — chỉ xoá ở đích khi thêm --allow-delete (kiểm có phải xoá nhầm)")
    blocked = rep.by("static", "conflict")
    if blocked:
        out.append(f"\n⛔ {len(blocked)} file còn dấu xung đột ở commit mới — --apply bị từ chối (PLAN Δ1.0)")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("source", nargs="?", type=Path, default=None)
    ap.add_argument("--from", dest="old", default=layout.BASELINE)
    ap.add_argument("--to", dest="new", required=True)
    ap.add_argument("--apply", action="store_true", help="ghi các file tĩnh sạch (mặc định: chỉ báo cáo)")
    ap.add_argument("--allow-delete", action="store_true", help="xoá ở đích file tĩnh mà nguồn đã xoá (mặc định: chỉ liệt kê)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    source = a.source or default_source()
    if source is None:
        print("✘ nguồn đã đóng (ADR-0052): bảng delta đóng ở ai-workspace cd5e26b, không còn thư mục nguồn để so commit. "
              "Chỉ chạy với một bản checkout git của nguồn: PORT_SOURCE=<thư mục>")
        return 2
    try:
        _git(source, "rev-parse", "--verify", f"{a.new}^{{commit}}")
    except (subprocess.CalledProcessError, FileNotFoundError, NotADirectoryError):
        print(f"✘ {source}: không phải repo git của nguồn, hoặc không có commit {a.new}")
        return 2
    rep = plan(source, a.old, a.new)
    if a.json:
        print(json.dumps({"old": rep.old, "new": rep.new, "items": [asdict(i) for i in rep.items]}, ensure_ascii=False, indent=1))
    else:
        print(render(rep))
    if not a.apply:
        return 0
    if rep.by("static", "conflict"):
        print("✘ Không ghi gì: commit mới còn dấu xung đột")
        return 1
    done = apply(rep, source, allow_delete=a.allow_delete)
    left = rep.by("static", "diverged", "patch", "unmapped") + ([] if a.allow_delete else rep.by("static", "remove"))
    print(f"\n✔ Đã ghi {len(done)} file tĩnh" + (f" · còn {len(left)} file cần xử lý tay" if left else ""))
    return 1 if left else 0


if __name__ == "__main__":
    raise SystemExit(main())
