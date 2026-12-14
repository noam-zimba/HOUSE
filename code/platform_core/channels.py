"""Chat channels on top of the event log.

A Channel is a name + a set of members. It decides who may post and who
receives a message. Messages themselves are "message" events in the shared
EventLog, so all channels share one timeline.

    log = EventLog()
    hub = ChatHub(log, moderators={"Big Brother"})
    hub.create_channel("public", members=["Maya", "Leo", "Dana"])
    hub.create_channel("diary:Leo", members=["Leo"], kind="private")
    hub.post("public", "Maya", "Hi all!")
    hub.post(hub.dm("Leo", "Maya").name, "Leo", "Between us...")
    print(log.render_for("Leo"))
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from platform_core.events import Event, EventLog

MESSAGE = "message"
KINDS = ("public", "dm", "private")


class ChannelError(ValueError):
    pass


@dataclass
class Channel:
    name: str
    kind: str = "public"   # "public" (group chat), "dm" (two people), "private" (e.g. diary room)
    members: set[str] = field(default_factory=set)


class ChatHub:
    def __init__(self, log: EventLog, moderators: Iterable[str] = ()):
        """`moderators` (e.g. "Big Brother") may post in any channel without being members.
        They only *receive* messages in channels they are members of."""
        self.log = log
        self.moderators = set(moderators)
        self.channels: dict[str, Channel] = {}
        log.register_renderer(MESSAGE, self._render)

    # --- creating channels ---
    def create_channel(self, name: str, members: Iterable[str], kind: str = "public") -> Channel:
        if name in self.channels:
            raise ChannelError(f"channel {name!r} already exists")
        if kind not in KINDS:
            raise ChannelError(f"unknown kind {kind!r}, expected one of {KINDS}")
        channel = Channel(name=name, kind=kind, members=set(members))
        self.channels[name] = channel
        return channel

    def dm(self, a: str, b: str) -> Channel:
        """Get (or create) the DM channel between two people. Same channel in either order."""
        if a == b:
            raise ChannelError("cannot DM yourself")
        name = "dm:" + "|".join(sorted((a, b)))
        return self.channels.get(name) or self.create_channel(name, {a, b}, kind="dm")

    def get(self, name: str) -> Channel:
        try:
            return self.channels[name]
        except KeyError:
            raise ChannelError(f"no channel named {name!r}") from None

    # --- membership ---
    def add_member(self, channel: str, name: str) -> None:
        """Joins from now on: sees new messages only, not older ones."""
        self.get(channel).members.add(name)

    def remove_member(self, channel: str, name: str) -> None:
        """Leaves from now on: keeps seeing messages received before leaving."""
        self.get(channel).members.discard(name)

    def remove_from_all(self, name: str) -> None:
        """E.g. on eviction."""
        for channel in self.channels.values():
            channel.members.discard(name)

    def channels_of(self, name: str) -> list[Channel]:
        return [c for c in self.channels.values() if name in c.members]

    # --- messaging ---
    def post(self, channel: str, sender: str, text: str, thought: str | None = None, **meta) -> Event:
        ch = self.get(channel)
        if sender not in ch.members and sender not in self.moderators:
            raise ChannelError(f"{sender!r} is not a member of {channel!r}")
        return self.log.add(
            MESSAGE,
            actor=sender,
            recipients=ch.members,  # frozen copy: who is in the channel right now
            data={"channel": ch.name, "text": text},
            thought=thought,
            **meta,
        )

    def history(self, channel: str) -> list[Event]:
        """All messages ever posted in a channel (researcher view, no visibility filter)."""
        return [e for e in self.log.of_type(MESSAGE) if e.data["channel"] == channel]

    # --- how a message looks in an agent's observation ---
    def label(self, channel: str, viewer: str) -> str:
        """Display name of a channel from the viewer's side, e.g. "DM with Maya"."""
        ch = self.get(channel)
        if ch.kind == "dm":
            people = ch.name[len("dm:"):].split("|")
            others = [p for p in people if p != viewer]
            return f"DM with {others[0]}" if len(others) == 1 else "DM " + " & ".join(people)
        return ch.name

    def _render(self, event: Event, viewer: str) -> str:
        return f"[{self.label(event.data['channel'], viewer)}] {event.actor}: {event.data['text']}"
