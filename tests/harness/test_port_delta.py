"""tools/port/delta.py (ADR-0033): a delta of the source between two commits — static files copied through the module
rewrite + STATIC_PATCHES only where this repo still holds the old bytes, deletions only with allow_delete, code and
tests listed with where they go (never written), conflict markers refused. A throwaway git repo plays the source."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "port"))

import delta  # noqa: E402
import layout  # noqa: E402

GIT = ["git", "-c", "user.email=t@t", "-c", "user.name=t", "-c", "commit.gpgsign=false"]


def _commit(repo: Path, files: dict[str, str | None], msg: str) -> str:
    for rel, text in files.items():
        f = repo / rel
        if text is None:
            f.unlink()
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    subprocess.run([*GIT, "add", "-A"], cwd=repo, check=True, capture_output=True)
    subprocess.run([*GIT, "commit", "-q", "-m", msg], cwd=repo, check=True, capture_output=True)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def world(tmp_path):
    src, here = tmp_path / "src", tmp_path / "here"
    src.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=src, check=True)
    old = _commit(src, {
        "scripts/run.sh": "#!/usr/bin/env bash\nuv run python -m studio.tools.beat list\n",
        "config/a.yaml": "k: 1\n",
        "config/b.yaml": "x: 1\n",
        "schemas/gone.schema.json": "{}\n",
        "schemas/kept.schema.json": "{}\n",
        "studio/tools/beat.py": "X = 1\n",
        "tests/test_beat.py": "def test_x():\n    pass\n",
        "AGENTS.md": "# nguồn\n",
    }, "base")
    new = _commit(src, {
        "scripts/run.sh": "#!/usr/bin/env bash\nuv run python -m studio.tools.beat list --model mdx\n",
        "config/a.yaml": "k: 2\n",
        "config/b.yaml": "y: 2\n",
        "schemas/gone.schema.json": None,
        "schemas/kept.schema.json": None,
        "studio/tools/beat.py": "X = 2\n",
        "studio/viseme.py": "V = 1\n",
        "tests/test_viseme.py": "def test_v():\n    pass\n",
        "tests/test_beat.py": "def test_x():\n    assert True\n",
        "AGENTS.md": "# nguồn 2\n",
    }, "delta")
    for rel, data in layout.extract(src, old, ["scripts", "config", "schemas"]).items():   # this repo = the old static files
        (here / rel).parent.mkdir(parents=True, exist_ok=True)
        (here / rel).write_bytes(layout.static_content(rel, data))
    (here / "config" / "a.yaml").write_text("k: 1  # sửa ở đích\n", encoding="utf-8")      # edited here, outside the patches
    (here / "schemas" / "kept.schema.json").write_text('{"đích": true}\n', encoding="utf-8")
    return src, here, old, new


def _items(rep):
    return {i.path: i for i in rep.items}


def test_a_moved_static_file_is_compared_and_written_at_its_new_place(tmp_path, monkeypatch):
    """layout.STATIC_MOVED (ADR-0007): ui/duti_pain.html lives at apps/game/ here — the delta reads and writes it there."""
    src, here = tmp_path / "src", tmp_path / "here"
    src.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=src, check=True)
    monkeypatch.setattr(layout, "STATIC_MOVED", {"ui/game.html": "apps/game/game.html"})
    old = _commit(src, {"ui/game.html": "<p>1</p>\n"}, "base")
    new = _commit(src, {"ui/game.html": "<p>2</p>\n"}, "delta")
    (here / "apps" / "game").mkdir(parents=True)
    (here / "apps" / "game" / "game.html").write_text("<p>1</p>\n", encoding="utf-8")
    rep = delta.plan(src, old, new, root=here)
    it = _items(rep)["ui/game.html"]
    assert (it.action, it.dest) == ("copy", "apps/game/game.html")
    assert delta.apply(rep, src, root=here) == ["ui/game.html"]
    assert (here / "apps" / "game" / "game.html").read_text(encoding="utf-8") == "<p>2</p>\n" and not (here / "ui").exists()


def test_the_report_sorts_every_file(world):
    src, here, old, new = world
    it = _items(delta.plan(src, old, new, root=here))
    assert (it["scripts/run.sh"].kind, it["scripts/run.sh"].action) == ("static", "copy")
    assert it["config/a.yaml"].action == "diverged" and it["config/b.yaml"].action == "copy"
    assert it["schemas/gone.schema.json"].action == "remove" and it["schemas/kept.schema.json"].action == "diverged"
    assert (it["studio/tools/beat.py"].kind, it["studio/tools/beat.py"].dest) == ("code", "services/beat/beat.py")
    assert it["studio/viseme.py"].dest == "services/media/viseme.py"                         # DELTA_TABLE (ADR-0032)
    assert it["tests/test_viseme.py"].dest == "tests/media/test_viseme.py"
    assert it["tests/test_beat.py"].dest == "tests/beat/test_beat.py"
    assert it["AGENTS.md"].kind == "ignored"


def test_apply_writes_only_clean_static_files_and_never_code(world):
    src, here, old, new = world
    rep = delta.plan(src, old, new, root=here)
    done = delta.apply(rep, src, root=here)
    assert sorted(done) == ["config/b.yaml", "scripts/run.sh"]
    assert "python -m services.beat.beat list --model mdx" in (here / "scripts/run.sh").read_text(encoding="utf-8")
    assert (here / "config/a.yaml").read_text(encoding="utf-8") == "k: 1  # sửa ở đích\n"        # diverged: untouched
    assert (here / "schemas/gone.schema.json").is_file()                                     # no --allow-delete
    assert not (here / "services").exists() and not (here / "tests").exists()               # code / tests: never
    assert _items(delta.plan(src, old, new, root=here))["scripts/run.sh"].action == "same"   # a second run: nothing


def test_deletions_need_allow_delete_and_old_bytes(world):
    src, here, old, new = world
    delta.apply(delta.plan(src, old, new, root=here), src, root=here, allow_delete=True)
    assert not (here / "schemas/gone.schema.json").exists()
    assert (here / "schemas/kept.schema.json").is_file()                                     # edited here: kept


def test_a_patch_that_no_longer_applies_is_reported(world, monkeypatch):
    src, here, old, new = world
    monkeypatch.setitem(layout.STATIC_PATCHES, "config/b.yaml", [("x: 1\n", "x: 1  # bản vá\n")])
    (here / "config/b.yaml").write_text("x: 1  # bản vá\n", encoding="utf-8")
    it = _items(delta.plan(src, old, new, root=here))["config/b.yaml"]
    assert it.action == "patch" and "STATIC_PATCHES" in it.note


def test_conflict_markers_block_apply(world, capsys):
    src, here, old, _ = world
    bad = _commit(src, {"config/b.yaml": "<<<<<<< Updated upstream\nx: 1\n=======\nx: 3\n>>>>>>> Stashed changes\n"}, "bad")
    rep = delta.plan(src, old, bad, root=here)
    assert _items(rep)["config/b.yaml"].action == "conflict"
    assert delta.main([str(src), "--from", old, "--to", bad, "--apply"]) == 1                # refused before any write
    assert "Không ghi gì" in capsys.readouterr().out


def test_unknown_commit_is_refused(world, capsys):
    src, _, old, _ = world
    assert delta.main([str(src), "--from", old, "--to", "deadbeef"]) == 2
    assert "không có commit deadbeef" in capsys.readouterr().out


def test_a_delta_patch_waits_for_its_text(monkeypatch):
    """(before, after, 'delta'): skipped on the baseline's bytes, applied once the text is there, twice = error."""
    monkeypatch.setitem(layout.STATIC_PATCHES, 'config/x.yaml', [('path: C:/m\n', 'path: ""\n', 'delta')])
    assert layout.static_content('config/x.yaml', b'k: 1\n') == b'k: 1\n'
    assert layout.static_content('config/x.yaml', b'path: C:/m\n') == b'path: ""\n'
    with pytest.raises(AssertionError):
        layout.static_content('config/x.yaml', b'path: C:/m\npath: C:/m\n')
