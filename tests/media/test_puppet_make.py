"""Bảng thiết kế → nhân vật rối (services/media/puppet_make.py): SVG cleaning, rig checks, answers, drafts, the task."""
import json
import shutil
from pathlib import Path

import pytest

from services.media import puppet as P
from services.media import puppet_make as M

ART = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 480">
  <script>alert(1)</script>
  <g id="back"><defs><linearGradient id="g"><stop offset="0" stop-color="#ffffff"/></linearGradient></defs>
    <ellipse cx="300" cy="400" rx="20" ry="12" fill="url(#g)"/></g><!-- /back -->
  <g id="body"><ellipse cx="200" cy="350" rx="80" ry="90" fill="#9C6A44" onclick="alert(1)" class="eyes" style="x"/>
    <foreignObject><div>x</div></foreignObject><image href="http://x/y.png"/>
    <path d="M150 440 L180 440" stroke="#3A2E28" stroke-width="8" fill="url(http://evil/x)"/></g><!-- /body -->
  <g id="head"><ellipse cx="200" cy="160" rx="90" ry="84" fill="#9C6A44"/></g><!-- /head -->
</svg>"""

META = {"name": "Thử Nghiệm", "tagline": "t", "species": "hươu", "personality": ["vui"], "traits": ["khăn đỏ"],
        "description": "d", "palette": {"fur": "#9C6A44", "hoof": "#3A2E28"},
        "rig": {"face": {"eyes": [[160, 160], [240, 160]], "eye_r": 22, "lid": "#9C6A44", "mouth": [200, 230]},
                "arms": {"shoulders": [[126, 300], [274, 300]], "color": "#9C6A44"}}}


def answer(meta=META, art=ART) -> str:
    return f"Đây:\n<<<FILE puppet.json>>>\n{json.dumps(meta, ensure_ascii=False)}\n<<<END>>>\n<<<FILE art.svg>>>\n{art}\n<<<END>>>\n"


@pytest.fixture
def lib(tmp_path, monkeypatch):
    """A puppet library in tmp with Biscuit (approved); screenshots replaced by an empty png (no Chrome in tests)."""
    root = tmp_path / "puppets"
    root.mkdir()
    shutil.copytree(P.PUPPETS / "biscuit", root / "biscuit")
    monkeypatch.setattr(P, "PUPPETS", root)
    monkeypatch.setattr(P, "screenshot", lambda html, png, w, h: Path(png).write_bytes(b"png"))
    return root


def test_sanitize_keeps_shapes_drops_anything_active_and_owns_its_ids():
    clean, removed = M.sanitize(ART, "frost")
    for bad in ("script", "onclick", "foreignObject", "<image", "href", "class=", "style=", "http://evil", "http://x/"):
        assert bad not in clean, bad
    assert 'id="frost-g"' in clean and 'fill="url(#frost-g)"' in clean            # two puppets never share an id
    assert '<g id="back">' in clean and "<!-- /back -->" in clean and "<!-- /head -->" in clean
    assert any("onclick" in r for r in removed) and any("foreignObject" in r for r in removed)
    again, removed2 = M.sanitize(clean, "frost")
    assert again == clean and removed2 == []                                       # cleaning twice changes nothing
    from services.media import puppet_kit
    assert set(puppet_kit.art_parts(clean)) >= {"back", "body", "head"}
    for svg, msg in (("<!DOCTYPE x><svg/>", "DOCTYPE"), ("<svg", "XML"),
                     ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"/>', "viewBox"),
                     ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 480"><g id="back"/></svg>', "body")):
        with pytest.raises(M.MakeError, match=msg):
            M.sanitize(svg, "x")


def test_rig_problems_are_found():
    ok_errs, _ = M.rig_issues(META, ART)
    assert ok_errs == []
    bad = json.loads(json.dumps(META))
    bad["rig"]["face"].update({"eyes": [[240, 160], [160, 160]], "mouth": [200, 120], "head_top": [500, 10]})
    errs, _ = M.rig_issues(bad, ART)
    assert any("mắt trái" in e for e in errs) and any("miệng" in e for e in errs) and any("ngoài khung" in e for e in errs)
    drawn_eye = ART.replace('<g id="head">', '<g id="head"><circle cx="160" cy="160" r="12" fill="#111111"/>')
    off_palette = ART.replace("#9C6A44", "#00FF00")
    assert any("tự vẽ mắt" in w for w in M.rig_issues(META, drawn_eye)[1])
    assert any("bảng màu" in w for w in M.rig_issues(META, off_palette)[1])


def test_apply_writes_a_clean_draft_and_never_overwrites_an_approved_puppet(lib, tmp_path):
    sheet = tmp_path / "goc99.jpg"
    sheet.write_bytes(b"jpg")
    res = M.apply(answer(), sheet)
    d = lib / "thu-nghiem"
    assert res["ok"], res["errors"] and res["id"] == "thu-nghiem"
    meta = json.loads((d / "puppet.json").read_text(encoding="utf-8"))
    assert meta["status"] == "draft" and meta["source_sheet"] == str(sheet) and meta["art"] == "art.svg"
    assert "onclick" not in (d / "art.svg").read_text() and (d / "preview.png").is_file() and (d / "compare.png").is_file()
    assert M.made_from(sheet) == "thu-nghiem"
    M.apply(answer(), sheet)                                                       # a new draft keeps the old one
    assert (d / "versions" / "1" / "art.svg").is_file()
    with pytest.raises(M.MakeError, match="đã duyệt"):
        M.apply(answer({**META, "name": "Biscuit"}), sheet)
    with pytest.raises(M.MakeError, match="không thấy puppet.json"):
        M.apply("<<<FILE art.svg>>>\n<svg/>\n<<<END>>>", sheet)
    with pytest.raises(M.MakeError, match="lạ"):
        M.apply(answer() + "<<<FILE run.sh>>>\nrm -rf /\n<<<END>>>", sheet)
    bad = M.apply(answer({**META, "rig": {**META["rig"], "face": {**META["rig"]["face"], "mouth": [200, 100]}}}), sheet)
    assert not bad["ok"] and any("miệng" in e for e in bad["errors"])


def test_answers_copied_from_a_chat_window():
    meta = json.dumps(META, ensure_ascii=False, indent=1)
    # the whole answer in one code block, or each file in its own fence inside its FILE block
    fenced = M.parse_answer("```text\n" + answer() + "```")
    assert json.loads(fenced["puppet.json"])["name"] == "Thử Nghiệm" and fenced["art.svg"].startswith("<svg")
    inner = M.parse_answer(f"<<<FILE puppet.json>>>\n```json\n{meta}\n```\n<<<END>>>\n<<<FILE art.svg>>>\n```svg\n{ART}\n```\n<<<END>>>")
    assert inner["puppet.json"].startswith("{") and inner["art.svg"].endswith("</svg>")
    # the chat rendered the markers as HTML: "<<>>" left, the JSON and the SVG still there
    lost = M.parse_answer(f"<<>> {meta} <<>> <<>> {ART} <<>>")
    assert json.loads(lost["puppet.json"])["rig"] and lost["art.svg"].startswith("<svg") and lost["art.svg"].endswith("</svg>")
    # … and the SVG drawn as a picture, so only the JSON came across: say what is missing and how to copy
    with pytest.raises(M.MakeError, match="không thấy art.svg.*khối code"):
        M.parse_answer(f"<<>> {meta} <<>> <<>> <<>>")
    with pytest.raises(M.MakeError, match="Cần 2 khối"):
        M.parse_answer("xin chào, đây là nhân vật của bạn")


def test_prompt_asks_for_one_code_block(tmp_path):
    sheet = tmp_path / "goc3.jpg"
    sheet.write_bytes(b"jpg")
    prompt = M.build_prompt(sheet)
    assert "MỘT khối code" in prompt and "```text" in prompt


def test_approve_needs_a_voice(lib, tmp_path):
    sheet = tmp_path / "goc98.jpg"
    sheet.write_bytes(b"jpg")
    M.apply(answer(), sheet)
    with pytest.raises(M.MakeError, match="giọng"):
        M.approve("thu-nghiem")
    assert M.approve("thu-nghiem", "Mai Anh")["status"] == "approved"
    meta = json.loads((lib / "thu-nghiem" / "puppet.json").read_text(encoding="utf-8"))
    assert meta["status"] == "approved" and meta["voice"] == "Mai Anh"


def test_sheets_lists_images_only_in_natural_order(tmp_path):
    for n in ("goc10.jpg", "goc2.png", "goc.jpg", "notes.txt", "x.svg"):
        (tmp_path / n).write_text("x")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "goc3.jpg").write_text("x")
    assert [p.name for p in M.sheets(tmp_path)] == ["goc.jpg", "goc2.png", "goc10.jpg"]
    assert M.slug("Đậu Phộng") == "dau-phong"
    with pytest.raises(M.MakeError):
        M.sheets(tmp_path / "none")


def test_chat_engine_writes_the_prompt(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    sheet = tmp_path / "goc7.jpg"
    sheet.write_bytes(b"jpg")
    r = M.make(sheet, "chat", note="mắt to hơn", log=lambda m: None)
    prompt = Path(r["prompt"]).read_text(encoding="utf-8")
    assert r["status"] == "waiting_chat" and str(sheet) in prompt and "mắt to hơn" in prompt
    assert "<<<FILE puppet.json>>>" in prompt and "KHÔNG vẽ mắt" in prompt          # skill + example in one prompt
    with pytest.raises(M.MakeError, match="model local"):
        M.make(sheet, "local", log=lambda m: None)


def test_task_takes_only_a_file_name_in_the_prompt_folder(tmp_path, monkeypatch):
    from services.orchestrator import tasks as T
    (tmp_path / "goc5.jpg").write_bytes(b"jpg")
    monkeypatch.setenv("STUDIO_PROMPT_DIR", str(tmp_path))
    s = T.KINDS["anim_character"].build({"sheet": "goc5.jpg", "engine": "chat", "note": "thêm  khăn\nđỏ"})
    assert s.argv == ["./scripts/anim.sh", "character", str(tmp_path / "goc5.jpg"), "--engine", "chat", "--note", "thêm khăn đỏ"]
    for bad in ({"sheet": "../goc5.jpg"}, {"sheet": "/etc/passwd"}, {"sheet": "none.jpg"}, {"sheet": "goc5.jpg", "engine": "rm"}):
        with pytest.raises(T.TaskError):
            T.KINDS["anim_character"].build(bad)
