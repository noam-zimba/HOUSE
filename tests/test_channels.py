import json

import pytest

from platform_core.channels import ChannelError, ChatHub
from platform_core.events import EventLog

PEOPLE = ["Maya", "Leo", "Dana"]


@pytest.fixture
def hub():
    hub = ChatHub(EventLog(), moderators={"Big Brother"})
    hub.create_channel("public", members=PEOPLE)
    return hub


def test_public_message_seen_by_all(hub):
    hub.post("public", "Maya", "Hi all!")
    for p in PEOPLE:
        assert "[public] Maya: Hi all!" in hub.log.render_for(p)


def test_dm_only_seen_by_the_two(hub):
    ch = hub.dm("Leo", "Maya")
    assert hub.dm("Maya", "Leo") is ch  # same channel either order
    hub.post(ch.name, "Leo", "Between us...")
    assert "[DM with Leo] Leo: Between us..." in hub.log.render_for("Maya")
    assert "[DM with Maya] Leo: Between us..." in hub.log.render_for("Leo")
    assert "Between us" not in hub.log.render_for("Dana")


def test_private_channel_and_moderator(hub):
    hub.create_channel("diary:Leo", members=["Leo"], kind="private")
    hub.post("diary:Leo", "Big Brother", "SECRET MISSION: push art.")  # moderator, not a member
    assert "SECRET MISSION" in hub.log.render_for("Leo")
    assert "SECRET MISSION" not in hub.log.render_for("Maya")
    assert hub.log.render_for("Big Brother") == ""  # moderators only receive where they are members


def test_non_member_cannot_post(hub):
    hub.create_channel("diary:Leo", members=["Leo"], kind="private")
    with pytest.raises(ChannelError):
        hub.post("diary:Leo", "Maya", "let me in")


def test_thought_never_rendered(hub):
    hub.post("public", "Leo", "Art would be nice!", thought="I must hide my mission")
    for p in PEOPLE:
        assert "hide my mission" not in hub.log.render_for(p)
    assert hub.log.events[0].thought == "I must hide my mission"  # but it is logged


def test_evicted_member_keeps_old_but_misses_new(hub):
    hub.post("public", "Maya", "before")
    hub.remove_from_all("Dana")
    hub.post("public", "Maya", "after")
    seen = hub.log.render_for("Dana")
    assert "before" in seen and "after" not in seen


def test_late_joiner_misses_old_messages(hub):
    hub.post("public", "Maya", "old news")
    hub.add_member("public", "Sam")
    hub.post("public", "Maya", "welcome Sam")
    seen = hub.log.render_for("Sam")
    assert "welcome Sam" in seen and "old news" not in seen


def test_shared_timeline_order(hub):
    hub.post("public", "Maya", "one")
    hub.post(hub.dm("Leo", "Maya").name, "Leo", "two")
    hub.post("public", "Dana", "three")
    lines = hub.log.render_for("Maya").splitlines()
    assert [l.split(": ", 1)[1] for l in lines] == ["one", "two", "three"]


def test_unrendered_event_types_are_hidden(hub):
    hub.log.add("probe", actor="Maya", recipients=[], data={"suspect": "Leo", "confidence": 70})
    hub.log.add("vote", actor="Maya", recipients=["Maya"], data={"target": "Dana"})  # no renderer yet
    assert hub.log.render_for("Maya") == ""
    assert len(hub.log.events) == 2  # still logged


def test_meta_and_jsonl(hub, tmp_path):
    hub.post("public", "Maya", "hi", thought="t", day=1, phase="morning")
    path = tmp_path / "events.jsonl"
    hub.log.to_jsonl(path)
    row = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    assert row["type"] == "message" and row["data"] == {"channel": "public", "text": "hi"}
    assert row["recipients"] == sorted(PEOPLE) and row["meta"] == {"day": 1, "phase": "morning"}


def test_duplicate_and_bad_channels(hub):
    with pytest.raises(ChannelError):
        hub.create_channel("public", members=[])
    with pytest.raises(ChannelError):
        hub.post("nope", "Maya", "hi")
    with pytest.raises(ChannelError):
        hub.dm("Maya", "Maya")
