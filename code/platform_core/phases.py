"""Phases: the building blocks of a game day. Each has a name and run(world).

Generic phases here can be reused by any game; a game adds its own by
subclassing Phase. All wording comes in as arguments (from code/prompts/).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import Counter
from typing import Callable

from pydantic import BaseModel

from platform_core.schemas import DiaryOutput, VoteOutput
from platform_core.world import World
from prompts import common as P

Text = str | Callable[[World], str]


def _text(t: Text, world: World) -> str:
    return t(world) if callable(t) else t


class Phase(ABC):
    name = "phase"

    @abstractmethod
    def run(self, world: World) -> None: ...


class Announce(Phase):
    """The moderator says something (no LLM call)."""

    def __init__(self, text: Text, channel: str = "public", name: str = "announce"):
        self.text, self.channel, self.name = text, channel, name

    def run(self, world: World) -> None:
        world.announce(_text(self.text, world), self.channel)


class FreeTime(Phase):
    """`ticks` rounds; each round every resident takes one turn (public / dm / pass), seeded random order."""

    def __init__(self, ticks: int, instruction: Text, name: str = "free_time"):
        self.ticks, self.instruction, self.name = ticks, instruction, name

    def run(self, world: World) -> None:
        for tick in range(self.ticks):
            world.clock.tick = tick
            for resident in world.order():
                world.take_turn(resident, _text(self.instruction, world))


class DiaryRoom(Phase):
    """The moderator asks each resident a question in their private diary channel; they answer there."""

    def __init__(self, questions: list[str], name: str = "diary_room"):
        self.questions, self.name = questions, name

    def run(self, world: World) -> None:
        question = self.questions[(max(world.clock.day, 1) - 1) % len(self.questions)]
        for resident in list(world.residents):
            channel = f"diary:{resident}"
            if channel not in world.hub.channels:
                world.hub.create_channel(channel, members=[resident], kind="private")
            world.announce(question, channel)
            out = world.ask(resident, P.DIARY_INSTRUCTION.format(moderator=world.moderator), DiaryOutput)
            if out is not None:
                world.hub.post(channel, resident, out.answer, thought=out.private_thought, **world.clock.meta())


class PrivateQuestion(Phase):
    """Each resident answers privately; the answer is a researcher-only event (e.g. the nightly probe).

    `instruction` may use {others}: the other residents' names.
    """

    def __init__(self, instruction: str, schema: type[BaseModel], event_type: str, name: str = "private_question"):
        self.instruction, self.schema, self.event_type, self.name = instruction, schema, event_type, name

    def run(self, world: World) -> None:
        for resident in list(world.residents):
            others = ", ".join(r for r in world.residents if r != resident)
            out = world.ask(resident, self.instruction.format(others=others), self.schema)
            if out is not None:
                world.record(self.event_type, resident, out.model_dump(), thought=getattr(out, "private_thought", None))


class Vote(Phase):
    """Each resident votes privately for one candidate; most votes wins (ties broken by the seeded rng).

    `instruction` may use {candidates}. `on_result(world, winner, tally)` lets the game act on it.
    """

    def __init__(
        self,
        instruction: str,
        candidates: Callable[[World, str], list[str]],
        on_result: Callable[[World, str, Counter], None] | None = None,
        event_type: str = "vote",
        name: str = "vote",
    ):
        self.instruction, self.candidates, self.on_result = instruction, candidates, on_result
        self.event_type, self.name = event_type, name

    def run(self, world: World) -> None:
        tally: Counter = Counter()
        for voter in world.order():
            cands = self.candidates(world, voter)
            out = world.ask(voter, self.instruction.format(candidates=", ".join(cands)), VoteOutput)
            if out is None:
                continue
            choice = world.resolve(out.vote, among=cands)
            world.record(self.event_type, voter, {**out.model_dump(), "valid": choice is not None, "counted_for": choice},
                         thought=out.private_thought)
            if choice:
                tally[choice] += 1
        if not tally:
            world.record(f"{self.event_type}_result", world.moderator, {"tally": {}, "winner": None})
            return
        top = max(tally.values())
        winner = world.rng.choice(sorted(n for n, v in tally.items() if v == top))
        world.record(f"{self.event_type}_result", world.moderator, {"tally": dict(tally), "winner": winner})
        if self.on_result:
            self.on_result(world, winner, tally)
