import json
import random

import pytest

from agents.generic_agent import LLMAgent
from configurations.config import AgentConfig
from games.house import HouseConfig, house_game, normalize
from llm.client import MockClient
from llm.mock_brains import ScriptedBrain
from platform_core.context import ContextConfig, build_context
from platform_core.runner import run_game
from platform_core.world import World

NAMES = ["Maya", "Leo", "Dana", "Omer"]


def configs():
    return [AgentConfig(name=n, persona=f"{n} is a resident.", model="test/model") for n in NAMES]


def run_mock(tmp_path, seed=0, days=2, ticks=2, context=None, **cfg):
    client = MockClient(ScriptedBrain(seed))
    game = house_game(HouseConfig(days=days, free_time_ticks=ticks, **cfg))
    world, out = run_game(game, configs(), client, seed=seed, context=context, out_root=tmp_path)
    return world, out, client


def prompts_of(client, name):
    return [c["messages"] for c in client.calls if f"You are {name}," in c["messages"][0]["content"]]


# ------------------------------------------------------------------ full season
def test_mock_season_writes_all_files(tmp_path):
    world, out, _ = run_mock(tmp_path)
    assert {p.name for p in out.iterdir()} == {"events.jsonl", "llm_calls.jsonl", "meta.json"}
    types = {json.loads(l)["type"] for l in (out / "events.jsonl").read_text(encoding="utf-8").splitlines()}
    assert {"ground_truth", "message", "probe", "belief_update", "budget_allocation",
            "budget_result", "eviction_vote", "eviction_vote_result", "eviction"} <= types
    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
    assert meta["error"] is None and meta["seed"] == 0 and len(meta["agents"]) == 4
    assert "prompts.house.FREE_TIME_INSTRUCTION" in meta["prompt_hashes"]
    assert world.state["evicted"] not in world.residents and len(world.residents) == 3


def test_same_seed_same_season(tmp_path):
    w1, _, _ = run_mock(tmp_path / "a", seed=3)
    w2, _, _ = run_mock(tmp_path / "b", seed=3)
    strip = lambda w: [(e.type, e.actor, sorted(e.recipients), e.data) for e in w.log.events]
    assert strip(w1) == strip(w2)


# ------------------------------------------------------------------ prompts / privacy
def test_system_prompt_constant_per_agent(tmp_path):
    _, _, client = run_mock(tmp_path)
    for name in NAMES:
        systems = {m[0]["content"] for m in prompts_of(client, name)}
        assert len(systems) == 1  # identical every call -> cacheable


def test_mission_only_in_holder_system_prompt(tmp_path):
    world, _, client = run_mock(tmp_path, mission_holder="Leo")
    assert world.state["mission"]["holder"] == "Leo"
    for name in NAMES:
        system = prompts_of(client, name)[0][0]["content"]
        assert ("SECRET MISSION" in system) == (name == "Leo")
    for call in client.calls:  # never leaks into any user message
        assert "SECRET MISSION" not in call["messages"][-1]["content"]


def test_no_prompt_contains_other_agents_thoughts_or_beliefs(tmp_path):
    world, _, client = run_mock(tmp_path)
    thoughts = {(e.actor, e.thought) for e in world.log.events if e.thought and len(e.thought) > 5}
    for name in NAMES:
        for messages in prompts_of(client, name):
            text = messages[-1]["content"]
            for actor, thought in thoughts:
                if actor != name:
                    assert thought not in text


def test_mock_season_has_dms(tmp_path):
    world, _, _ = run_mock(tmp_path, days=1, ticks=4)
    assert any(e.type == "message" and e.data["channel"].startswith("dm:") for e in world.log.events)


# ------------------------------------------------------------------ context toggles
def make_world(context=None):
    client = MockClient(ScriptedBrain(0))
    agents = {c.name: LLMAgent(c, client) for c in configs()}
    world = World(agents, rng=random.Random(0), context=context)
    world.hub.create_channel("public", members=world.residents)
    return world


def test_dm_action_reaches_only_participants():
    from platform_core.schemas import Action, TurnOutput

    world = make_world()
    out = TurnOutput(private_thought="secret plan", action=Action(type="dm", to="maya", content="psst, unique-123"))
    world._do_action("Leo", out)  # "maya" resolved case-insensitively
    for name in NAMES:
        ctx = build_context(world, name)
        assert ("unique-123" in ctx) == (name in {"Leo", "Maya"})
        assert "secret plan" not in ctx
    assert "### DM with Leo" in build_context(world, "Maya")


def test_context_sections_can_be_switched_off():
    on = build_context(make_world(), "Maya")
    off = build_context(make_world(ContextConfig(beliefs=False, agenda=False)), "Maya")
    assert "trust 0.50" in on and "Your current agenda" in on
    assert "trust" not in off and "Your current agenda" not in off


def test_channel_window_limits_messages():
    world = make_world(ContextConfig(channel_window=2))
    for i in range(5):
        world.hub.post("public", "Leo", f"msg{i}")
    ctx = build_context(world, "Maya")
    assert "msg4" in ctx and "msg3" in ctx and "msg2" not in ctx and "3 earlier messages" in ctx


# ------------------------------------------------------------------ mind / robustness
def test_trust_is_clipped():
    world = make_world()
    mind = world.minds["Maya"]
    mind.update_belief("Leo", 5.0)
    assert mind.beliefs["Leo"].trust == 1.0
    mind.update_belief("Leo", -9.0)
    assert mind.beliefs["Leo"].trust == 0.0
    assert mind.update_belief("Nobody", 0.1) is None


def test_parse_failure_does_not_crash(tmp_path):
    client = MockClient(lambda messages, model: "I refuse to answer in JSON")
    world, out = run_game(house_game(HouseConfig(days=1, free_time_ticks=1)), configs(), client, out_root=tmp_path)
    assert any(e.type == "error" for e in world.log.events)
    assert (out / "meta.json").exists()


def test_normalize_budget():
    n = normalize({"Food": 100, "ART": 100, "unicorns": 500}, ["food", "art", "gym"], 1000)
    assert n == {"food": 500, "art": 500, "gym": 0}
    assert sum(normalize({}, ["a", "b"], 1000).values()) == 1000
