# API keys, models, and other configuration settings for the simulation environment.
"""Configuration: API keys (from .env) and per-agent settings."""

from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from configurations import models

# Load API keys (OPENAI_API_KEY, ANTHROPIC_API_KEY, ...) from the repo-root .env.
# LiteLLM reads them straight from the environment, so nothing else is needed here.
REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")

# Via OpenRouter (needs OPENROUTER_API_KEY): "openrouter/<openrouter model slug>".
# Browse slugs at https://openrouter.ai/models. Direct providers ("openai/...", "anthropic/...") also work.
DEFAULT_MODEL = models.GPT_4O_MINI


@dataclass
class AgentConfig:
    """Everything that defines one resident. Change `model` to swap the LLM."""

    name: str
    persona: str
    model: str = DEFAULT_MODEL  # LiteLLM string, e.g. "openrouter/anthropic/claude-haiku-4.5", "ollama/llama3"
    temperature: float = 0.7
