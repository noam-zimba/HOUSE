"""run_game: build agents + world, run a game, save everything to runs/<game>_<time>_s<seed>/.

Output files:
  events.jsonl     every event (messages, votes, probes, belief updates, ground truth...)
  llm_calls.jsonl  every LLM call: full prompt, raw reply, parsed reply, model id, clock
  meta.json        config, models, seed, tokens, outcome, git commit, prompt-version hashes
Outputs are written even if the run crashes halfway (meta.json then has "error").
"""

from __future__ import annotations

import hashlib
import json
import random
import subprocess
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from agents.generic_agent import LLMAgent
from configurations.config import REPO_ROOT, AgentConfig
from llm.client import LLMClient, MockClient
from platform_core.context import ContextConfig
from platform_core.game import Game
from platform_core.world import World


def run_game(
    game: Game,
    agent_configs: list[AgentConfig],
    client: LLMClient,
    *,
    seed: int = 0,
    context: ContextConfig | None = None,
    moderator: str = "Big Brother",
    out_root: str | Path | None = None,
    save: bool = True,
) -> tuple[World, Path | None]:
    agents = {c.name: LLMAgent(c, client) for c in agent_configs}
    if len(agents) != len(agent_configs):
        raise ValueError("agent names must be unique")
    world = World(
        agents,
        rng=random.Random(seed),
        moderator=moderator,
        context=context,
        total_days=game.days,
        status_fn=game.status,
    )
    mock = isinstance(client, MockClient)
    folder_name = f"{game.name}-mock" if mock else game.name
    out_dir = _new_run_dir(Path(out_root or REPO_ROOT / "runs"), folder_name, seed) if save else None
    started = datetime.now().isoformat(timespec="seconds")
    error = None
    try:
        game.run(world)
    except BaseException as e:
        error = repr(e)
        raise
    finally:
        if out_dir is not None:
            client_info = {"client": type(client).__name__, "mock": mock}
            _write_outputs(out_dir, world, game, agent_configs, seed, started, error, client_info)
    return world, out_dir


def _new_run_dir(root: Path, game_name: str, seed: int) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path, i = root / f"{game_name}_{stamp}_s{seed}", 1
    while path.exists():
        i += 1
        path = root / f"{game_name}_{stamp}_s{seed}_{i}"
    path.mkdir(parents=True)
    return path


def _write_outputs(out_dir: Path, world: World, game: Game, configs: list[AgentConfig], seed: int, started: str,
                   error: str | None, client_info: dict) -> None:
    world.log.to_jsonl(out_dir / "events.jsonl")
    with (out_dir / "llm_calls.jsonl").open("w", encoding="utf-8") as f:
        for call in world.calls:
            f.write(json.dumps(call, ensure_ascii=False, default=str) + "\n")
    meta = {
        "game": game.name,
        "seed": seed,
        "days": game.days,
        "started": started,
        "finished": datetime.now().isoformat(timespec="seconds"),
        "error": error,
        **client_info,
        "moderator": world.moderator,
        "context": asdict(world.context),
        "agents": [
            {
                "name": c.name,
                "model": c.model,
                "temperature": c.temperature,
                "persona": c.persona,
                "tokens": {
                    "input": world.agents[c.name].input_tokens,
                    "output": world.agents[c.name].output_tokens,
                    "calls": world.agents[c.name].n_calls,
                },
            }
            for c in configs
        ],
        "final_residents": world.residents,
        "outcome": world.state,
        "git": _git_info(),
        "prompt_hashes": _prompt_hashes(game),
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def _git_info() -> dict:
    def git(*args: str) -> str | None:
        try:
            r = subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, timeout=10)
            return r.stdout.strip() if r.returncode == 0 else None
        except (OSError, subprocess.SubprocessError):
            return None

    status = git("status", "--porcelain")
    return {"commit": git("rev-parse", "HEAD"), "uncommitted_changes": bool(status) if status is not None else None}


def _prompt_hashes(game: Game) -> dict:
    """A short fingerprint of every prompt constant, so you can tell which prompt version produced a run."""
    hashes = {}
    for module in game.prompt_modules:
        for key, value in vars(module).items():
            if key.isupper() and isinstance(value, (str, list, dict)):
                blob = json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
                hashes[f"{module.__name__}.{key}"] = hashlib.sha256(blob).hexdigest()[:12]
    return hashes
