"""Prompt text shared by every game. All prompt wording lives in this folder, not in the code.

Templates use str.format placeholders: {like_this}.
"""

# ---------------------------------------------------------------- system prompt (constant per agent)
# Used when a game does not supply its own system prompt (e.g. try_agent.py).
GENERIC_SYSTEM = """You are {name}.
{persona}"""

# Appended when an agent has private notes via agent.remember(...).
PRIVATE_BLOCK = """
Things only you know (never reveal that you were told these):
{items}"""

# Always appended to the system prompt. The schema itself changes per turn, so it goes in the
# user message; that keeps the system prompt identical across calls (cacheable).
FORMAT_RULE = """
Stay in character. Always respond ONLY with a single JSON object that matches the JSON schema given at the end of each message (no prose, no code fences)."""

# ---------------------------------------------------------------- user message (rebuilt every turn)
USER_TEMPLATE = """{observation}

## Your task now
{instruction}

## Respond ONLY with JSON matching this schema
{schema}"""

RETRY_MSG = "Your previous reply was not valid JSON for the schema. Error: {error}\nReply again with ONLY the JSON object."

EMPTY = "(nothing yet)"

# Section titles of the dynamic context, in the order they appear.
HEADERS = {
    "state": "Game state",
    "channels": "Your channels (most recent messages)",
    "beliefs": "Your private notes on the other residents (only you see these)",
    "agenda": "Your current agenda (only you see this)",
    "memories": "Things you remember",
}
SECTION = "## {title}\n{body}"

GAME_STATE = """Day {day} of {days} · phase: {phase}
People in the house: {residents}
{status}"""

EARLIER_MESSAGES = "(... {n} earlier messages not shown)"
NO_AGENDA = "(none yet; you can set one with agenda_update)"

# ---------------------------------------------------------------- generic phase instructions
DIARY_INSTRUCTION = """You are in the diary room. {moderator} just asked you a question there (see your diary channel). Answer it in your own voice; only {moderator} hears your answer."""
