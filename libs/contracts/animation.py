"""Read side of the 2D puppet cartoons (ADR-0018, ADR-0032): the errors other services catch and the backgrounds
they list. The puppets themselves (load / build / render) are media's: services/media/puppet.py re-exports these names;
other services ask media through ports.media().puppet_load. Errors live here so an RPC brings them back as the same
class (libs/common/rpc.py).
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from libs.platform import PROJECT_ROOT, capabilities, local_config
from libs.platform.platform import local_path

BACKGROUNDS = PROJECT_ROOT / "library" / "animation" / "backgrounds"
MAPS = PROJECT_ROOT / "library" / "animation" / "maps"   # the "map" background (ADR-0053 K3, services/media/maps.py)
MAP_VIEWS = ("vn", "world")
ENGINES = ("chat", "claude")                            # puppet_make engines (services/media/puppet_make.py)
CLAUDE_CAP = "ai.claude_cli"                             # engine claude = `claude -p` on the machine (ADR-0011)


class AnimError(ValueError):
    """Bad animation.json / puppet — shown as is."""


class JobError(Exception):
    """A cartoon job step cannot run (services/media/anim_job.py)."""


class EditError(ValueError):
    """A line edit of the tab Hoạt hình is refused (services/media/anim_edit.py)."""


class MakeError(Exception):
    """A design sheet cannot become a puppet (services/media/puppet_make.py)."""


def prompt_dir_setting() -> tuple[str, str | None]:
    """(where it comes from, the raw value): "env" = STUDIO_PROMPT_DIR in .env · "local" = chosen in the app
    (config/studio.local.yaml, ADR-0035) · "config" = config/studio.yaml · "none". Read fresh on every call."""
    raw = os.environ.get("STUDIO_PROMPT_DIR")
    if raw:
        return "env", raw
    raw = local_config.get("anim", "prompt_dir")
    if raw:
        return "local", raw
    import yaml
    cfg = yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")) or {}
    raw = (cfg.get("anim") or {}).get("prompt_dir") or ""
    return ("config", raw) if raw else ("none", None)


def prompt_dir() -> Path | None:
    """The PROMPT folder: $STUDIO_PROMPT_DIR > the app's choice (studio.local.yaml) > config anim.prompt_dir
    (Windows paths work on WSL)."""
    raw = prompt_dir_setting()[1]
    return local_path(raw) if raw else None


def default_engine() -> str:
    """claude when run.sh found Claude Code logged in AND the profile allows it (capability ai.claude_cli), else chat."""
    return ("claude" if os.environ.get("STUDIO_CREATIVE_MODE") == "claude" and capabilities.enabled(CLAUDE_CAP)
            and shutil.which("claude") else "chat")
