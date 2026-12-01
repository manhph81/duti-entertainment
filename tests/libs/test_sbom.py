"""SBOM, dependency license checks, and *_FILE secret loading (PLAN G6.2, AGENTS.md rule 12)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import sbom  # noqa: E402
from libs.platform.env import get_secret  # noqa: E402


def test_get_secret_reads_env_then_file_then_dotenv(tmp_path, monkeypatch):
    secret_file = tmp_path / "token"
    secret_file.write_text("from-file\n", encoding="utf-8")
    monkeypatch.delenv("DEMO_SECRET", raising=False)
    monkeypatch.setenv("DEMO_SECRET_FILE", str(secret_file))
    assert get_secret("DEMO_SECRET") == "from-file"

    monkeypatch.setenv("DEMO_SECRET", "from-env")
    assert get_secret("DEMO_SECRET") == "from-env"

    monkeypatch.delenv("DEMO_SECRET", raising=False)
    monkeypatch.setenv("DEMO_SECRET_FILE", str(tmp_path / "missing"))
    assert get_secret("DEMO_SECRET") is None


def test_sbom_and_license_check_pass_on_repo():
    assert sbom.check(ROOT) == []
    doc = sbom.build_sbom(ROOT)
    assert doc["bomFormat"] == "CycloneDX" and doc["specVersion"] == "1.5"
    names = {c["name"] for c in doc["components"]}
    assert {"fastapi", "temporalio", "opentelemetry-sdk", "ui/vendor/tailwindcss-play-3.4.16.js", "VieNeu-TTS-v3-Turbo"} <= names
    assert json.dumps(doc)


def test_license_check_rejects_gpl_or_agpl_and_unknown():
    assert sbom._normalize_license("AGPL-3.0").startswith("DENIED:")
    assert sbom._normalize_license("GNU General Public License v3 (GPLv3)").startswith("DENIED:")
    assert sbom._normalize_license("CC-BY-NC-4.0").startswith("DENIED:")
    assert sbom._normalize_license("Apache Software License") == "Apache-2.0"
    assert sbom._normalize_license("MIT License") == "MIT"


def test_vendor_check_catches_tampered_file(tmp_path):
    (tmp_path / "ui" / "vendor").mkdir(parents=True)
    (tmp_path / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    (tmp_path / "ui" / "vendor" / "README.md").write_text(
        "| File | Nguồn | License | sha384 |\n|---|---|---|---|\n| `lib.js` | https://x | MIT | `badhash` |\n",
        encoding="utf-8",
    )
    (tmp_path / "ui" / "vendor" / "lib.js").write_text("console.log(1);", encoding="utf-8")
    issues = sbom.check(tmp_path)
    assert any("sha384 mismatch" in i for i in issues), issues


def test_npm_license_expressions_of_the_expo_app():
    """apps/app/package-lock.json (ADR-0010 §2, PLAN U0): SPDX OR = one side approved, AND = all; copyleft refused."""
    ok = sbom.npm_license_ok
    assert ok("MIT") and ok("(MIT OR Apache-2.0)") and ok("MIT AND ISC") and ok("CC0-1.0") and ok("BlueOak-1.0.0")
    assert ok("(GPL-2.0 OR MIT)")
    assert not ok("GPL-3.0") and not ok("AGPL-3.0-only") and not ok("MIT AND GPL-2.0") and not ok("SSPL-1.0")
    assert not ok("") and not ok("UNLICENSED") and not ok("CC-BY-NC-4.0")


def test_npm_packages_come_from_the_lock(tmp_path):
    lock = tmp_path / "apps" / "app" / "package-lock.json"
    lock.parent.mkdir(parents=True)
    lock.write_text(json.dumps({"lockfileVersion": 3, "packages": {
        "": {"name": "duti-app", "license": "UNLICENSED"},
        "node_modules/axios": {"version": "1.12.2", "license": "MIT"},
        "node_modules/@tanstack/react-query": {"version": "5.90.2", "license": "MIT"},
        "node_modules/bad": {"version": "1.0.0", "license": "GPL-3.0", "dev": True},
        "node_modules/nolicense": {"version": "0.1.0"},
    }}), encoding="utf-8")
    (tmp_path / "uv.lock").write_text("version = 1\n", encoding="utf-8")          # no python packages here
    pkgs = {p["name"]: p for p in sbom.npm_packages(tmp_path)}
    assert set(pkgs) == {"axios", "@tanstack/react-query", "bad", "nolicense"}     # not the app itself
    issues = [i for i in sbom.check(tmp_path) if i.startswith("npm:")]
    assert issues == ["npm:bad@1.0.0: unapproved license 'GPL-3.0'",
                      "npm:nolicense@0.1.0: unknown license (not in the lock or VERIFIED_NPM_LICENSES)"]
    assert sbom.npm_packages(tmp_path / "none") == []                                # app not installed yet
