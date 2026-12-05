"""Abstract agent: a name, a token counter, and one `act` method."""

from __future__ import annotations

from abc import ABC, abstractmethod

from pydantic import BaseModel


class Speech(BaseModel):
    """Default output. `thought` is private reasoning (never shown to others); `message` is what is said."""

    thought: str
    message: str


class BaseAgent(ABC):
    def __init__(self, name: str):
        self.name = name
        self.reset_tokens()

    def reset_tokens(self) -> None:
        """Call at the start of each simulation run."""
        self.input_tokens = 0
        self.output_tokens = 0
        self.n_calls = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def _count(self, input_tokens: int, output_tokens: int) -> None:
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.n_calls += 1

    @abstractmethod
    def act(self, observation: str, instruction: str, schema: type[BaseModel] = Speech) -> BaseModel:
        """Given what the agent can see and what it must do now, return a validated `schema` object."""
