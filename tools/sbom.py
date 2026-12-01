"""SBOM generator and dependency/asset license checker (PLAN G6.2, AGENTS.md rule 2).

Verifies:
  1. Every Python package pinned in `uv.lock` has an approved commercial-friendly license (no GPL / AGPL / NC).
  2. Every third-party JS file in `ui/vendor/` is documented in `ui/vendor/README.md` with an approved license and
     matching SHA-384 digest.
  3. Declared AI model weights / media tools carry commercial-permitted licenses (no non-commercial / AGPL weights).

Usage:
  uv run python tools/sbom.py                 # check licenses + vendor integrity (exit 1 on violation)
  uv run python tools/sbom.py --sbom [PATH]   # print or write CycloneDX 1.5 JSON SBOM
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import importlib.metadata
import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

APPROVED_LICENSES = {
    "MIT",
    "ISC",
    "BSD",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "Apache-2.0",
    "MPL-2.0",
    "PSF-2.0",
    "HPND",
    "MIT-CMU",
    "0BSD",
    "Unlicense",
}

DENIED_PATTERNS = (
    re.compile(r"\bA?GPL\b", re.I),
    re.compile(r"GNU General Public", re.I),
    re.compile(r"Affero", re.I),
    re.compile(r"NonCommercial|CC-BY-NC", re.I),
    re.compile(r"\bSSPL\b", re.I),
)

# Verified licenses for pinned dependencies in uv.lock (fallback when wheel metadata is absent or terse).
VERIFIED_PYTHON_LICENSES: dict[str, str] = {
    "annotated-doc": "MIT",
    "annotated-types": "MIT",
    "anyio": "MIT",
    "attrs": "MIT",
    "certifi": "MPL-2.0",
    "click": "BSD-3-Clause",
    "colorama": "BSD-3-Clause",
    "fastapi": "MIT",
    "grimp": "BSD-2-Clause",
    "h11": "MIT",
    "httpcore": "BSD-3-Clause",
    "httpx": "BSD-3-Clause",
    "idna": "BSD-3-Clause",
    "import-linter": "BSD-2-Clause",
    "iniconfig": "MIT",
    "jsonschema": "MIT",
    "jsonschema-specifications": "MIT",
    "markdown-it-py": "MIT",
    "mdurl": "MIT",
    "nexus-rpc": "MIT",
    "opentelemetry-api": "Apache-2.0",
    "opentelemetry-sdk": "Apache-2.0",
    "opentelemetry-semantic-conventions": "Apache-2.0",
    "packaging": "Apache-2.0",
    "pillow": "MIT-CMU",
    "pluggy": "MIT",
    "protobuf": "BSD-3-Clause",
    "pydantic": "MIT",
    "pydantic-core": "MIT",
    "pygments": "BSD-2-Clause",
    "pytest": "MIT",
    "pyyaml": "MIT",
    "referencing": "MIT",
    "rich": "MIT",
    "rpds-py": "MIT",
    "starlette": "BSD-3-Clause",
    "temporalio": "MIT",
    "types-protobuf": "Apache-2.0",
    "typing-extensions": "PSF-2.0",
    "typing-inspection": "MIT",
    "uvicorn": "BSD-3-Clause",
}

# Declared external AI model weights / runtimes (docs/STUDIO-GUIDE.md §7): all must allow commercial use.
AI_WEIGHTS_POLICY: list[dict[str, str]] = [
    {"name": "VieNeu-TTS-v3-Turbo", "role": "Vietnamese TTS", "license": "Apache-2.0", "commercial": "yes"},
    {"name": "ZeroTTS", "role": "Fallback TTS", "license": "Apache-2.0", "commercial": "yes"},
    {"name": "Z-Image-Turbo (mflux)", "role": "Image generation", "license": "Apache-2.0", "commercial": "yes"},
    {"name": "ACE-Step-1.5", "role": "Music generation", "license": "Apache-2.0", "commercial": "yes"},
    {"name": "faster-whisper", "role": "Speech alignment", "license": "MIT", "commercial": "yes"},
    {"name": "Demucs", "role": "Audio stem separation", "license": "MIT", "commercial": "yes"},
]


def _normalize_license(raw: str) -> str:
    text = (raw or "").strip()
    if not text or text.upper() == "UNKNOWN":
        return ""
    for pat in DENIED_PATTERNS:
        if pat.search(text):
            return f"DENIED:{text}"
    low = text.lower()
    if "mit-cmu" in low or "historical permission notice" in low or "hpnd" in low:
        return "MIT-CMU"
    if "apache" in low:
        return "Apache-2.0"
    if "bsd-3" in low or "3-clause" in low or "new bsd" in low:
        return "BSD-3-Clause"
    if "bsd-2" in low or "2-clause" in low or "simplified bsd" in low:
        return "BSD-2-Clause"
    if "bsd" in low:
        return "BSD"
    if "mpl-2.0" in low or "mozilla public license 2.0" in low:
        return "MPL-2.0"
    if "python software foundation" in low or "psf" in low:
        return "PSF-2.0"
    if "isc" in low:
        return "ISC"
    if "mit" in low:
        return "MIT"
    return text


def _metadata_license(pkg: str) -> str:
    try:
        meta = importlib.metadata.metadata(pkg)
    except importlib.metadata.PackageNotFoundError:
        return ""
    for header in ("License-Expression", "License"):
        val = meta.get(header)
        if val and "\n" not in val and len(val) < 120:
            norm = _normalize_license(val)
            if norm:
                return norm
    for cls in meta.get_all("Classifier") or []:
        if cls.startswith("License :: "):
            norm = _normalize_license(cls.rsplit("::", 1)[-1])
            if norm:
                return norm
    return ""


def lock_packages(root: Path = ROOT) -> list[dict[str, str]]:
    data = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
    pkgs = []
    for p in data.get("package", []):
        name = p.get("name", "")
        if not name or name == "duti-entertainment":
            continue
        lic = _metadata_license(name) or VERIFIED_PYTHON_LICENSES.get(name, "")
        pkgs.append({"name": name, "version": p.get("version", ""), "license": lic})
    return pkgs


def vendor_assets(root: Path = ROOT) -> tuple[list[dict[str, str]], list[str]]:
    readme = root / "ui" / "vendor" / "README.md"
    vendor_dir = root / "ui" / "vendor"
    errors: list[str] = []
    documented: dict[str, tuple[str, str]] = {}
    if readme.is_file():
        for line in readme.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\|\s*`([^`]+)`\s*\|\s*[^|]+\|\s*([^|]+)\|\s*`([^`]+)`\s*\|", line)
            if m:
                fname, lic_raw, digest = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
                lic = _normalize_license(lic_raw.split("(")[0].strip())
                documented[fname] = (lic, digest)

    assets: list[dict[str, str]] = []
    if vendor_dir.is_dir():
        for f in sorted(vendor_dir.iterdir()):
            if not f.is_file() or f.name == "README.md":
                continue
            actual_sha384 = base64.b64encode(hashlib.sha384(f.read_bytes()).digest()).decode("ascii")
            info = documented.get(f.name)
            if not info:
                errors.append(f"ui/vendor/{f.name}: missing from ui/vendor/README.md")
                assets.append({"name": f.name, "license": "", "sha384": actual_sha384})
                continue
            lic, expected_sha384 = info
            if actual_sha384 != expected_sha384:
                errors.append(f"ui/vendor/{f.name}: sha384 mismatch")
            assets.append({"name": f.name, "license": lic, "sha384": actual_sha384})
    return assets, errors


def check(root: Path = ROOT) -> list[str]:
    issues: list[str] = []
    for p in lock_packages(root):
        lic = p["license"]
        if not lic:
            issues.append(f"python:{p['name']}=={p['version']}: unknown license (not in metadata or VERIFIED_PYTHON_LICENSES)")
        elif lic.startswith("DENIED:") or lic not in APPROVED_LICENSES:
            issues.append(f"python:{p['name']}=={p['version']}: unapproved license {lic!r}")

    assets, vendor_errors = vendor_assets(root)
    issues.extend(vendor_errors)
    for a in assets:
        if a["license"] and a["license"] not in APPROVED_LICENSES:
            issues.append(f"ui/vendor/{a['name']}: unapproved license {a['license']!r}")

    for w in AI_WEIGHTS_POLICY:
        lic = _normalize_license(w["license"])
        if w.get("commercial") != "yes" or lic not in APPROVED_LICENSES:
            issues.append(f"model:{w['name']}: unapproved commercial/license policy ({w['license']})")
    return issues


def build_sbom(root: Path = ROOT) -> dict:
    pkgs = lock_packages(root)
    assets, _ = vendor_assets(root)
    components = []
    for p in pkgs:
        components.append({
            "type": "library",
            "name": p["name"],
            "version": p["version"],
            "purl": f"pkg:pypi/{p['name']}@{p['version']}",
            "licenses": [{"license": {"id": p["license"]}}] if p["license"] else [],
        })
    for a in assets:
        components.append({
            "type": "file",
            "name": f"ui/vendor/{a['name']}",
            "hashes": [{"alg": "SHA-384", "content": a["sha384"]}],
            "licenses": [{"license": {"id": a["license"]}}] if a["license"] else [],
        })
    for w in AI_WEIGHTS_POLICY:
        components.append({
            "type": "machine-learning-model",
            "name": w["name"],
            "description": w["role"],
            "licenses": [{"license": {"id": w["license"]}}],
        })
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {
            "timestamp": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "component": {"type": "application", "name": "duti-entertainment", "version": "0.0.1"},
        },
        "components": components,
    }


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--sbom" in args:
        idx = args.index("--sbom")
        doc = json.dumps(build_sbom(), ensure_ascii=False, indent=2) + "\n"
        if idx + 1 < len(args) and not args[idx + 1].startswith("-"):
            out = Path(args[idx + 1])
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(doc, encoding="utf-8")
            print(f"SBOM written: {out} ({len(json.loads(doc)['components'])} components)")
        else:
            print(doc, end="")
        return 0

    issues = check()
    for iss in issues:
        print(f"✘ {iss}")
    pkgs = lock_packages()
    assets, _ = vendor_assets()
    print(f"license check: {len(pkgs)} python + {len(assets)} vendor + {len(AI_WEIGHTS_POLICY)} weights — {len(issues)} issue(s)")
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
