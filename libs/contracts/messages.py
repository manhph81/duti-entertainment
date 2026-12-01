"""Schemas of the commands / events between services (ADR-0020): libs/contracts/messages/<Name>.v<N>.schema.json
(JSON Schema 2020-12, the validator of the artifact schemas) and one example each in messages/examples/.

  validate(msg)                 an event envelope: picks the schema from its "type" + "version"
  validate_as(name, version, d) a command (no envelope) or any message by name
  example(name, version)        the example a consumer's contract test reads

Versions: an optional field added keeps the version; renamed / removed / retyped / newly required → a new file
<Name>.v<N+1>, the old one is never edited (consumers read N and N-1 while Temporal history may hold N-1).
"""

from __future__ import annotations

import json
import re
from functools import cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

DIR = Path(__file__).resolve().parent / "messages"
COMMANDS = ("ApproveStage", "Command", "PublishPost", "RenderJob")       # no envelope; the rest are events
FILE_RE = re.compile(r"^([A-Z][A-Za-z0-9]+)\.v(\d+)\.schema\.json\Z")


class MessageInvalid(ValueError):
    pass


def available() -> list[tuple[str, int]]:
    out = []
    for p in DIR.glob("*.schema.json"):
        m = FILE_RE.match(p.name)
        if m:
            out.append((m.group(1), int(m.group(2))))
    return sorted(out)


@cache
def _validator(name: str, version: int) -> Draft202012Validator:
    path = DIR / f"{name}.v{version}.schema.json"
    if not path.is_file():
        raise KeyError(f"No message schema {name} v{version}. Known: {available()}")
    schema = json.loads(path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def validate_as(name: str, version: int, data: Any) -> None:
    errors = sorted(_validator(name, int(version)).iter_errors(data), key=lambda e: list(e.absolute_path))
    if errors:
        lines = [f"  - {'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}" for e in errors]
        raise MessageInvalid(f"{name} v{version} is invalid:\n" + "\n".join(lines))


def validate(msg: dict) -> None:
    if not isinstance(msg, dict) or "type" not in msg or "version" not in msg:
        raise MessageInvalid("an event needs 'type' and 'version'")
    validate_as(msg["type"], msg["version"], msg)


def example(name: str, version: int) -> Any:
    return json.loads((DIR / "examples" / f"{name}.v{version}.json").read_text(encoding="utf-8"))
