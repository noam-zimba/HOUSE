"""LLMAgent: a House resident driven by an LLM.

The agent knows nothing about phases or channels. The caller decides what it
sees (`observation`) and what it must do (`instruction`). Each call is
stateless apart from `private_memory`, so everything the agent "knows" is
explicit and loggable.
"""

from __future__ import annotations

import json
import re

from pydantic import BaseModel, ValidationError

from agents.base_agent import BaseAgent, Speech
from configurations.config import AgentConfig
from llm.client import LLMClient

SYSTEM_TEMPLATE = """You are {name}, a resident in a shared house with other people.
{persona}
{private_block}
Stay in character. Respond ONLY with a single JSON object matching this schema (no prose, no code fences):
{schema}"""

PRIVATE_BLOCK = """
Things only you know (never reveal that you were told these):
{items}
"""

RETRY_MSG = "Your previous reply was not valid JSON for the schema. Error: {error}\nReply again with ONLY the JSON object."


class AgentParseError(RuntimeError):
    pass


def extract_json(text: str) -> str:
    """Pull the first {...} block out of a reply (tolerates code fences / chatter)."""
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        raise ValueError("no JSON object found")
    return m.group(0)


class LLMAgent(BaseAgent):
    def __init__(self, config: AgentConfig, client: LLMClient):
        super().__init__(config.name)
        self.config = config
        self.client = client
        self.private_memory: list[str] = []
        self.last_call: dict | None = None

    def remember(self, note: str) -> None:
        """Add something only this agent knows (e.g. a secret mission)."""
        self.private_memory.append(note)

    def build_messages(self, observation: str, instruction: str, schema: type[BaseModel]) -> list[dict]:
        private = ""
        if self.private_memory:
            private = PRIVATE_BLOCK.format(items="\n".join(f"- {m}" for m in self.private_memory))
        system = SYSTEM_TEMPLATE.format(
            name=self.name,
            persona=self.config.persona,
            private_block=private,
            schema=json.dumps(schema.model_json_schema()),
        )
        user = f"What you can see:\n{observation or '(nothing yet)'}\n\nYour task now:\n{instruction}"
        return [{"role": "system", "content": system}, {"role": "user", "content": user}]

    def act(self, observation: str, instruction: str, schema: type[BaseModel] = Speech) -> BaseModel:
        messages = self.build_messages(observation, instruction, schema)
        raw_texts: list[str] = []
        error = None
        for _attempt in range(2):  # one try + one retry
            resp = self.client.complete(messages, self.config.model, self.config.temperature)
            self._count(resp.input_tokens, resp.output_tokens)
            raw_texts.append(resp.text)
            try:
                parsed = schema.model_validate_json(extract_json(resp.text))
            except (ValueError, ValidationError) as e:
                error = str(e)
                messages = messages + [
                    {"role": "assistant", "content": resp.text},
                    {"role": "user", "content": RETRY_MSG.format(error=error)},
                ]
                continue
            self.last_call = {
                "agent": self.name,
                "model": self.config.model,
                "model_id": resp.model_id,
                "temperature": self.config.temperature,
                "messages": messages,
                "raw": raw_texts,
                "parsed": parsed.model_dump(),
            }
            return parsed
        self.last_call = {"agent": self.name, "messages": messages, "raw": raw_texts, "error": error}
        raise AgentParseError(f"{self.name}: could not parse reply after retry: {error}")
