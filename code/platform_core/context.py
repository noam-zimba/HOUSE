"""Builds the dynamic part of an agent's prompt (the user message), rebuilt every turn.

Sections: game state, your channels, belief state, current agenda (+ memories later).
Each optional section can be switched off in ContextConfig, e.g. to test whether
showing trust notes makes agents more suspicious.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from platform_core.channels import MESSAGE
from prompts import common as P

if TYPE_CHECKING:
    from platform_core.world import World


@dataclass
class ContextConfig:
    channel_window: int | None = 15   # last N messages per channel (None = all)
    beliefs: bool = True              # show the agent its own trust notes
    agenda: bool = True               # show the agent its current agenda
    memories: bool = False            # retrieved memories (later step)


def section(key: str, body: str) -> str:
    return P.SECTION.format(title=P.HEADERS[key], body=body)


def game_state(world: World, name: str) -> str:
    status = world.status_fn(world, name) if world.status_fn else ""
    return P.GAME_STATE.format(
        day=world.clock.day,
        days=world.total_days,
        phase=world.clock.phase,
        residents=", ".join(world.residents),
        status=status,
    ).strip()


def channels_view(world: World, name: str) -> str:
    by_channel: dict[str, list] = {}
    for e in world.log.visible_to(name):
        if e.type == MESSAGE:
            by_channel.setdefault(e.data["channel"], []).append(e)

    blocks = []
    window = world.context.channel_window
    for ch_name in world.hub.channels:  # creation order: public first, then diaries / DMs
        msgs = by_channel.get(ch_name)
        if not msgs:
            continue
        shown = msgs if window is None else msgs[-window:]
        lines = [f"### {world.hub.label(ch_name, name)}"]
        if len(shown) < len(msgs):
            lines.append(P.EARLIER_MESSAGES.format(n=len(msgs) - len(shown)))
        for e in shown:
            speaker = f"{e.actor} (you)" if e.actor == name else e.actor
            lines.append(f"{speaker}: {e.data['text']}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) or P.EMPTY


def build_context(world: World, name: str) -> str:
    cfg = world.context
    mind = world.minds[name]
    others = [r for r in world.residents if r != name]
    parts = [section("state", game_state(world, name)), section("channels", channels_view(world, name))]
    if cfg.beliefs:
        parts.append(section("beliefs", mind.render_beliefs(others)))
    if cfg.agenda:
        parts.append(section("agenda", mind.render_agenda()))
    return "\n\n".join(parts)
