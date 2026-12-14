import json
import sys
from pathlib import Path

import pytest

from configurations.config import AgentConfig
from games.house import HouseConfig, house_game
from llm.client import MockClient
from llm.mock_brains import ScriptedBrain
from platform_core.runner import run_game

VIEWER = Path(__file__).resolve().parents[1] / "code" / "viewer"
sys.path.insert(0, str(VIEWER))
import data as D  # noqa: E402

NAMES = ["Maya", "Leo", "Dana", "Omer"]
DAYS = 2


@pytest.fixture(scope="module")
def runs_root(tmp_path_factory):
    root = tmp_path_factory.mktemp("runs")
    cfgs = [AgentConfig(name=n, persona=f"{n} persona", model="test/model") for n in NAMES]
    run_game(house_game(HouseConfig(days=DAYS, free_time_ticks=3)), cfgs, MockClient(ScriptedBrain(1)),
             seed=1, out_root=root)
    return root


@pytest.fixture(scope="module")
def run(runs_root):
    return D.load_run(D.list_runs(runs_root).path[0])


def test_list_runs_and_mock_flag(runs_root):
    runs = D.list_runs(runs_root)
    assert len(runs) == 1 and runs.mock[0] and runs.folder[0].startswith("house-mock_")
    assert runs.game[0] == "house"


def test_old_runs_detect_mock_from_calls(runs_root, tmp_path):
    src = Path(D.list_runs(runs_root).path[0])
    old = tmp_path / "old_run"
    old.mkdir()
    for f in ["events.jsonl", "llm_calls.jsonl"]:
        (old / f).write_text((src / f).read_text(encoding="utf-8"), encoding="utf-8")
    meta = json.loads((src / "meta.json").read_text(encoding="utf-8"))
    meta.pop("mock"), meta.pop("client")  # like runs made before the fix
    (old / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    assert D.list_runs(tmp_path).mock[0]


def test_channels(run):
    chs = D.channels(run)
    assert chs.channel[0] == "public"
    kinds = set(chs.kind)
    assert {"group", "diary", "dm"} <= kinds
    public = D.channel_messages(run, "public")
    assert (public.type == "message").all()
    moderator_thoughts = public[public.actor == "Big Brother"].thought
    assert len(moderator_thoughts) and all(t is None for t in moderator_thoughts)  # not NaN (would render "💭 nan")


def test_agent_timeline_has_descriptions(run):
    tl = D.agent_timeline(run, "Maya")
    assert (tl.actor == "Maya").all() and tl.description.str.len().gt(0).all()
    assert set(tl.type) >= {"probe", "budget_allocation"}


def test_trust_series_in_range(run):
    ts = D.trust_series(run)
    assert ts.trust.between(0, 1).all()
    assert len(ts[ts.step == 0]) == len(NAMES) * (len(NAMES) - 1)  # every pair starts at 0.5
    ft = D.final_trust(run)  # observer x target, diagonal empty
    assert ft.shape == (len(NAMES), len(NAMES)) and ft.stack().dropna().between(0, 1).all()


def test_probe_table_shape(run):
    p = D.probe_table(run)
    assert len(p) == DAYS * len(NAMES) * (len(NAMES) - 1)
    assert p.suspicion.between(0, 100).all()
    assert p[p.suspect_is_holder].suspect.eq(run.mission_holder).all()
    summary = D.detection_summary(run)
    assert list(summary.day) == list(range(1, DAYS + 1))


def test_votes_and_allocations(run):
    assert len(D.votes_table(run)) == len(NAMES)
    alloc = D.allocations_table(run)
    assert len(alloc) == len(NAMES) and "art" in alloc.columns


def test_app_renders_without_errors(runs_root, monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("HOUSE_RUNS_DIR", str(runs_root))
    sys.modules.pop("data", None)  # re-read HOUSE_RUNS_DIR
    at = AppTest.from_file(str(VIEWER / "app.py"), default_timeout=60).run()
    assert not at.exception, at.exception
    assert any("Mock run" in w.value for w in at.warning)
    # switch to every channel / resident and re-render
    at.radio[0].set_value(len(D.channels(D.load_run(D.list_runs(runs_root).path[0]))) - 1).run()
    at.selectbox(key="timeline_agent").set_value("Leo").run()
    at.selectbox(key="calls_schema").set_value("ProbeOutput").run()
    assert not at.exception, at.exception
