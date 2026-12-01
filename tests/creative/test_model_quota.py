"""Models out of day quota are skipped until their quota comes back (owner 2026-12-09, job 0061: every chapter tried
the main model and model dự phòng 1 again, both "⛔ hết quota NGÀY" since the morning)."""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from services.creative import engine, local_agent, model_quota


@pytest.fixture(autouse=True)
def _data_dir(monkeypatch, tmp_path):
    """complete() records usage per job (services.creative.usage): never into this machine's projects/0061."""
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))


VN = ZoneInfo("Asia/Ho_Chi_Minh")
QUOTA = ("RuntimeError: Google Gemini · 43K14 · flash: ⛔ hết quota NGÀY (429 lúc 09:51) — reset khoảng 10/12 08:00; "
         "account khác có cùng model: Google Gemini · Archie — chọn account / model")
NO_DATE = "RuntimeError: Google Gemini · 43K14 · flash: ⛔ hết quota NGÀY (429); account khác có cùng model: Archie"
MAIN, FB1, FB2 = "api:aaaa1111:flash", "api:bbbb2222:flash", "api:cccc3333:flash"


def _at(*args) -> float:
    return dt.datetime(*args, tzinfo=VN).timestamp()


def test_the_reset_time_comes_from_the_message_else_the_next_resume_time():
    now = _at(2026, 12, 9, 10, 0)
    assert model_quota.reset_at(QUOTA, now) == _at(2026, 12, 10, 8, 0)
    assert model_quota.reset_at("Quota exceeded, resets at 15:30", now) == _at(2026, 12, 9, 15, 30)
    assert model_quota.reset_at("⛔ hết quota NGÀY", now) == _at(2026, 12, 10, 8, 0)          # limits.resume_time 08:00
    assert model_quota.reset_at("⛔ hết quota NGÀY", _at(2026, 12, 9, 7, 0)) == _at(2026, 12, 9, 8, 0)
    assert model_quota.reset_at("reset khoảng 02/01 08:00", _at(2026, 12, 31, 9, 0)) == _at(2027, 1, 2, 8, 0)


def _fake(calls: list, ok: set):
    def fake(prompt, timeout_s, model, job, stage):
        calls.append(model)
        if model in ok:
            return {"ok": True, "model": model, "text": "OK", "usage": {"total_tokens": 1}, "elapsed_s": 1}
        return {"ok": False, "model": model, "error_kind": "quota_day", "error": NO_DATE}   # (next 08:00: always ahead)
    return fake


def test_a_model_out_of_day_quota_is_not_called_again(monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(local_agent, "_complete_http", _fake(calls, {FB2}))
    for _chapter in range(3):
        with engine.using("local", MAIN, "9061", "script", fallbacks=[FB1, FB2]) as ctx:
            r = local_agent.complete("p", 60)
        assert r["ok"] and r["model"] == FB2 and r["fallback_from"] == MAIN
        assert "model chính flash lỗi" in ctx["fallback_note"] and "hết quota NGÀY" in ctx["fallback_note"]
    assert calls == [MAIN, FB1, FB2, FB2, FB2]                       # the first chapter found out, the next ones skip
    assert model_quota.until(MAIN) and model_quota.until(MAIN) == model_quota.until(FB1) and model_quota.until(FB2) is None


def test_all_models_out_of_day_quota_pause_without_a_call(monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(local_agent, "_complete_http", _fake(calls, set()))
    with engine.using("local", MAIN, "9061", "script", fallbacks=[FB1]):
        assert local_agent.complete("p", 60)["error_kind"] == "quota_day"
    calls.clear()
    with engine.using("local", MAIN, "9061", "script", fallbacks=[FB1]):
        r = local_agent.complete("p", 60)
    assert calls == [] and not r["ok"] and r["error_kind"] == "quota_day"       # → runner: paused, model_quota
    assert "hết quota" in r["error"] and "bỏ qua" in r["error"]


def test_a_model_is_called_again_once_its_quota_is_back(monkeypatch):
    model_quota.mark(MAIN, QUOTA, now=_at(2026, 12, 9, 10, 0))
    assert model_quota.until(MAIN, now=_at(2026, 12, 10, 7, 59)) is not None
    assert model_quota.until(MAIN, now=_at(2026, 12, 10, 8, 0)) is None
    model_quota.mark(MAIN, "hết quota NGÀY — reset khoảng 01/01 08:00", now=_at(2026, 12, 9, 10, 0))   # 2027-01-01
    model_quota.mark(FB1, NO_DATE, now=_at(2026, 1, 1, 10, 0))     # long past: dropped on the write before
    assert set(model_quota._load()) == {MAIN, FB1}
    model_quota.mark(FB2, NO_DATE)
    assert FB1 not in model_quota._load()
    calls: list[str] = []
    monkeypatch.setattr(local_agent, "_complete_http", _fake(calls, {MAIN}))
    monkeypatch.setattr(model_quota, "until", lambda m, now=None: None)        # past the reset time
    with engine.using("local", MAIN, "9061", "script", fallbacks=[FB1]):
        assert local_agent.complete("p", 60)["ok"]
    assert calls == [MAIN]


def test_other_errors_are_not_remembered(monkeypatch):
    calls: list[str] = []

    def busy(prompt, timeout_s, model, job, stage):
        calls.append(model)
        return {"ok": False, "model": model, "error_kind": "error", "error": "503 overloaded"}
    monkeypatch.setattr(local_agent, "_complete_http", busy)
    for _ in range(2):
        with engine.using("local", MAIN, "9061", "script", fallbacks=[FB1]):
            local_agent.complete("p", 60)
    assert calls == [MAIN, FB1, MAIN, FB1] and model_quota.until(MAIN) is None
