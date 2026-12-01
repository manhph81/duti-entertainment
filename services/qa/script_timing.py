"""Estimate narration timing from Vietnamese syllable counts.

Vietnamese writes one syllable per space-separated token, so a token count is a good
proxy for spoken length. The speaking rate comes from config/studio.yaml
(tts.syllables_per_s, measured with VieNeu in P0). Real timings come later from the
synthesized audio; this is for checking script length before any TTS run.

Since ADR-0018 the functions live in libs (shared kernel libs/common/script_timing.py; the config read in
libs/contracts/studio_config.py) because media, creative, orchestrator and bff use them too; qa still owns the rules.
"""

from __future__ import annotations

from libs.common.script_timing import (_TAG, _WORD, assign_timings, check_length, count_syllables,  # noqa: F401
                                       curiosity_gaps)
from libs.contracts.studio_config import speaking_rate  # noqa: F401
