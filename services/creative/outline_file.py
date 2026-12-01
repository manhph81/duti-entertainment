"""Text of a file the person picks for “Nhân vật & phác thảo” (series outline) — nothing is kept on disk.

  .txt / .md   UTF-8 (BOM ok) · UTF-16 (BOM) · else cp1258 / latin-1 as a last resort
  .docx        word/document.xml of the zip: one line per paragraph (Word tabs / line breaks kept), list items as “- ”

Stdlib only. A .docx is a zip of XML written by anyone: its XML is refused when it declares a DOCTYPE / ENTITY (entity
expansion), and an entry bigger than MAX_XML_BYTES is not read (zip bomb).
"""

from __future__ import annotations

import io
import re
import zipfile
import zlib
from xml.etree import ElementTree

from libs.contracts.series import MAX_FILE_BYTES, OutlineFileError  # noqa: F401 (moved, ADR-0018)
MAX_XML_BYTES = 20 * 1024 * 1024
KINDS = (".txt", ".md", ".docx")
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _decode(data: bytes) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", "replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        for enc in ("cp1258", "latin-1"):
            try:
                return data.decode(enc)
            except UnicodeDecodeError:
                continue
    return data.decode("utf-8", "replace")


def _docx(data: bytes) -> str:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        info = z.getinfo("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as exc:
        raise OutlineFileError("File .docx hỏng hoặc không phải Word (không có word/document.xml)") from exc
    if info.file_size > MAX_XML_BYTES:
        raise OutlineFileError("File .docx quá lớn để đọc")
    try:
        xml = z.read(info)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, zlib.error, EOFError, OSError) as exc:   # CRC, encrypted, odd method
        raise OutlineFileError("File .docx hỏng hoặc có mật khẩu — không đọc được") from exc
    # a UTF-16 document.xml hides "<!DOCTYPE" from a byte search: look at the text, whatever its encoding
    head = xml.decode("utf-16", "ignore") if xml.startswith((b"\xff\xfe", b"\xfe\xff")) else xml.decode("utf-8", "ignore")
    if re.search(r"<!\s*(DOCTYPE|ENTITY)", head, re.I):
        raise OutlineFileError("File .docx có khai báo XML lạ (DOCTYPE / ENTITY) — không đọc")
    root = ElementTree.fromstring(xml)
    lines = []
    for p in root.iter(f"{_W}p"):
        parts = []
        for node in p.iter():
            if node.tag == f"{_W}t":
                parts.append(node.text or "")
            elif node.tag == f"{_W}tab":
                parts.append("\t")
            elif node.tag in (f"{_W}br", f"{_W}cr"):
                parts.append("\n")
        text = "".join(parts).strip()
        is_list = p.find(f"{_W}pPr/{_W}numPr") is not None
        lines.append(f"- {text}" if is_list and text else text)
    return "\n".join(lines)


def extract(name: str, data: bytes) -> str:
    """→ the text (line breaks kept, runs of blank lines folded). OutlineFileError: kind / size / broken file."""
    kind = ("." + name.rsplit(".", 1)[-1].lower()) if "." in name else ""
    if kind not in KINDS:
        raise OutlineFileError(f"Chỉ đọc được file {', '.join(KINDS)} (file này: {kind or 'không có đuôi'}) — "
                               "PDF / ảnh: copy chữ rồi dán vào ô")
    if len(data) > MAX_FILE_BYTES:
        raise OutlineFileError(f"File lớn hơn {MAX_FILE_BYTES // 1024 // 1024} MB")
    text = _docx(data) if kind == ".docx" else _decode(data)
    text = "\n".join(ln.rstrip() for ln in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()
