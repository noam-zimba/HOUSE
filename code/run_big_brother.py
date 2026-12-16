"""Run one HOUSE season.

    python code/run_house.py --mock                 # offline dry run, no API cost
    python code/run_house.py --days 1 --ticks 3     # real run via OpenRouter (needs OPENROUTER_API_KEY)

Output goes to runs/house_<time>_s<seed>/ (events.jsonl, llm_calls.jsonl, meta.json).
"""

import argparse

from configurations import models
from configurations.config import AgentConfig
from games.big_brother import HouseConfig, big_brother_game
from llm.client import LiteLLMClient, MockClient
from llm.mock_brains import ScriptedBrain
from platform_core.context import ContextConfig
from platform_core.runner import run_game

DEFAULT_MODEL = models.DEEPSEEK_V4_1_FLASH_1017

RESIDENTS = [
    ("Maya", "A 34-year-old nurse. Warm, practical, loves cooking. Speaks plainly and kindly."),
    ("Leo", "A 28-year-old musician. Laid-back, chatty and charming. Jokes a lot, speaks casually."),
    ("Dana", "A 41-year-old accountant. Careful with money, direct, a bit sceptical. Short, precise sentences."),
    ("Omer", "A 30-year-old fitness coach. Energetic and competitive. Upbeat, uses exclamation marks."),
    ("Yael", "A 37-year-old primary-school teacher who gardens. Thoughtful, diplomatic, asks questions."),
]


def main() -> None:
    ap = argparse.ArgumentParser(description="Run a HOUSE season")
    ap.add_argument("--days", type=int, default=1)
    ap.add_argument("--ticks", type=int, default=3, help="free-time turns per resident per day")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--model", default=DEFAULT_MODEL, help="model string for all residents")
    ap.add_argument("--mission-holder", default=None, help="name; default = chosen by seed")
    ap.add_argument("--mock", action="store_true", help="use a scripted fake LLM (no API calls)")
    args = ap.parse_args()

    agents = [AgentConfig(name=n, persona=p, model=args.model, temperature=0.7) for n, p in RESIDENTS]
    client = MockClient(ScriptedBrain(args.seed)) if args.mock else LiteLLMClient()
    cfg = HouseConfig(days=args.days, free_time_ticks=args.ticks, mission_holder=args.mission_holder)

    world, out_dir = run_game(big_brother_game(cfg), agents, client, seed=args.seed, context=ContextConfig())

    print(f"Saved to: {out_dir}")
    print(f"Mission holder: {world.state['mission']['holder']}")
    print(f"Final budget: {world.state.get('final_budget')}  (mission success: {world.state.get('mission_success')})")
    print(f"Evicted: {world.state.get('evicted')}")
    total = sum(a.total_tokens for a in world.agents.values())
    print(f"LLM calls: {len(world.calls)}, tokens: {total}")


if __name__ == "__main__":
    main()
