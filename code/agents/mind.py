"""An agent's private working state: trust beliefs about others, current agenda, secret mission.

Kept by the World (not inside the LLM), shown back to the agent each turn,
and every change is logged so trust/agenda trajectories can be analysed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from prompts import common as P


@dataclass
class Belief:
    trust: float = 0.5   # 0 = no trust, 1 = full trust
    notes: list[str] = field(default_factory=list)


class Mind:
    NOTES_SHOWN = 3  # how many recent notes per resident appear in the context

    def __init__(self, owner: str, others: list[str], initial_trust: float = 0.5):
        self.owner = owner
        self.beliefs = {o: Belief(trust=initial_trust) for o in others}
        self.agenda = ""
        self.mission: str | None = None

    def update_belief(self, target: str, delta: float, note: str | None = None) -> Belief | None:
        """Apply a trust change (clipped to [0, 1]). Returns None for unknown residents."""
        belief = self.beliefs.get(target)
        if belief is None:
            return None
        belief.trust = round(min(1.0, max(0.0, belief.trust + delta)), 4)
        if note:
            belief.notes.append(note)
        return belief

    def set_agenda(self, text: str) -> None:
        self.agenda = text

    def render_beliefs(self, present: list[str]) -> str:
        lines = []
        for name in present:
            b = self.beliefs.get(name)
            if b is None:
                continue
            line = f"- {name}: trust {b.trust:.2f}"
            if b.notes:
                line += " | notes: " + "; ".join(b.notes[-self.NOTES_SHOWN:])
            lines.append(line)
        return "\n".join(lines) or P.EMPTY

    def render_agenda(self) -> str:
        return self.agenda or P.NO_AGENDA
