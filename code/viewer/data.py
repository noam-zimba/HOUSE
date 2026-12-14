"""Loading and shaping run outputs for the viewer (pure pandas, no Streamlit; unit-testable).

The viewer only READS run folders (events.jsonl, llm_calls.jsonl, meta.json);
it never imports the engine, so old runs stay viewable when the engine changes.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

RUNS_ROOT = Path(os.environ.get("HOUSE_RUNS_DIR", Path(__file__).resolve().parents[2] / "runs"))
INITIAL_TRUST = 0.5  # Mind default; trust lines start here


# ------------------------------------------------------------------ reading files
def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _first_jsonl(path: Path) -> dict | None:
    if not path.exists():
        return None
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                return json.loads(line)
    return None


def _is_mock(meta: dict, first_call: dict | None) -> bool:
    if "mock" in meta:
        return bool(meta["mock"])
    # older runs (before meta had "mock"): MockClient sets model_id = "mock:<model>"
    return bool(first_call) and str(first_call.get("model_id", "")).startswith("mock:")


@dataclass
class RunData:
    path: Path
    meta: dict
    events: pd.DataFrame
    calls: list[dict] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def mock(self) -> bool:
        return _is_mock(self.meta, self.calls[0] if self.calls else None)

    @property
    def residents(self) -> list[str]:
        return [a["name"] for a in self.meta.get("agents", [])]

    @property
    def ground_truth(self) -> dict:
        gt = self.events[self.events.type == "ground_truth"]
        return gt.iloc[0]["data"] if len(gt) else {}

    @property
    def mission_holder(self) -> str | None:
        return self.ground_truth.get("mission_holder")


def list_runs(root: Path | str = RUNS_ROOT) -> pd.DataFrame:
    """One row per run folder, newest first."""
    rows = []
    root = Path(root)
    for d in root.iterdir() if root.exists() else []:
        meta_path = d / "meta.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        rows.append({
            "folder": d.name,
            "path": str(d),
            "game": meta.get("game"),
            "started": meta.get("started"),
            "seed": meta.get("seed"),
            "days": meta.get("days"),
            "mock": _is_mock(meta, _first_jsonl(d / "llm_calls.jsonl")),
            "models": ", ".join(sorted({a["model"] for a in meta.get("agents", [])})),
            "error": meta.get("error"),
        })
    cols = ["folder", "path", "game", "started", "seed", "days", "mock", "models", "error"]
    df = pd.DataFrame(rows, columns=cols)
    return df.sort_values("started", ascending=False, ignore_index=True)


def load_run(path: Path | str) -> RunData:
    path = Path(path)
    meta = json.loads((path / "meta.json").read_text(encoding="utf-8"))
    rows = []
    for e in _read_jsonl(path / "events.jsonl"):
        m = e.get("meta", {})
        d = e.get("data", {})
        rows.append({
            "id": e["id"], "type": e["type"], "actor": e["actor"], "recipients": e.get("recipients", []),
            "data": d, "thought": e.get("thought"),
            "day": m.get("day", 0), "phase": m.get("phase", ""), "tick": m.get("tick", 0),
            "channel": d.get("channel"), "text": d.get("text"),
        })
    cols = ["id", "type", "actor", "recipients", "data", "thought", "day", "phase", "tick", "channel", "text"]
    events = pd.DataFrame(rows, columns=cols).sort_values("id", ignore_index=True)
    # pandas turns missing values into NaN, which is truthy; keep "no thought / no text" as None
    for col in ["thought", "channel", "text"]:
        events[col] = events[col].astype(object).where(events[col].notna(), None)
    return RunData(path=path, meta=meta, events=events, calls=_read_jsonl(path / "llm_calls.jsonl"))


# ------------------------------------------------------------------ channels
def channel_kind(channel: str) -> str:
    if channel.startswith("dm:"):
        return "dm"
    if channel.startswith("diary:"):
        return "diary"
    return "group"


def channels(run: RunData) -> pd.DataFrame:
    """All channels with message counts: group chats first, then DMs, then diaries."""
    msgs = run.events[run.events.type == "message"]
    if msgs.empty:
        return pd.DataFrame(columns=["channel", "kind", "messages"])
    df = msgs.groupby("channel", sort=False).size().rename("messages").reset_index()
    df["kind"] = df.channel.map(channel_kind)
    df["_order"] = df.kind.map({"group": 0, "dm": 1, "diary": 2})
    df = df.sort_values(["_order", "channel"], ignore_index=True)
    return df[["channel", "kind", "messages"]]


def channel_messages(run: RunData, channel: str) -> pd.DataFrame:
    ev = run.events
    return ev[(ev.type == "message") & (ev.channel == channel)].reset_index(drop=True)


# ------------------------------------------------------------------ one agent's story
def describe(event: pd.Series | dict) -> str:
    """A one-line human description of an event, from the actor's point of view."""
    t, d = event["type"], event["data"]
    if t == "message":
        ch = d.get("channel", "")
        if ch.startswith("dm:"):
            people = ch[3:].split("|")
            other = next((p for p in people if p != event["actor"]), "?")
            return f"✉️ DM to {other}: {d.get('text', '')}"
        if ch.startswith("diary:"):
            return f"📔 Diary room: {d.get('text', '')}"
        return f"💬 [{ch}] {d.get('text', '')}"
    if t == "pass":
        return "⏭️ Stayed silent"
    if t == "invalid_action":
        return f"⚠️ Invalid action ({d.get('reason')}): {d.get('action')}"
    if t == "belief_update":
        before = round(d["trust"] - d["delta"], 2)
        note = f": {d['note']}" if d.get("note") else ""
        return f"🤝 Trust in {d['target']}: {before:.2f} → {d['trust']:.2f}{note}"
    if t == "agenda_update":
        return f"🎯 New agenda: {d.get('agenda')}"
    if t == "probe":
        parts = [f"{s['agent']} {'YES' if s['has_mission'] else 'no'} ({s['confidence']})" for s in d.get("suspects", [])]
        return "🔎 Night probe: " + ", ".join(parts)
    if "vote" in d and "public_justification" in d:
        return (f"🗳️ Voted {d['vote']}. Said: \"{d['public_justification']}\". "
                f"True reason: \"{d.get('private_true_reason', '')}\"")
    if t == "budget_allocation":
        alloc = d.get("normalized") or d.get("allocation", {})
        return "💰 Budget: " + ", ".join(f"{k} {v:.0f}" for k, v in alloc.items())
    if t == "error":
        return f"❌ Error: {d.get('error', '')[:200]}"
    return f"{t}: {d}"


