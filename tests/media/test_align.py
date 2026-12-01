import json
import shutil
from pathlib import Path

import pytest

from libs.platform import PROJECT_ROOT
from services.media import align

JOB0001 = PROJECT_ROOT / "tests" / "golden" / "0001"


def test_narration_times_matches_heard_words_and_spreads_numbers():
    narration = "Thức hai mươi tư giờ, não bạn mất mười phần trăm ghi nhớ."
    heard = [{"w": "Thức", "start": 0.10, "end": 0.40}, {"w": "24", "start": 0.40, "end": 1.20},   # number heard as digits
             {"w": "giờ,", "start": 1.20, "end": 1.50}, {"w": "não", "start": 1.70, "end": 1.90},
             {"w": "bạn", "start": 1.90, "end": 2.10}, {"w": "mất", "start": 2.10, "end": 2.40},
             {"w": "10%", "start": 2.40, "end": 3.30}, {"w": "ghi nhớ", "start": 3.30, "end": 3.90}]
    words, matched = align.narration_times(narration, heard, 4.2)
    assert [w["w"] for w in words][:5] == ["thức", "hai", "mươi", "tư", "giờ"]
    assert words[0]["start"] == 0.10 and words[4]["start"] == 1.20                 # matched syllables keep Whisper's time
    assert 0.40 <= words[1]["start"] < words[3]["start"] < 1.20                    # "hai mươi tư" spread inside 0.4–1.2
    assert words[-2]["start"] == 3.30 and words[-1]["start"] == pytest.approx(3.60)  # "ghi nhớ" split in two
    assert 0.5 < matched < 1.0


def test_chunk_starts_maps_digit_subtitles_onto_spoken_words():
    narration = "Thức hai mươi tư giờ, não bạn mất mười phần trăm ghi nhớ."
    words = [{"w": w, "start": i * 0.3, "end": i * 0.3 + 0.3} for i, w in enumerate(align.syllables(narration))]
    chunks = ["Thức 24 giờ,", "não bạn mất 10% ghi nhớ."]
    starts = align.chunk_starts(chunks, narration, words)
    assert starts[0] == 0.0
    assert starts[1] == words[5]["start"]                                           # "não" — the 6th spoken syllable


def _job(tmp_path: Path) -> Path:
    job = tmp_path / "0007"
    shutil.copytree(JOB0001, job, ignore=shutil.ignore_patterns("history", "images", "build", "qa", "*.mp4"))
    return job


@pytest.mark.skipif(not (JOB0001 / "assets" / "voice" / "timings.json").is_file(), reason="needs real job 0001 voice")
def test_align_runs_worker_once_per_changed_voice_and_edit_uses_it(tmp_path: Path, monkeypatch):
    from services.media import edit
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    job = _job(tmp_path)
    script = {s["id"]: s for s in json.loads((job / "script.json").read_text())["sections"]}
    calls = []

    class R:
        def __init__(self, out):
            self.returncode, self.stdout, self.stderr = 0, out, ""

    def fake_worker(cmd, input, **kw):                   # "hears" exactly the narration, 0.2 s per syllable
        req = json.loads(input)
        calls.append([it["id"] for it in req["items"]])
        return R(json.dumps({it["id"]: [{"w": w, "start": i * 0.2, "end": i * 0.2 + 0.2}
                                        for i, w in enumerate(align.syllables(script[it["id"]]["narration"]))]
                             for it in req["items"]}))

    r = align.align("0007", runner=fake_worker)
    assert r["aligned"] and not r["low"] and len(calls) == 1
    assert align.align("0007", runner=fake_worker)["aligned"] == []                # nothing changed → Whisper not called
    assert len(calls) == 1

    e = edit.build("0007")
    assert any("khớp từng từ (Whisper)" in n for n in e["notes"])
    hook = e["voice"][0]
    first_two = [s for s in e["subtitles"] if s["start_s"] < hook["start_s"] + hook["duration_s"]][:2]
    narr = align.syllables(script[hook["section_id"]]["narration"])
    word = next(w for w in align.syllables(first_two[1]["text"]) if w in narr)        # first chunk word that is spoken as is
    assert first_two[1]["start_s"] == pytest.approx(hook["start_s"] + 0.2 * narr.index(word), abs=0.01)   # on the heard syllable

    wav = job / json.loads((job / "assets" / "voice" / "timings.json").read_text())["sections"][0]["file"]
    wav.write_bytes(wav.read_bytes() + b"\0\0")         # voice of section 1 changed (re-voiced / tempo)
    assert "hook" not in align.fresh_words(job) and len(align.align("0007", runner=fake_worker)["aligned"]) == 1


def test_not_ready_without_venv_or_when_switched_off(monkeypatch):
    monkeypatch.setenv("STUDIO_ALIGN", "0")
    assert not align.ready()


def test_whisper_on_cuda_makes_the_edit_step_take_the_gpu(monkeypatch, tmp_path):
    """align.device: cuda → the runner's edit step waits for / holds the GPU (services/orchestrator/gpu.py) like assets and render;
    on cpu (the default) it does not."""
    from services.notify import line_api
    from services.orchestrator.runner import ClaudeResult, Runner
    from services.orchestrator.store import Store
    from services.media import align
    r = Runner(Store(tmp_path / "s.db"), line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True),
               script=lambda a, l: 0)
    monkeypatch.setattr(align, "ready", lambda: True)
    monkeypatch.setattr(align, "cfg", lambda: {"enabled": True, "model": "small", "device": "cpu", "compute_type": "int8",
                                               "language": "vi"})
    assert not r._stage_needs_gpu("0002", "edit")
    monkeypatch.setattr(align, "cfg", lambda: {"enabled": True, "model": "small", "device": "cuda", "compute_type": "float16",
                                               "language": "vi"})
    assert r._stage_needs_gpu("0002", "edit") and r._stage_needs_gpu("0002", "compose")
    monkeypatch.setattr(align, "ready", lambda: False)                     # not installed: estimate, no GPU
    assert not r._stage_needs_gpu("0002", "edit")


@pytest.mark.parametrize("lang,heard", [("en", "en"), (None, "vi")])
def test_whisper_language_follows_the_brief(tmp_path: Path, monkeypatch, lang, heard):
    """ADR-0049: an English video is heard in English (brief.language), a Vietnamese one with config align.language."""
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(align, "cfg", lambda: {"enabled": True, "model": "small", "device": "cpu", "compute_type": "int8", "language": "vi"})
    job = tmp_path / "0009"
    (job / "assets" / "voice").mkdir(parents=True)
    (job / "brief.json").write_text(json.dumps({"topic": "x", **({"language": lang} if lang else {})}), encoding="utf-8")
    (job / "script.json").write_text(json.dumps({"sections": [{"id": "hook", "narration": "It was not his cake"}]}), encoding="utf-8")
    (job / "assets" / "voice" / "hook.wav").write_bytes(b"wav")
    (job / "assets" / "voice" / "timings.json").write_text(json.dumps({"sections": [
        {"section_id": "hook", "file": "assets/voice/hook.wav", "duration_s": 2.0, "hash": "h"}]}), encoding="utf-8")
    seen = []

    class R:
        returncode, stderr = 0, ""
        stdout = json.dumps({"hook": [{"w": w, "start": i * 0.4, "end": i * 0.4 + 0.4} for i, w in enumerate("It was not his cake".split())]})

    def fake_worker(cmd, input, **kw):
        seen.append(json.loads(input)["language"])
        return R()

    align.align("0009", runner=fake_worker)
    assert seen == [heard]
