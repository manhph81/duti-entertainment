"""Load and validate artifacts against schemas/<name>.schema.json.

CLI:
  python -m libs.contracts.schemas --check-all                 # every schema is a valid JSON Schema
  python -m libs.contracts.schemas script projects/0001/script.json
"""

from __future__ import annotations

import argparse
import json
from functools import cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

from libs.platform import PROJECT_ROOT

SCHEMA_DIR = PROJECT_ROOT / "schemas"


class ArtifactInvalid(ValueError):
    pass


def available() -> list[str]:
    return sorted(p.name.removesuffix(".schema.json") for p in SCHEMA_DIR.glob("*.schema.json"))


@cache
def _validator(name: str) -> Draft202012Validator:
    path = SCHEMA_DIR / f"{name}.schema.json"
    if not path.is_file():
        raise KeyError(f"No schema named {name!r}. Known: {', '.join(available())}")
    schema = json.loads(path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def has_schema(name: str) -> bool:
    return (SCHEMA_DIR / f"{name}.schema.json").is_file()


def validate(name: str, data: Any) -> None:
    errors = sorted(_validator(name).iter_errors(data), key=lambda e: list(e.absolute_path))
    if errors:
        lines = [f"  - {'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}" for e in errors]
        raise ArtifactInvalid(f"{name} is invalid:\n" + "\n".join(lines))


def validate_file(name: str, path: Path) -> Any:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    validate(name, data)
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m libs.contracts.schemas")
    parser.add_argument("--check-all", action="store_true", help="validate every schema file")
    parser.add_argument("name", nargs="?")
    parser.add_argument("file", nargs="?", type=Path)
    args = parser.parse_args(argv)

    if args.check_all:
        for name in available():
            _validator(name)
            print(f"ok  {name}")
        return 0
    if not (args.name and args.file):
        parser.error("give --check-all, or NAME FILE")
    try:
        validate_file(args.name, args.file)
    except ArtifactInvalid as exc:
        print(exc)
        return 1
    print(f"ok  {args.file} is a valid {args.name}")
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("schemas", main))
