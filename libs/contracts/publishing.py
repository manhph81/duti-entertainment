"""Publishing vocabulary shared with the orchestrator (ADR-0018): platforms, their labels, the allowed privacy values,
the hand-edit fields of a post request, how late a scheduled TikTok post may still go out.

Moved word for word from services/publish/__init__.py, draft.py, schedule.py (AI-film-studio studio/publish/…),
which re-export these names.
"""

from __future__ import annotations

import datetime as dt

PLATFORMS = ("youtube", "facebook", "tiktok")
LABEL = {"youtube": "YouTube Shorts", "facebook": "Facebook Reels", "tiktok": "TikTok"}
YOUTUBE_PRIVACY = ("private", "unlisted", "public")
# the hand-chosen fields a post request may carry (dialog → task → --edit file → build): text, and YouTube extras
EDIT_FIELDS = ("title", "text", "thumbnail", "playlist_id", "playlist_title", "playlist_new")
TIKTOK_PRIVACY = ("PUBLIC_TO_EVERYONE", "MUTUAL_FOLLOW_FRIENDS", "FOLLOWER_OF_CREATOR", "SELF_ONLY")
LATE_OK = dt.timedelta(hours=1)


# moved from services.publish.run (ADR-0018)
class ScheduleError(ValueError):
    """Cannot cancel / move this post (not scheduled, already public, platform cannot…). Shown as-is."""


# moved from services.publish.series_publish (ADR-0018)
class SeriesPublishError(ValueError):
    """Bad settings / not possible now — shown as-is."""


class PublishError(RuntimeError):
    """Base of the two errors a platform call can end with — services/publish/http.py PublishHTTPError (str() already
    redacted) and services/publish/oauth.py OAuthError. Added for ADR-0018: the bff catches this one name instead of
    importing both; both were RuntimeError before and still are."""


# moved from services.publish.oauth (ADR-0018); base PublishError added
class OAuthError(PublishError):
    """Login did not finish (denied, wrong state, timeout…). Shown as-is."""
