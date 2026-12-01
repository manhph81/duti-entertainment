"""Estimate narration timing from Vietnamese syllable counts.

Vietnamese writes one syllable per space-separated token, so a token count is a good
proxy for spoken length. The speaking rate comes from config/studio.yaml
(tts.syllables_per_s, measured with VieNeu in P0). Real timings come later from the
synthesized audio; this is for checking script length before any TTS run.

Since ADR-0018 the functions live in libs (shared kernel libs/common/script_timing.py; the config read in
libs/contracts/studio_config.py) because media, creative, orchestrator and bff use them too; qa still owns the rules.
"""

from __future__ import annotations

from libs.common.script_timing import (_TAG, _WORD, LINES_PER_SCENE, SCENE_IN_OUT_S, assign_timings,  # noqa: F401
                                       check_length, count_syllables, curiosity_gaps, is_dialogue, scene_overhead)
from libs.common.script_timing import LINE_EXTRA_S, cartoon_overhead  # noqa: F401  (a cartoon's real length)
from libs.common.script_timing import brief_language, count_units, count_words  # noqa: F401  (English video, ADR-0049)
from libs.contracts.studio_config import speaking_rate  # noqa: F401
