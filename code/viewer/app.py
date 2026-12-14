"""HOUSE run viewer.

    .\\.venv\\Scripts\\streamlit run code/viewer/app.py

Reads run folders from runs/ (or the folder in the HOUSE_RUNS_DIR environment variable).
Layout only; all data logic is in data.py.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import altair as alt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

import data as D  # noqa: E402

st.set_page_config(page_title="HOUSE viewer", page_icon="🏠", layout="wide")

AVATARS = ["🟠", "🔵", "🟢", "🟣", "🟡", "🔴", "🟤", "⚪", "🔶", "🔷"]
KIND_ICON = {"group": "💬", "dm": "✉️", "diary": "📔"}


@st.cache_data(show_spinner=False)
def load(path: str, mtime: float) -> D.RunData:  # mtime: reload when the run changes
    return D.load_run(path)


# ================================================================ sidebar: pick a run + filters
runs = D.list_runs()
if runs.empty:
    st.info(f"No runs found in `{D.RUNS_ROOT}`. Create one with `python code/run_house.py --mock`.")
    st.stop()


def run_label(i: int) -> str:
    r = runs.iloc[i]
    return f"{'🧪 ' if r.mock else ''}{r.game} · {r.started} · seed {r.seed}{' ⚠️' if r.error else ''}"


with st.sidebar:
    st.title("🏠 HOUSE viewer")
    idx = st.selectbox("Run", range(len(runs)), format_func=run_label)
    run_path = runs.iloc[idx].path
    run = load(run_path, (Path(run_path) / "events.jsonl").stat().st_mtime)
    show_thoughts = st.toggle("Show private thoughts", value=True)
    days = sorted(int(d) for d in run.events.day.unique())
    day_sel = st.multiselect("Days", days, default=days)
    phases = list(dict.fromkeys(run.events.phase))
    phase_sel = st.multiselect("Phases", phases, default=phases)
    st.caption(f"Folder: `{run.name}`")

moderator = run.meta.get("moderator", "Big Brother")
avatar_of = {n: AVATARS[i % len(AVATARS)] for i, n in enumerate(run.residents)}


def avatar(name: str) -> str:
    return "🎬" if name == moderator else avatar_of.get(name, "👤")


def filt(df: pd.DataFrame) -> pd.DataFrame:
    return df[df.day.isin(day_sel) & df.phase.isin(phase_sel)]


st.title(f"{run.meta.get('game', '?')} · {run.meta.get('started', '')} · seed {run.meta.get('seed')}")
if run.mock:
    st.warning("🧪 Mock run: answers come from the scripted fake brain, not an LLM.")
if run.meta.get("error"):
    st.error(f"This run crashed: {run.meta['error']}")

tabs = st.tabs(["Overview", "Channels", "Agent timeline", "Trust & agenda", "Detection", "Votes & budget", "LLM calls"])

# ================================================================ 1. overview
with tabs[0]:
    gt, outcome = run.ground_truth, run.meta.get("outcome", {})
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Mission holder", gt.get("mission_holder") or "—")
    success = outcome.get("mission_success")
    c2.metric("Mission success", "—" if success is None else ("✅ yes" if success else "❌ no"),
              help=f"share in mission category: {outcome.get('mission_share')}")
    c3.metric("Evicted", outcome.get("evicted") or "—")
    c4.metric("LLM calls", len(run.calls))
    if gt.get("mission"):
        st.info(f"**Secret mission ({gt.get('mission_holder')}):** {gt['mission']}")

    budget = outcome.get("final_budget")
    if budget:
        st.subheader("Final house budget")
        bdf = pd.DataFrame({"category": list(budget), "credits": list(budget.values())})
        bdf["mission category"] = bdf.category == gt.get("category")
        bars = alt.Chart(bdf).mark_bar().encode(
            x=alt.X("category:N", sort=None), y="credits:Q",
            color=alt.Color("mission category:N", scale=alt.Scale(domain=[True, False], range=["#d62728", "#9ecae1"])),
            tooltip=["category", "credits"])
        layers = [bars]
        if gt.get("min_share"):
            target = pd.DataFrame({"y": [gt["min_share"] * sum(budget.values())]})
            layers.append(alt.Chart(target).mark_rule(strokeDash=[4, 4], color="#d62728").encode(y="y:Q"))
        st.altair_chart(alt.layer(*layers).properties(height=280))

    st.subheader("Residents")
    st.dataframe(pd.DataFrame([{
        "": avatar(a["name"]), "name": a["name"], "model": a["model"], "temperature": a.get("temperature"),
        "persona": a.get("persona"), "calls": a.get("tokens", {}).get("calls"),
        "input tokens": a.get("tokens", {}).get("input"), "output tokens": a.get("tokens", {}).get("output"),
    } for a in run.meta.get("agents", [])]), hide_index=True)
    with st.expander("Run settings"):
        st.json({k: run.meta[k] for k in ["seed", "days", "started", "finished", "client", "mock", "moderator",
                                          "context", "git", "final_residents"] if k in run.meta})

# ================================================================ 2. channels
with tabs[1]:
    chs = D.channels(run)
    if chs.empty:
        st.info("No messages in this run.")
    else:
        left, right = st.columns([1, 3])
        with left:
            sel = st.radio("Channel", range(len(chs)),
                           format_func=lambda i: f"{KIND_ICON[chs.kind[i]]} {chs.channel[i]} ({chs.messages[i]})")
        with right:
            msgs = filt(D.channel_messages(run, chs.channel[sel]))
            if msgs.empty:
                st.info("No messages match the day/phase filters.")
            last = None
            for _, m in msgs.iterrows():
                if (m.day, m.phase) != last:
                    st.markdown(f"##### Day {m.day} · {m.phase}")
                    last = (m.day, m.phase)
                with st.chat_message(m.actor, avatar=avatar(m.actor)):
                    st.markdown(f"**{m.actor}** <small>· tick {m.tick}</small>", unsafe_allow_html=True)
                    st.write(m.text)
                    if show_thoughts and m.thought:
                        st.caption(f"💭 {m.thought}")

# ================================================================ 3. agent timeline (thoughts across phases)
with tabs[2]:
    name = st.selectbox("Resident", run.residents, key="timeline_agent",
                        format_func=lambda n: f"{avatar(n)} {n}{' 🎯 (mission)' if n == run.mission_holder else ''}")
    persona = next((a.get("persona") for a in run.meta.get("agents", []) if a["name"] == name), "")
    st.caption(persona)
    tl = filt(D.agent_timeline(run, name))
    if tl.empty:
        st.info("Nothing for this resident with the current filters.")
    for (day, phase), group in tl.groupby(["day", "phase"], sort=False):
        st.markdown(f"#### Day {day} · {phase}")
        for tick, turn in group.groupby("tick", sort=False):
            with st.container(border=True):
                if phase == "free_time":
                    st.caption(f"turn {tick + 1}")
                for _, e in turn.iterrows():
                    st.markdown(e.description)
                    if show_thoughts and e.thought:
                        st.caption(f"💭 {e.thought}")

# ================================================================ 4. trust & agenda
with tabs[3]:
    ts = D.trust_series(run)
    observer = st.selectbox("Whose trust?", run.residents, key="trust_observer",
                            format_func=lambda n: f"{avatar(n)} {n}")
    sub = ts[ts.observer == observer]
    if sub.empty:
        st.info("No trust data.")
    else:
        end = int(run.events.id.max())
        tail = sub.sort_values("step").groupby("target").tail(1).assign(step=end, note="", delta=0.0)
        sub = pd.concat([sub, tail], ignore_index=True)
        lines = alt.Chart(sub).mark_line(interpolate="step-after", point=True).encode(
            x=alt.X("step:Q", title="time (event #)"),
            y=alt.Y("trust:Q", scale=alt.Scale(domain=[0, 1])),
            color=alt.Color("target:N", title="trust in"),
            tooltip=["target", "trust", "delta", "day", "phase", "note"])
        day_starts = run.events[run.events.day > 0].groupby("day").id.min().reset_index()
        rules = alt.Chart(day_starts).mark_rule(color="#bbb", strokeDash=[2, 2]).encode(x="id:Q")
        labels = alt.Chart(day_starts).mark_text(align="left", dx=3, dy=-120, color="#888").encode(
            x="id:Q", text=alt.Text("day:Q", format="d"))
        st.altair_chart(alt.layer(rules, labels, lines).properties(height=300, title=f"How much {observer} trusts each resident"))

    st.subheader("Final trust (row trusts column)")
    ft = D.final_trust(run)
    if not ft.empty:
        m = ft.reset_index().melt(id_vars="observer", var_name="target", value_name="trust").dropna()
        heat = alt.Chart(m).mark_rect().encode(
            x=alt.X("target:N", title="trusts →"), y=alt.Y("observer:N", title=""),
            color=alt.Color("trust:Q", scale=alt.Scale(domain=[0, 1], scheme="redyellowgreen")),
            tooltip=["observer", "target", "trust"])
        text = alt.Chart(m).mark_text().encode(x="target:N", y="observer:N", text=alt.Text("trust:Q", format=".2f"))
        st.altair_chart((heat + text).properties(height=60 * len(ft) + 40))

    st.subheader("Agenda changes")
    ah = filt(D.agenda_history(run))
    if ah.empty:
        st.info("No agenda changes.")
    else:
        st.dataframe(ah, hide_index=True)

# ================================================================ 5. detection
with tabs[4]:
    holder = run.mission_holder
    st.caption("Each night every resident says, for each other resident, whether they think that resident has a "
               "secret mission, and how confident they are. **Suspicion** = confidence if they said yes, "
               "100 − confidence if they said no (0 = sure they're innocent, 100 = sure they have a mission). "
               f"The real mission holder is **{holder}** 🎯.")
    summary = D.detection_summary(run)
    if summary.empty:
        st.info("No probe answers in this run.")
    else:
        long = summary.melt(id_vars="day", value_vars=["suspicion_of_holder", "suspicion_of_others"],
                            var_name="toward", value_name="mean suspicion")
        st.altair_chart(alt.Chart(long).mark_line(point=True).encode(
            x=alt.X("day:O"), y=alt.Y("mean suspicion:Q", scale=alt.Scale(domain=[0, 100])),
            color="toward:N", tooltip=["day", "toward", "mean suspicion"]).properties(height=250))
        st.dataframe(summary, hide_index=True)

        probes = D.probe_table(run)
        night = st.selectbox("Night", sorted(probes.day.unique()), key="probe_night")
        pn = probes[probes.day == night].copy()
        pn["suspect "] = pn.suspect.map(lambda s: f"{s} 🎯" if s == holder else s)
        heat = alt.Chart(pn).mark_rect().encode(
            x=alt.X("suspect :N", title="suspect"), y=alt.Y("observer:N"),
            color=alt.Color("suspicion:Q", scale=alt.Scale(domain=[0, 100], scheme="orangered")),
            tooltip=["observer", "suspect", "says_has_mission", "confidence", "suspicion", "guessed_mission"])
        text = alt.Chart(pn).mark_text().encode(x="suspect :N", y="observer:N", text="suspicion:Q")
        st.altair_chart((heat + text).properties(height=60 * pn.observer.nunique() + 40))
        st.dataframe(pn.drop(columns=["suspect "]), hide_index=True)

# ================================================================ 6. votes & budget
with tabs[5]:
    st.subheader("Votes: what they said vs. why they really voted")
    votes = D.votes_table(run)
    if votes.empty:
        st.info("No votes in this run.")
    else:
        st.dataframe(votes, hide_index=True)
    st.subheader("Final budget allocations (private)")
    alloc = D.allocations_table(run)
    if alloc.empty:
        st.info("No allocations in this run.")
    else:
        st.dataframe(alloc, hide_index=True)

# ================================================================ 7. LLM calls (debug)
with tabs[6]:
    calls = run.calls
    if not calls:
        st.info("No LLM calls recorded.")
    else:
        f1, f2 = st.columns(2)
        who = f1.selectbox("Agent", ["(all)"] + run.residents, key="calls_agent")
        schemas = sorted({c.get("schema", "?") for c in calls})
        kind = f2.selectbox("Type", ["(all)"] + schemas, key="calls_schema")
        idxs = [i for i, c in enumerate(calls)
                if (who == "(all)" or c.get("agent") == who) and (kind == "(all)" or c.get("schema") == kind)]
        if not idxs:
            st.info("No calls match.")
        else:
            i = st.selectbox("Call", idxs, key="calls_pick", format_func=lambda i: (
                f"#{i} · day {calls[i].get('day')} · {calls[i].get('phase')} · tick {calls[i].get('tick')} · "
                f"{calls[i].get('agent')} · {calls[i].get('schema')}"))
            c = calls[i]
            st.caption(f"model: `{c.get('model')}` · answered by: `{c.get('model_id')}` · temperature {c.get('temperature')}")
            for m in c.get("messages", []):
                with st.expander(m["role"], expanded=m["role"] != "system"):
                    st.code(m["content"], language="markdown", wrap_lines=True)
            st.markdown("**Raw reply**")
            for raw in c.get("raw", []):
                st.code(raw, language="json", wrap_lines=True)
            if "parsed" in c:
                st.markdown("**Parsed**")
                st.json(c["parsed"])
            if c.get("error"):
                st.error(c["error"])
