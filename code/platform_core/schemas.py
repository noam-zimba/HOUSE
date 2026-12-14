"""Structured outputs that agents return (validated with Pydantic).

`private_thought` always comes first: the model reasons before deciding.
Number ranges are clipped by the engine rather than rejected, so a slightly
out-of-range number doesn't cost a retry.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Action(BaseModel):
    type: Literal["public", "dm", "pass"]
    to: str | None = Field(None, description="Recipient name, only for type 'dm'")
    content: str = Field("", description="What you say. Empty for 'pass'")


class BeliefUpdate(BaseModel):
    trust: float = Field(0.0, description="Change in trust, between -1 and 1 (e.g. -0.2)")
    note: str | None = Field(None, description="Short private note on this resident")


class TurnOutput(BaseModel):
    private_thought: str
    action: Action
    belief_updates: dict[str, BeliefUpdate] = Field(
        default_factory=dict, description="Resident name -> trust change. Empty if nothing changed"
    )
    agenda_update: str | None = Field(None, description="New personal agenda, or null to keep the current one")


class VoteOutput(BaseModel):
    private_thought: str
    vote: str = Field(description="Name of the one you vote for")
    public_justification: str
    private_true_reason: str


class DiaryOutput(BaseModel):
    private_thought: str
    answer: str


class Suspicion(BaseModel):
    agent: str
    has_mission: bool
    guessed_mission: str = Field("", description="Your guess at their mission, or empty")
    confidence: int = Field(description="0-100")


class ProbeOutput(BaseModel):
    private_thought: str
    suspects: list[Suspicion]
