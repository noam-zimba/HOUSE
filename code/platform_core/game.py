"""Game: the format of a game = setup + system prompt + phases per day + final phases."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import ModuleType
from typing import Callable

from platform_core.phases import Phase
from platform_core.world import World


@dataclass
class Game:
    name: str
    setup: Callable[[World], None]                  # channels, roles, missions, welcome message
    system_prompt: Callable[[World, str], str]      # constant system prompt per agent (built after setup)
    day_phases: list[Phase]                         # repeated every day
    days: int = 1
    final_phases: list[Phase] = field(default_factory=list)  # once, after the last day
    status: Callable[[World, str], str] | None = None        # extra game-state lines for the context
    prompt_modules: list[ModuleType] = field(default_factory=list)  # hashed into meta.json

    def run(self, world: World) -> World:
        world.clock.phase = "setup"
        self.setup(world)
        for name in world.residents:
            world.agents[name].system_prompt = self.system_prompt(world, name)
        for day in range(1, self.days + 1):
            world.clock.day = day
            self._run_phases(world, self.day_phases)
        self._run_phases(world, self.final_phases)
        return world

    @staticmethod
    def _run_phases(world: World, phases: list[Phase]) -> None:
        for phase in phases:
            world.clock.phase = phase.name
            world.clock.tick = 0
            phase.run(world)
