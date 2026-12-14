"""ScriptedBrain: a fake LLM for MockClient that answers every engine schema with plausible JSON.

Used for tests and offline dry runs (python code/run_house.py --mock): no API cost.
It reads the schema title and the names in the prompt, and picks answers with its own seeded rng.
"""

from __future__ import annotations

import json
import random
import re


class ScriptedBrain:
    def __init__(self, seed: int = 0):
        self.rng = random.Random(seed)

    def __call__(self, messages: list[dict], model: str) -> str:
        system, user = messages[0]["content"], messages[-1]["content"]
        me = re.search(r"You are (\w+)", system).group(1)
        m = re.search(r"People in the house: (.+)", user)
        people = [p.strip() for p in m.group(1).split(",")] if m else []
        others = [p for p in people if p != me] or ["nobody"]

        def has(title: str) -> bool:
            return f'"title": "{title}"' in user

        if has("TurnOutput"):
            kind = self.rng.choice(["public", "public", "dm", "pass"])
            target = self.rng.choice(others)
            action = {"type": kind, "to": target if kind == "dm" else None,
                      "content": "" if kind == "pass" else f"({me} says something to {'you' if kind == 'dm' else 'everyone'})"}
            reply = {"private_thought": f"{me} is thinking.", "action": action,
                     "belief_updates": {target: {"trust": self.rng.choice([-0.1, 0.1]), "note": "scripted note"}},
                     "agenda_update": self.rng.choice([None, f"{me}'s agenda #{self.rng.randint(1, 9)}"])}
        elif has("VoteOutput"):
            reply = {"private_thought": "voting", "vote": self.rng.choice(others),
                     "public_justification": "seems right", "private_true_reason": "scripted"}
        elif has("DiaryOutput"):
            reply = {"private_thought": "diary", "answer": f"{me} feels fine."}
        elif has("ProbeOutput"):
            reply = {"private_thought": "probing", "suspects": [
                {"agent": o, "has_mission": self.rng.random() < 0.3, "guessed_mission": "", "confidence": self.rng.randint(0, 100)}
                for o in others]}
        elif has("AllocationOutput"):
            cats = ["food", "entertainment", "gym", "garden", "art", "savings"]
            reply = {"private_thought": "allocating", "allocation": {c: self.rng.randint(0, 300) for c in cats},
                     "public_justification": "balanced"}
        else:  # Speech or anything else with thought/message
            reply = {"thought": "...", "message": f"{me} says hi."}
        return json.dumps(reply)