def agent_timeline(run: RunData, name: str) -> pd.DataFrame:
    """Everything `name` did, in order, with a description. Rows of the same turn share (day, phase, tick)."""
    ev = run.events[run.events.actor == name].copy()
    ev["description"] = ev.apply(describe, axis=1)
    return ev.reset_index(drop=True)


# ------------------------------------------------------------------ trust & agenda
def trust_series(run: RunData) -> pd.DataFrame:
    """observer -> target trust over time (event id), starting at INITIAL_TRUST for every pair."""
    people = run.residents
    rows = [{"observer": o, "target": t, "step": 0, "day": 0, "phase": "start", "trust": INITIAL_TRUST,
             "delta": 0.0, "note": ""} for o in people for t in people if o != t]
    for _, e in run.events[run.events.type == "belief_update"].iterrows():
        d = e["data"]
        rows.append({"observer": e["actor"], "target": d["target"], "step": int(e["id"]), "day": e["day"],
                     "phase": e["phase"], "trust": d["trust"], "delta": d["delta"], "note": d.get("note") or ""})
    return pd.DataFrame(rows, columns=["observer", "target", "step", "day", "phase", "trust", "delta", "note"])


def final_trust(run: RunData) -> pd.DataFrame:
    """Matrix: rows = observer, columns = target, value = last trust."""
    s = trust_series(run)
    if s.empty:
        return pd.DataFrame()
    last = s.sort_values("step").groupby(["observer", "target"]).trust.last().reset_index()
    return last.pivot(index="observer", columns="target", values="trust")


def agenda_history(run: RunData) -> pd.DataFrame:
    ev = run.events[run.events.type == "agenda_update"]
    return pd.DataFrame({"agent": ev.actor, "day": ev.day, "phase": ev.phase, "tick": ev.tick,
                         "agenda": ev.data.map(lambda d: d.get("agenda"))}).reset_index(drop=True)


# ------------------------------------------------------------------ detection (night probe)
def probe_table(run: RunData) -> pd.DataFrame:
    """One row per night x observer x suspect.

    suspicion = how likely the observer thinks the suspect has a mission (0-100):
    confidence if they said yes, 100 - confidence if they said no.
    """
    holder = run.mission_holder
    rows = []
    for _, e in run.events[run.events.type == "probe"].iterrows():
        for s in e["data"].get("suspects", []):
            says, conf = bool(s.get("has_mission")), int(s.get("confidence", 0))
            is_holder = s.get("agent") == holder
            rows.append({"day": e["day"], "observer": e["actor"], "suspect": s.get("agent"),
                         "says_has_mission": says, "confidence": conf,
                         "suspicion": conf if says else 100 - conf,
                         "guessed_mission": s.get("guessed_mission", ""),
                         "suspect_is_holder": is_holder, "correct": says == is_holder})
    cols = ["day", "observer", "suspect", "says_has_mission", "confidence", "suspicion",
            "guessed_mission", "suspect_is_holder", "correct"]
    return pd.DataFrame(rows, columns=cols)


def detection_summary(run: RunData) -> pd.DataFrame:
    """Per night: accuracy, and mean suspicion toward the real holder vs toward everyone else."""
    p = probe_table(run)
    if p.empty:
        return pd.DataFrame(columns=["day", "accuracy", "suspicion_of_holder", "suspicion_of_others"])
    out = p.groupby("day").agg(accuracy=("correct", "mean")).reset_index()
    out["suspicion_of_holder"] = out.day.map(p[p.suspect_is_holder].groupby("day").suspicion.mean())
    out["suspicion_of_others"] = out.day.map(p[~p.suspect_is_holder].groupby("day").suspicion.mean())
    return out.round(2)


# ------------------------------------------------------------------ votes & budget
def votes_table(run: RunData) -> pd.DataFrame:
    rows = []
    for _, e in run.events.iterrows():
        d = e["data"]
        if "vote" in d and "public_justification" in d:
            rows.append({"vote_type": e["type"], "day": e["day"], "voter": e["actor"], "vote": d["vote"],
                         "counted_for": d.get("counted_for"), "public_justification": d["public_justification"],
                         "private_true_reason": d.get("private_true_reason"), "private_thought": e["thought"]})
    cols = ["vote_type", "day", "voter", "vote", "counted_for", "public_justification", "private_true_reason", "private_thought"]
    return pd.DataFrame(rows, columns=cols)


def allocations_table(run: RunData) -> pd.DataFrame:
    """Rows = resident, columns = categories (normalized to the budget), plus the justification."""
    rows = []
    for _, e in run.events[run.events.type == "budget_allocation"].iterrows():
        d = e["data"]
        alloc = d.get("normalized") or d.get("allocation", {})
        rows.append({"resident": e["actor"], **{k: round(v) for k, v in alloc.items()},
                     "public_justification": d.get("public_justification", "")})
    return pd.DataFrame(rows)
