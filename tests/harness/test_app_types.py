"""Types of the Expo app generated from the contracts (ADR-0010 §1, ADR-0034, PLAN U0): tools/app_types.py."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import app_types  # noqa: E402


def test_json_schema_maps_to_typescript():
    g = app_types.Gen(lambda d: "Root" + app_types.pascal(d))
    s = {
        "type": "object", "required": ["id", "kind"], "additionalProperties": False,
        "properties": {
            "id": {"type": "string", "description": "job id */ trick"},
            "kind": {"enum": ["a", "b"]},
            "n": {"type": ["integer", "null"]},
            "tags": {"type": "array", "items": {"type": "string"}},
            "mix": {"type": "array", "items": {"type": ["string", "number"]}},
            "ref": {"$ref": "#/$defs/part"},
            "map": {"type": "object", "additionalProperties": {"type": "number"}},
            "v": {"const": 1},
            "opt": {"anyOf": [{"type": "string"}, {"type": "null"}]},
            "odd-key": {"type": "boolean"},
        },
    }
    g.declare("Root", s, "the root")
    out = g.out["Root"]
    assert out.startswith("/** the root */\nexport interface Root {")
    for line in ('  /** job id * / trick */\n  id: string;', "  kind: \"a\" | \"b\";", "  n?: number | null;",
                 "  tags?: string[];", "  mix?: (string | number)[];", "  ref?: RootPart;",
                 "  map?: Record<string, number>;", "  v?: 1;", "  opt?: string | null;", '  "odd-key"?: boolean;'):
        assert line in out, line
    assert "[key: string]" not in out                     # additionalProperties false → closed


def test_validation_only_keywords_do_not_change_the_shape():
    g = app_types.Gen(str)
    s = {"type": "object", "properties": {"a": {"type": "string"}}, "anyOf": [{"required": ["a"]}],
         "if": {"required": ["a"]}, "else": {"properties": {"a": {"minLength": 3}}}}
    g.declare("T", s)
    assert g.out["T"] == "export interface T {\n  a?: string;\n}\n"     # no additionalProperties: the listed keys
    g.declare("U", {"type": "object", "properties": {"a": {"type": "string"}}, "additionalProperties": True})
    assert g.out["U"] == "export interface U {\n  a?: string;\n  [key: string]: unknown;\n}\n"


def test_generated_file_is_up_to_date():
    """`make app-types` after a contract / request body changes (make check runs --check too)."""
    assert app_types.OUT.read_text(encoding="utf-8") == app_types.render()


def test_every_section_has_its_types():
    text = app_types.OUT.read_text(encoding="utf-8")
    for name in ("export interface Brief ", "export interface ScenePlan ", "export interface CommandV1 ",
                 "export interface NewJobBody ", "export interface JobActionBody ", "export interface AnimLinesBody "):
        assert name in text, name
