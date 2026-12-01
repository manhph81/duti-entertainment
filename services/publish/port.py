"""PublishPort adapter, in-process (ADR-0018 §2): each method calls the publish function it is named after.

Two exceptions, moved here word for word from the scheduler (AI-film-studio gateway/publish_tick.py) because the
errors are publish's own: refresh_post / retry_thumbnail swallow the errors the tick always ignored and say so
with False / None. Module attributes are looked up at call time, so a test that patches e.g. schedule.to_refresh
still applies.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from services import publish as _pkg
from services.publish import http, oauth, record, run, schedule, series_publish, state, tokens
from services import publish as _publish
from services.publish import connect as _connect
from services.publish import interactive as _interactive
from services.publish import preflight as _preflight
from services.publish import record as _record
from services.publish import run as _run
from services.publish import series_publish as _series_publish
from services.publish import state as _state
from services.publish import tokens as _tokens


class PublishAdapter:
    def parse_platforms(self, value: str | list[str] | None) -> list[str]:
        return _pkg.parse_platforms(value)

    def parse_at(self, value: str | None) -> dt.datetime | None:
        from services.publish import draft
        return draft.parse_at(value)

    def edit_file(self, job: str, edits: dict) -> Path:
        return _pkg.edit_file(job, edits)

    def record_load(self, job: str) -> dict:
        return record.load(job)

    def record_update(self, job: str, post_id: str, **fields) -> dict:
        return record.update(job, post_id, **fields)

    def refresh_post(self, job: str, post_id: str) -> bool:
        try:
            run.refresh(job, post_id)
            return True
        except (http.PublishHTTPError, oauth.OAuthError, OSError):
            return False                                    # asked again in 10 minutes

    def retry_thumbnail(self, job: str, post: dict) -> dict | None:
        try:
            with http.client() as c, tokens.using(record.slot_of(post)):   # the account the video was posted with
                return _pkg.publisher("youtube").retry_thumbnail(job, post, c)
        except (http.PublishHTTPError, oauth.OAuthError, OSError, ValueError):
            return None

    def schedule_due(self, now: dt.datetime | None = None) -> list[tuple[str, dict, dt.timedelta]]:
        return schedule.due(now)

    def schedule_cut(self, now: dt.datetime | None = None) -> list[tuple[str, dict]]:
        return schedule.cut(now)

    def schedule_miss(self, job: str, post: dict, late: dt.timedelta) -> dict:
        return schedule.miss(job, post, late)

    def schedule_to_refresh(self, now: dt.datetime | None = None) -> list[tuple[str, dict, int]]:
        return schedule.to_refresh(now)

    def schedule_thumbnails_due(self, now: dt.datetime | None = None) -> list[tuple[str, dict]]:
        return schedule.thumbnails_due(now)

    def series_settings(self, data: dict) -> dict:
        return series_publish.settings(data)

    def series_on(self, data: dict) -> bool:
        return series_publish.on(data)

    def series_state(self, sid: str) -> dict:
        return series_publish.state(sid)

    def series_save_state(self, sid: str, st: dict) -> dict:
        return series_publish.save_state(sid, st)

    def series_pause(self, sid: str, reason: str) -> dict:
        return series_publish.pause(sid, reason)

    def series_episodes(self, data: dict, st: dict) -> list[dict]:
        return series_publish.episodes(data, st)

    def series_episode_posts(self, job: str | None) -> dict:
        return series_publish.episode_posts(job)

    def series_complete(self, job: str | None, platforms: list[str]) -> bool:
        return series_publish.complete(job, platforms)

    def series_next_episode(self, data: dict, st: dict, now: dt.datetime | None = None) -> dict | None:
        return series_publish.next_episode(data, st, now)

    def series_slot_hours(self, at_iso: str) -> str:
        return series_publish.slot_hours(at_iso)

    def youtube_day(self, now: dt.datetime | None = None) -> str:
        return state.youtube_day(now)

    def connect_account_for(self, job, platform):
        return _connect.account_for(job, platform)

    def connect_finish(self, platform, query):
        return _connect.finish(platform, query)

    def connect_overview(self, slot=None):
        return _connect.overview(slot)

    def connect_redirect_uri(self, platform, port=None):
        return _connect.redirect_uri(platform, port)

    def connect_start(self, platform, slot=None, page_id=None):
        return _connect.start(platform, slot, page_id)

    def preflight_check(self, job, platforms, *, caption=None, privacy=None, edits=None, at=None, again=False, confirmed=False):
        return _preflight.check(job, platforms, caption=caption, privacy=privacy, edits=edits, at=at, again=again, confirmed=confirmed)

    def run_refresh(self, job, post_id, client=None):
        return _run.refresh(job, post_id, client)

    def series_publish_act(self, sid, action, n=None, *, client=None):
        return _series_publish.act(sid, action, n, client=client)

    def series_publish_disable(self, sid):
        return _series_publish.disable(sid)

    def series_publish_enable(self, sid, p, by='human'):
        return _series_publish.enable(sid, p, by)

    def series_publish_view(self, sid, now=None):
        return _series_publish.view(sid, now)

    def state_accounts(self, slot=None):
        return _state.accounts(slot)

    def tokens_token(self, platform, slot=None):
        return _tokens.token(platform, slot)

    def config(self):
        return _publish.config()

    def run_cancel(self, job, post_id, *, client=None):
        return _run.cancel(job, post_id, client=client)

    def run_reschedule(self, job, post_id, at, *, client=None):
        return _run.reschedule(job, post_id, at, client=client)

    def disconnect(self, platform: str, cid: str) -> bool:
        return _interactive.disconnect(platform, cid)

    def youtube_playlists(self, slot: str) -> dict:
        return _interactive.youtube_playlists(slot)

    def cancel_now(self, job: str, post_id: str) -> dict:
        return _interactive.cancel_now(job, post_id)

    def reschedule_now(self, job: str, post_id: str, at: str) -> dict:
        return _interactive.reschedule_now(job, post_id, at)

    def refresh_all(self, job: str, budget_s: float) -> list[str]:
        return _interactive.refresh_all(job, budget_s)
