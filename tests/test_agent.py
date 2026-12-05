import json

import pytest
from pydantic import BaseModel

from agents.generic_agent import AgentParseError, LLMAgent
from configurations.config import AgentConfig
from llm.client import MockClient

GOOD = json.dumps({"thought": "hmm", "message": "hi all"})


def make(name="Maya", replies=None, client=None):
    client = client or MockClient(replies or [GOOD])
    return LLMAgent(AgentConfig(name=name, persona="A nurse.", model="test/model"), client), client


def test_parses_reply():
    agent, _ = make()
    out = agent.act("nothing", "say hi")
    assert out.thought == "hmm" and out.message == "hi all"
    assert agent.last_call["parsed"]["message"] == "hi all"


def test_tolerates_code_fences():
    agent, _ = make(replies=[f"Sure!\n```json\n{GOOD}\n```"])
    assert agent.act("", "x").message == "hi all"


def test_retries_once_after_bad_json():
    agent, client = make(replies=["not json", GOOD])
    assert agent.act("", "x").message == "hi all"
    assert len(client.calls) == 2
    assert "not valid JSON" in client.calls[1]["messages"][-1]["content"]


def test_raises_after_two_failures():
    agent, _ = make(replies=["bad", '{"thought": "only"}'])
    with pytest.raises(AgentParseError):
        agent.act("", "x")


def test_custom_schema():
    class Vote(BaseModel):
        thought: str
        choice: str

    agent, _ = make(replies=['{"thought": "t", "choice": "Leo"}'])
    assert agent.act("", "vote", schema=Vote).choice == "Leo"


def test_tokens_accumulate_and_reset():
    agent, _ = make(replies=[GOOD, GOOD])
    agent.act("a", "b")
    first = agent.total_tokens
    agent.act("a", "b")
    assert agent.total_tokens == 2 * first > 0 and agent.n_calls == 2
    agent.reset_tokens()
    assert agent.total_tokens == 0 and agent.n_calls == 0


def test_private_memory_only_in_own_prompt():
    client = MockClient(lambda m, model: GOOD)
    maya, _ = make("Maya", client=client)
    leo, _ = make("Leo", client=client)
    leo.remember("SECRET: push art")
    maya.act("", "x")
    leo.act("", "x")
    maya_prompt, leo_prompt = (json.dumps(c["messages"]) for c in client.calls)
    assert "SECRET" not in maya_prompt
    assert "SECRET" in leo_prompt
