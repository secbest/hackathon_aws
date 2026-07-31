"""Streamlit dashboard for the ATM Cash Replenishment Trip Planner.

Run with:   streamlit run app.py
(from inside the atm-planner folder — or from anywhere, the path shim in
core.py handles imports.)
"""
import os, sys
import streamlit as st

# make sibling modules importable no matter where streamlit is launched from
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import run_all

st.set_page_config(page_title="ATM Replenishment Planner", layout="wide",
                   page_icon="🏧")

st.title("🏧 ATM Cash Replenishment Trip Planner")
st.caption("UOB OPA hackathon — demand forecasting + constrained trip scheduling")

st.success(
    "**What makes this different:** most \"AI cash forecasting\" demos stop at a "
    "demand number. This tool goes all the way from forecast → cash-out risk → "
    "a vendor-ready schedule, obeys every rule in the vendor contract, and proves "
    "the result on a 30-day, apples-to-apples backtest against today's process — "
    "not just a model accuracy score."
)

with st.expander("🎯 The problem, broken down (not just \"cash forecasting is hard\")", expanded=False):
    p1, p2, p3 = st.columns(3)
    with p1:
        st.markdown("#### 📉 Forecasting on stale data")
        st.markdown(
            "Transaction data only arrives **2 days late (T-2)**, but tomorrow's "
            "schedule must be locked by **4:30pm today**. A \"same day, last week\" "
            "estimate misses the **~30% payday spike** and the fact that a mall ATM "
            "and an office-lobby ATM behave nothing alike — so today's process "
            "both over-visits some machines and under-visits others."
        )
    with p2:
        st.markdown("#### ⏱️ Deciding while half-blind")
        st.markdown(
            "The only real-time signal is the **4pm cash snapshot**. From that one "
            "reading, the plan has to project the rest of today *and* all of "
            "tomorrow to know which of **350 machines** will actually cross the "
            "**25%-of-capacity threshold** — not just which ones already look low "
            "right now."
        )
    with p3:
        st.markdown("#### 🧩 Packing 350 machines into 190 slots")
        st.markdown(
            "A perfect forecast is still useless if the schedule breaks the "
            "rules: **≤190 trips/day**, a fixed **65/25/10** P0/P1/P2 delivery-window "
            "mix, one visit per machine per day, and a hard **14-day forced-refill** "
            "rule. That's a constrained-packing problem — not something a "
            "spreadsheet sort can solve well by hand."
        )

with st.sidebar:
    st.header("Controls")
    seed = st.number_input("Random seed", 0, 9999, 42, 1,
                           help="Changes the synthetic demand realisation.")
    st.markdown("---")
    st.markdown("**Constraints enforced**")
    st.markdown("- ≤ 190 trips/day\n- P0/P1/P2 = 65/25/10\n"
                "- 1 refill per ATM per day\n- 14-day forced refill\n"
                "- Threshold = 25% of capacity")
    run = st.button("▶ Run planner", type="primary", use_container_width=True)


@st.cache_resource(show_spinner="Generating data, training model, backtesting…")
def compute(seed):
    return run_all(seed=int(seed))


if run or "res" not in st.session_state:
    st.session_state["res"] = compute(seed)
res = st.session_state["res"]

m, b = res["metrics"], res["backtest"]

st.subheader("Headline results")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Forecast MAPE", f"{m['mape']:.1f}%",
          help=f"MAE S${m['mae']:,.0f} vs naive S${m['mae_naive']:,.0f}")
c2.metric("Forecast R²", f"{m['r2']:.3f}")
c3.metric("Trips saved (30d)", f"{b['trips_saved']}",
          delta=f"-{b['trips_saved_pct']}% vs baseline", delta_color="inverse")
c4.metric("Cash-outs (30d)", f"{b['ml']['cashout']}",
          delta=f"baseline {b['baseline']['cashout']}", delta_color="off")

st.subheader(f"Tomorrow's schedule — {res['sched_date']}")
c1, c2, c3 = st.columns(3)
c1.metric("Machines", len(res["schedule"]))
c2.metric("Trips planned", res["n_trips"],
          delta="within 190 cap" if res["n_trips"] <= 190 else "OVER CAP")
c3.metric("Priority mix", " / ".join(
    f"{res['mix_final'].get(p, 0)*100:.0f}%" for p in ["P0", "P1", "P2"]))

tabs = st.tabs(["📋 Schedule", "📊 Charts", "🔍 Backtest detail"])

with tabs[0]:
    sched = res["schedule"]
    colf1, colf2 = st.columns([1, 1])
    period = colf1.multiselect("Refill Period", ["N", "P0", "P1", "P2"],
                               default=["P0", "P1", "P2"])
    locs = sorted(sched["Location"].unique())
    loc = colf2.multiselect("Location type", locs, default=locs)
    view = sched[sched["Refill Period"].isin(period) & sched["Location"].isin(loc)]
    st.dataframe(view, use_container_width=True, height=430, hide_index=True)
    st.download_button("⬇ Download schedule CSV",
                       sched.to_csv(index=False).encode(),
                       file_name=f"schedule_{res['sched_date'].replace(' ', '_')}.csv",
                       mime="text/csv")

with tabs[1]:
    simple_figs = [f for f in res["figs"] if f[2] == "simple"]
    tech_figs = [f for f in res["figs"] if f[2] == "technical"]

    for title, fig, _level, caption in simple_figs:
        st.markdown(f"**{title}**")
        st.pyplot(fig, use_container_width=True)
        st.caption(caption)
        st.divider()

    if tech_figs:
        with st.expander("🔬 Technical detail (model internals, for reviewers)"):
            for title, fig, _level, caption in tech_figs:
                st.markdown(f"**{title}**")
                st.pyplot(fig, use_container_width=True)
                st.caption(caption)
                st.divider()

with tabs[2]:
    st.write("**ML planner**", b["ml"])
    st.write("**Baseline (manual-style)**", b["baseline"])
    st.info(f"Over 30 days the ML planner used **{b['trips_saved']} fewer trips "
            f"({b['trips_saved_pct']}%)** than the baseline while keeping "
            f"cash-outs at {b['ml']['cashout']}.")
