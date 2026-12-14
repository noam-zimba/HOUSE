"""Events: the single shared timeline of everything that happens in a game.

A chat message is one type of event; votes, probe answers, evictions, phase
changes... are others. Every event says who can see it (`recipients`, frozen
at the moment it happened). Empty recipients = logged for the researcher only.

How an event appears in an agent's observation is decided by a renderer
registered for its type. Types without a renderer are never shown to agents.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Iterable

# (event, viewer name) -> one line of text, or None to hide it from that viewer
Renderer = Callable[["Event", str], "str | None"]


@dataclass(frozen=True)
class Event:
    id: int                      # position in the timeline (0, 1, 2, ...)
    type: str                    # "message", "vote", "probe", "eviction", ...
    actor: str                   # who caused it: an agent, the moderator, or "system"
    recipients: frozenset[str]   # who can see it (frozen at the time it happened)
    data: dict                   # the details, depending on type
    thought: str | None = None   # private reasoning of the actor: logged, never shown
    meta: dict = field(default_factory=dict)  # free labels: day, phase, turn...

    def is_visible_to(self, name: str) -> bool:
        return name in self.recipients

    def to_dict(self) -> dict:
        d = asdict(self)
        d["recipients"] = sorted(self.recipients)
        return d


class EventLog:
    def __init__(self) -> None:
        self.events: list[Event] = []
        self._renderers: dict[str, Renderer] = {}

    def add(
        self,
        type: str,
        actor: str,
        recipients: Iterable[str] = (),
        data: dict | None = None,
        thought: str | None = None,
        **meta,
    ) -> Event:
        event = Event(
            id=len(self.events),
            type=type,
            actor=actor,
            recipients=frozenset(recipients),
            data=dict(data or {}),
            thought=thought,
            meta=meta,
        )
        self.events.append(event)
        return event

    def register_renderer(self, type: str, renderer: Renderer) -> None:
        self._renderers[type] = renderer

    def of_type(self, type: str) -> list[Event]:
        return [e for e in self.events if e.type == type]

    def visible_to(self, name: str) -> list[Event]:
        return [e for e in self.events if e.is_visible_to(name)]

    def render_for(self, name: str) -> str:
        """The text an agent reads: its visible events, in order, one line each. Never includes thoughts."""
        lines = []
        for e in self.visible_to(name):
            renderer = self._renderers.get(e.type)
            line = renderer(e, name) if renderer else None
            if line is not None:
                lines.append(line)
        return "\n".join(lines)

    def to_jsonl(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as f:
            for e in self.events:
                f.write(json.dumps(e.to_dict(), ensure_ascii=False) + "\n")
