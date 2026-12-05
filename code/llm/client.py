"""LLM clients. Agents only talk to the `LLMClient` interface, so the backend is swappable."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol


@dataclass
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int
    model_id: str  # the model the provider says actually answered (useful for pinning/replay)


class LLMClient(Protocol):
    def complete(self, messages: list[dict], model: str, temperature: float) -> LLMResponse: ...


class LiteLLMClient:
    """Any provider LiteLLM supports, chosen by the model string ("openai/...", "anthropic/...", "ollama/...")."""

    def complete(self, messages: list[dict], model: str, temperature: float) -> LLMResponse:
        import litellm  # imported lazily so tests don't need it

        resp = litellm.completion(model=model, messages=messages, temperature=temperature)
        usage = resp.usage
        return LLMResponse(
            text=resp.choices[0].message.content or "",
            input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            output_tokens=getattr(usage, "completion_tokens", 0) or 0,
            model_id=resp.model or model,
        )


class MockClient:
    """Free, offline client for tests.

    `replies` is either a list of strings returned in order, or a function
    (messages, model) -> str. Every request is kept in `self.calls`.
    """

    def __init__(self, replies: list[str] | Callable[[list[dict], str], str]):
        self._replies = replies
        self._i = 0
        self.calls: list[dict] = []

    def complete(self, messages: list[dict], model: str, temperature: float) -> LLMResponse:
        self.calls.append({"messages": messages, "model": model, "temperature": temperature})
        if callable(self._replies):
            text = self._replies(messages, model)
        else:
            text = self._replies[self._i]
            self._i += 1
        n_in = sum(len(m["content"].split()) for m in messages)
        return LLMResponse(text=text, input_tokens=n_in, output_tokens=len(text.split()), model_id=f"mock:{model}")
