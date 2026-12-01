"""ADR-0053 K5 (2026-12-09): a channel marked "Dành cho trẻ em" — YouTube selfDeclaredMadeForKids true (COPPA, YouTube
policy), seen in the publish box before pressing Đăng, captions never ask for comments. Never from the kind of a video."""
import pytest

from libs.contracts import channels, schemas
from services.publish import draft, preflight, record, run, youtube
from tests.publish.test_publish import _connect_all, env  # noqa: F401 (fixture)

KIDS = {"name": "Bé học vui", "audience": "Bố mẹ có con 3–8 tuổi", "voice": {"tone": "ấm áp, chậm"}, "made_for_kids": True}


@pytest.fixture
def kids_channel(monkeypatch):
    monkeypatch.setattr(channels, "for_job", lambda job: KIDS)


def test_the_flag_is_the_owners_and_off_by_default():
    schemas.validate("channel", KIDS)
    schemas.validate("channel", {k: v for k, v in KIDS.items() if k != "made_for_kids"})
    with pytest.raises(schemas.ArtifactInvalid):
        schemas.validate("channel", {**KIDS, "made_for_kids": "yes"})
    assert channels.made_for_kids(KIDS) and not channels.made_for_kids(None) and not channels.made_for_kids({"name": "x"})


def test_a_channel_not_marked_posts_as_before(env):
    yt = draft.build("0042", "youtube")
    assert not yt.made_for_kids and "made_for_kids" not in yt.as_dict()                  # P-2: the shape as before
    assert youtube.metadata(yt)["status"]["selfDeclaredMadeForKids"] is False


def test_a_channel_for_children_says_so_to_youtube_and_to_the_person(env, kids_channel):
    _connect_all(env)
    yt = draft.build("0042", "youtube")
    assert yt.made_for_kids and yt.as_dict()["made_for_kids"] is True
    assert youtube.metadata(yt)["status"]["selfDeclaredMadeForKids"] is True
    assert not draft.build("0042", "facebook").made_for_kids                            # no such field on Facebook / TikTok
    res = preflight.check("0042", ["youtube"], confirmed=True)
    post = res["posts"]["youtube"]
    assert post["post"]["made_for_kids"] is True
    assert post["requests"][0]["json"]["status"]["selfDeclaredMadeForKids"] is True
    assert any(w.startswith("Dành cho trẻ em: Có") for w in post["warnings"])


def test_the_record_keeps_it_for_a_later_schedule_change(env, kids_channel):
    p = draft.build("0042", "youtube")
    rec = record.add("0042", "youtube", p.release, by="human", caption=p.caption, title=p.title, text=p.text,
                     privacy=p.privacy, ai_label=p.ai_label, made_for_kids=True, state="uploading")
    assert record.load("0042")["posts"][0]["made_for_kids"] is True
    body = youtube._status_body({**rec, "remote_id": "abc"}, "2026-12-20T19:00:00+07:00")
    assert body["status"]["selfDeclaredMadeForKids"] is True                       # videos.update sends the whole status
    assert youtube._status_body({"remote_id": "x"}, None)["status"]["selfDeclaredMadeForKids"] is False


def test_run_records_the_flag_with_the_post(env, kids_channel, monkeypatch):
    seen = {}
    monkeypatch.setattr(run, "_upload", lambda job, rec, p, client, progress: seen.setdefault("rec", rec))
    run._post("0042", "youtube", draft.build("0042", "youtube"), None, "", by="human", again=False, client=None, progress=None)
    assert seen["rec"]["made_for_kids"] is True
