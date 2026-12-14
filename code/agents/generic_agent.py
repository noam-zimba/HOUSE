"""LLMAgent: a resident driven by an LLM.

The agent knows nothing about phases or channels. It gets:
  - a constant system prompt (set once by the game: rules, persona, mission), and
  - per call: an `observation` (the dynamic context) and an `instruction` (what to do now).
It returns a validated `schema` object. All prompt wording lives in code/prompts/.
"""

from __future__ import annotations

import json
import re

from pydantic import BaseModel, ValidationError

from agents.base_agent import BaseAgent, Speech
from configurations.config import AgentConfig
from llm.client import LLMClient
from prompts import common as P


class AgentParseError(RuntimeError):
    pass


def extract_json(text: str) -> str:
    """Pull the first {...} block out of a reply (tolerates code fences / chatter)."""
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        raise ValueError("no JSON object found")
    return m.group(0)


class LLMAgent(BaseAgent):
    def __init__(self, config: AgentConfig, client: LLMClient, system_prompt: str | None = None):
        super().__init__(config.name)
        self.config = config
        self.client = client
        self.system_prompt = system_prompt  # set by the game; None -> generic persona prompt
        self.private_memory: list[str] = []
        self.last_call: dict | None = None

    def remember(self, note: str) -> None:
        """Add something only this agent knows (appended to the system prompt)."""
        self.private_memory.append(note)

    def system_text(self) -> str:
        base = self.system_prompt or P.GENERIC_SYSTEM.format(name=self.name, persona=self.config.persona)
        if self.private_memory:
            base += P.PRIVATE_BLOCK.format(items="\n".join(f"- {m}" for m in self.private_memory))
        return base + P.FORMAT_RULE

    def build_messages(self, observation: str, instruction: str, schema: type[BaseModel]) -> list[dict]:
        user = P.USER_TEMPLATE.format(
            observation=observation or P.EMPTY,
            instruction=instruction,
            schema=json.dumps(schema.model_json_schema()),
        )
        return [{"role": "system", "content": self.system_text()}, {"role": "user", "content": user}]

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
                    {"role": "user", "content": P.RETRY_MSG.format(error=error)},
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
        self.last_call = {"agent": self.name, "model": self.config.model, "messages": messages, "raw": raw_texts, "error": error}
        raise AgentParseError(f"{self.name}: could not parse reply after retry: {error}")
