"""Model pickers: which models suit which step of the video flow (services/creative/model_fit.py)."""
import pytest

from services.creative.model_fit import STAGE_NEED, classify, fit


@pytest.mark.parametrize("model", ["api:a:gemini-2.5-flash-preview-tts", "api:a:gemini-embedding-001", "api:a:gemini-3-pro-image-preview",
                                   "api:a:lyria-3.5", "api:a:gemini-3.8-live", "api:a:gemini-robotics-er-2-preview", "api:a:whisper-large-v3",
                                   "api:a:rerank-v3.5", "api:a:nano-banana-pro-preview", "api:a:meta-llama/llama-prompt-guard-2-22m",
                                   "api:a:anthropic/claude-opus-5:batch", "api:a:deep-research-preview-04-2026", "api:a:gemini-3.5-transcribe"])
def test_models_that_do_not_write_text_are_dropped(model):
    assert classify(model)["use"] is False


@pytest.mark.parametrize("model,tier", [
    ("api:a:gemini-2.5-pro", "strong"), ("api:a:gemini-3.1-pro-preview", "strong"), ("api:a:google/gemini-4-neon", "strong"),
    ("api:a:gemini-3.5-flash", "medium"), ("api:a:gemini-3.1-flash-lite", "medium"), ("api:a:deepseek/deepseek-v4-flash", "medium"),
    ("api:a:deepseek/deepseek-v4-pro", "strong"), ("api:a:openai/gpt-oss-120b", "strong"), ("api:a:openai/gpt-oss-20b", "medium"),
    ("api:a:anthropic/claude-haiku-5.5", "medium"), ("api:a:command-a-03-2025", "strong"), ("api:a:Qwen/Qwen3-235B-A22B-Instruct-2507", "strong"),
    ("qwen3:4b", "small"), ("qwen3:14b", "medium"), ("api:a:tiny-aya-fire", "small"), ("api:a:command-r7b-12-2024", "small"),
])
def test_tiers(model, tier):
    assert classify(model)["tier"] == tier


def test_fit_per_step():
    pro, flash, small = classify("api:a:gemini-2.5-pro"), classify("api:a:gemini-3.5-flash"), classify("qwen3:4b")
    assert STAGE_NEED["script"] == "strong" and STAGE_NEED["package"] == "fast"
    assert fit(pro, "strong")[0] == "recommended" and fit(flash, "strong")[0] == "ok" and fit(small, "strong")[0] == "avoid"
    assert fit(flash, "fast")[0] == "recommended" and fit(pro, "fast")[0] == "ok"
    for name, why in (("api:a:command-a-translate-08-2025", "dịch"), ("api:a:allam-2-7b", "ngôn ngữ khác"), ("api:a:gemini-omni-1.2-flash", "đa phương tiện")):
        c = classify(name)
        assert c["use"] and fit(c, "fast")[0] == "avoid" and why in fit(c, "fast")[1]
    assert "thử nghiệm" in classify("api:a:gemini-3-flash-preview")["flags"]
    assert "cũ / bị giới hạn" in classify("api:a:gemini-2.5-flash", label="Google Gemini · x · gemini-2.5-flash · deprecated/access limited")["flags"]
