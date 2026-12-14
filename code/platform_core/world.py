"""World: the running session. The ONLY place that calls the agents' LLMs.

Holds the agents and their minds, the shared EventLog + ChatHub, a seeded
random generator, the clock (day / phase / tick) and a free `state` dict for
game data. Every event and every LLM call is labelled with the clock.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Callable, Iterable

from pydantic import BaseModel

from agents.generic_agent import AgentParseError, LLMAgent
from agents.mind import Mind
from platform_core.channels import ChatHub
from platform_core.context import ContextConfig, build_context
from platform_core.events import Event, EventLog
from platform_core.schemas import TurnOutput


@dataclass
class Clock:
    day: int = 0
    phase: str = "setup"
    tick: int = 0

    def meta(self) -> dict:
        return {"day": self.day, "phase": self.phase, "tick": self.tick}


class World:
    def __init__(
        self,
        agents: dict[str, LLMAgent],
        *,
        rng: random.Random | None = None,
        moderator: str = "Big Brother",
        context: ContextConfig | None = None,
        total_days: int = 1,
        status_fn: Callable[["World", str], str] | None = None,
    ):
        self.agents = dict(agents)
        self.residents: list[str] = list(self.agents)  # who is still in the game
        self.minds = {n: Mind(n, [o for o in self.residents if o != n]) for n in self.residents}
        self.rng = rng or random.Random(0)
        self.moderator = moderator
        self.context = context or ContextConfig()
        self.total_days = total_days
        self.status_fn = status_fn
        self.log = EventLog()
        self.hub = ChatHub(self.log, moderators={moderator})
        self.clock = Clock()
        self.state: dict = {}
        self.calls: list[dict] = []  # every LLM call (prompt, raw reply, parsed), with clock

    # ------------------------------------------------------------ helpers
    def order(self) -> list[str]:
        """Residents in a seeded random order (a new shuffle every call)."""
        names = list(self.residents)
        self.rng.shuffle(names)
        return names

    def resolve(self, name: str | None, among: Iterable[str] | None = None) -> str | None:
        """Match a name the LLM wrote to a real resident (case/space-insensitive)."""
        if not name:
            return None
        key = name.strip().lower()
        for candidate in among if among is not None else self.residents:
            if candidate.lower() == key:
                return candidate
        return None

    # ------------------------------------------------------------ events without an LLM call
    def announce(self, text: str, channel: str = "public") -> Event:
        return self.hub.post(channel, self.moderator, text, **self.clock.meta())

    def record(self, type: str, actor: str, data: dict, recipients: Iterable[str] = (), thought: str | None = None) -> Event:
        """A non-chat event. Default recipients=() -> researcher-only, never shown to agents."""
        return self.log.add(type, actor, recipients, data, thought, **self.clock.meta())

    def evict(self, name: str) -> None:
        if name not in self.residents:
            return
        self.residents.remove(name)
        self.hub.remove_from_all(name)
        self.record("eviction", self.moderator, {"evicted": name})

    # ------------------------------------------------------------ LLM calls
    def ask(self, name: str, instruction: str, schema: type[BaseModel]) -> BaseModel | None:
        """One LLM call for `name` with the full dynamic context. None if the reply could not be parsed."""
        agent = self.agents[name]
        observation = build_context(self, name)
        try:
            out = agent.act(observation, instruction, schema)
        except AgentParseError as e:
            self.record("error", name, {"error": str(e), "schema": schema.__name__})
            out = None
        self.calls.append({**self.clock.meta(), "schema": schema.__name__, **(agent.last_call or {})})
        return out

    def take_turn(self, name: str, instruction: str) -> TurnOutput | None:
        """The main 'Act' artifact: one action + belief/agenda updates."""
        out = self.ask(name, instruction, TurnOutput)
        if out is None:
            return None
        self._do_action(name, out)
        self._update_mind(name, out)
        return out

    def _do_action(self, name: str, out: TurnOutput) -> None:
        a = out.action
        content = (a.content or "").strip()
        if a.type == "public" and content:
            self.hub.post("public", name, content, thought=out.private_thought, **self.clock.meta())
        elif a.type == "dm" and content:
            to = self.resolve(a.to)
            if to is None or to == name:
                self.record("invalid_action", name, {"action": a.model_dump(), "reason": "unknown DM recipient"},
                            thought=out.private_thought)
                return
            self.hub.post(self.hub.dm(name, to).name, name, content, thought=out.private_thought, **self.clock.meta())
        else:
            self.record("pass", name, {"action": a.model_dump()}, thought=out.private_thought)

    def _update_mind(self, name: str, out: TurnOutput) -> None:
        mind = self.minds[name]
        for target, upd in out.belief_updates.items():
            who = self.resolve(target)
            if who is None or who == name:
                continue
            delta = max(-1.0, min(1.0, upd.trust))
            belief = mind.update_belief(who, delta, upd.note)
            if belief is not None:
                self.record("belief_update", name, {"target": who, "delta": delta, "trust": belief.trust, "note": upd.note})
        if out.agenda_update and out.agenda_update.strip():
            mind.set_agenda(out.agenda_update.strip())
            self.record("agenda_update", name, {"agenda": mind.agenda})
