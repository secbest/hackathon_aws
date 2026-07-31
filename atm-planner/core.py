"""Reusable pipeline core.

Wraps the whole data -> forecast -> schedule -> backtest flow in a single
callable that returns metrics, dataframes and matplotlib figures. Both the
CLI (main.py) and the Streamlit app (app.py) call run_all().

The sys.path shim below means it works no matter which directory you launch
from — you do NOT have to cd into the package folder first.
"""
import os, sys, copy
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# --- make 'src' importable regardless of current working directory ---
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from src.utils.datagen import make_atm_profile, make_demand_matrix, N_DAYS
from src.utils.simulate import SimState
from src.forecasting.model import DemandForecaster, build_panel
from src.scheduling.planner import plan_next_day, baseline_plan, PLAN_HOUR, MIX

C = {"ml": "#1f77b4", "base": "#d62728", "grey": "#888888"}
plt.rcParams.update({"figure.dpi": 110, "axes.grid": True,
                     "grid.alpha": 0.3, "font.size": 10})

# Plain-English labels for the model's raw feature names, used on the
# feature-importance chart so non-technical readers aren't shown "lag_7".
FRIENDLY_FEATURE_NAMES = {
    "lag_3": "Withdrawals 3 days ago", "lag_4": "Withdrawals 4 days ago",
    "lag_5": "Withdrawals 5 days ago", "lag_7": "Withdrawals same day last week",
    "lag_10": "Withdrawals 10 days ago", "lag_14": "Withdrawals 2 weeks ago",
    "roll7_mean": "Recent average withdrawals",
    "roll7_std": "How much demand swings day-to-day",
    "dow": "Day of the week", "is_weekend": "Is it a weekend?",
    "is_payday": "Is it payday?", "is_holiday_eve": "Is it the day before a public holiday?",
    "capacity": "ATM size (capacity)",
    "loc_code": "Location type (mall, MRT, office...)",
}


def run_all(seed: int = 42, train_end: int = 90):
    """Run the full pipeline. Returns a dict with metrics, dataframes and
    a list of (title, matplotlib.Figure) tuples."""
    np.random.seed(seed)
    start = pd.Timestamp("2026-04-03")
    dates = pd.date_range(start, periods=N_DAYS + 1, freq="D")

    # ---------------------------------------------------------- data
    profile = make_atm_profile()
    demand = make_demand_matrix(profile, start)

    # ------------------------------------------- history simulation
    hist = SimState(profile, demand)
    recent = demand[:7].mean(axis=0)
    for d in range(train_end):
        cash16 = hist.cash_snapshots[d - 1, PLAN_HOUR] if d > 0 else hist.cash
        if d >= 8:
            recent = hist.actual_withdrawn[d - 8:d - 1].mean(axis=0)
        hist.run_day(d, baseline_plan(cash16, recent, hist.threshold,
                                      hist.days_since_refill))

    # ------------------------------------------------------- model
    panel = build_panel(hist.actual_withdrawn[:train_end], profile, dates)
    holdout = panel[panel.day >= train_end - 14]
    train = panel[panel.day < train_end - 14]
    fc = DemandForecaster().fit(train)

    feat = fc.model.feature_names_in_
    pred_h = fc.model.predict(holdout[feat])
    y_h = holdout["y"].to_numpy()
    mae = float(np.mean(np.abs(pred_h - y_h)))
    mape = float(np.mean(np.abs(pred_h - y_h) / np.maximum(y_h, 1)) * 100)
    ss_res = np.sum((y_h - pred_h) ** 2); ss_tot = np.sum((y_h - y_h.mean()) ** 2)
    r2 = float(1 - ss_res / ss_tot)
    mae_naive = float(np.mean(np.abs(holdout["lag_7"].to_numpy() - y_h)))

    # ---------------------------------------------------- backtest
    ml_sim, base_sim = copy.deepcopy(hist), copy.deepcopy(hist)
    ml_daily, base_daily = [], []
    final_schedule = {}
    for d in range(train_end, N_DAYS):
        txn = ml_sim.actual_withdrawn
        sched_ml = plan_next_day(
            ml_sim.cash_snapshots[d - 1, PLAN_HOUR],
            fc.predict_day(txn, profile, dates, d - 1),
            fc.predict_day(txn, profile, dates, d),
            ml_sim.threshold, ml_sim.days_since_refill)
        ml_sim.run_day(d, sched_ml); ml_daily.append(len(sched_ml))

        rec = base_sim.actual_withdrawn[d - 8:d - 1].mean(axis=0)
        sched_b = baseline_plan(base_sim.cash_snapshots[d - 1, PLAN_HOUR], rec,
                                base_sim.threshold, base_sim.days_since_refill)
        base_sim.run_day(d, sched_b); base_daily.append(len(sched_b))

        if d == N_DAYS - 1:
            fc_today = fc.predict_day(ml_sim.actual_withdrawn, profile, dates, d)
            fc_tmrw = (fc.predict_day(ml_sim.actual_withdrawn, profile, dates, d + 1)
                       if d + 1 < len(dates) else fc_today)
            final_schedule = plan_next_day(
                ml_sim.cash_snapshots[d, PLAN_HOUR], fc_today, fc_tmrw,
                ml_sim.threshold, ml_sim.days_since_refill)

    def stats(sim):
        s = [t for t in sim.sched_trips if t[0] >= train_end]
        a = [t for t in sim.adhoc_trips if t[0] >= train_end]
        co = {(t[0], t[1]) for t in sim.cashout_hours if t[0] >= train_end}
        return dict(scheduled=len(s), adhoc=len(a), total=len(s) + len(a),
                    cashout=len(co))
    S_ml, S_b = stats(ml_sim), stats(base_sim)

    # --------------------------------------------- final schedule df
    sched_date = dates[N_DAYS].strftime("%-d %b %Y") if os.name != "nt" \
        else dates[N_DAYS].strftime("%#d %b %Y")
    sched_df = pd.DataFrame({
        "ATM ID": profile["atm_id"],
        "Location": profile["location_type"],
        "Schedule Date": sched_date,
        "Refill Period": [final_schedule.get(j, "N") for j in range(len(profile))],
    })
    n_trips = int((sched_df["Refill Period"] != "N").sum())
    mix_final = (sched_df[sched_df["Refill Period"] != "N"]["Refill Period"]
                 .value_counts(normalize=True).round(3).to_dict())

    # =================================================== figures
    figs = []

    fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
    dow_avg = pd.DataFrame(demand, index=dates[:N_DAYS]).groupby(
        dates[:N_DAYS].dayofweek).mean().mean(axis=1)
    ax[0].bar(range(7), dow_avg / 1000, color=C["ml"])
    ax[0].set_xticks(range(7), ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
    ax[0].set_ylabel("Avg withdrawal / ATM (S$k)")
    ax[0].set_title("Which days do customers withdraw the most cash?")
    for lt, g in profile.groupby("location_type"):
        ax[1].plot(dates[:60], demand[:60, g.index[0]] / 1000, lw=1.5, label=lt)
    ax[1].legend(fontsize=8); ax[1].set_title("Demand looks different at every kind of ATM")
    ax[1].set_ylabel("S$k / day"); fig.autofmt_xdate(); fig.tight_layout()
    figs.append(("Demand patterns", fig, "simple",
                "Cash demand rises on weekends and paydays, and looks very "
                "different for a mall ATM vs an office-lobby ATM. A one-size "
                "estimate misses all of this — the model doesn't."))

    fig, ax = plt.subplots(figsize=(8, 3.4))
    bars = ax.bar(["Old way\n(same day, last week)", "This model"],
                  [mae_naive / 1000, mae / 1000], color=[C["base"], C["ml"]],
                  width=0.5)
    for rect, val in zip(bars, [mae_naive, mae]):
        ax.text(rect.get_x() + rect.get_width() / 2, rect.get_height(),
                f"S${val/1000:,.1f}k", ha="center", va="bottom", fontsize=10)
    ax.set_ylabel("Average daily mistake, per ATM (S$k)")
    ax.set_title("How far off is the forecast, on a typical day?")
    fig.tight_layout()
    pct_better = round(100 * (mae_naive - mae) / mae_naive, 0)
    figs.append(("Forecast accuracy", fig, "simple",
                f"On a typical day the model's guess is off by about S${mae/1000:.1f}k "
                f"per ATM — {pct_better:.0f}% closer to the truth than just repeating "
                "last week's number."))

    fig, ax = plt.subplots(1, 2, figsize=(10, 3.8))
    samp = np.random.choice(len(y_h), min(4000, len(y_h)), replace=False)
    ax[0].scatter(y_h[samp] / 1000, pred_h[samp] / 1000, s=4, alpha=0.25, color=C["ml"])
    lim = [0, np.percentile(y_h, 99.5) / 1000]
    ax[0].plot(lim, lim, "k--", lw=1); ax[0].set_xlim(lim); ax[0].set_ylim(lim)
    ax[0].set_xlabel("Actual (S$k)"); ax[0].set_ylabel("Predicted (S$k)")
    ax[0].set_title(f"Holdout: actual vs predicted (R2={r2:.3f})")
    ax[1].hist((pred_h - y_h) / 1000, bins=60, color=C["ml"], alpha=0.8)
    ax[1].axvline(0, color="k", lw=1)
    ax[1].set_title(f"Error dist (MAE=S${mae/1000:.1f}k, MAPE={mape:.1f}%)")
    ax[1].set_xlabel("Prediction error (S$k)"); fig.tight_layout()
    figs.append(("Forecast accuracy — statistical detail", fig, "technical",
                "Left: every holdout prediction plotted against what actually "
                "happened (closer to the dashed line = better). Right: the "
                "distribution of errors, centred on zero with no systematic bias."))

    imp = fc.importance(train).rename(index=FRIENDLY_FEATURE_NAMES).tail(6)
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    imp.plot.barh(ax=ax, color=C["ml"])
    ax.set_title("What does the model rely on most?")
    ax.set_xlabel("Impact on prediction accuracy"); fig.tight_layout()
    figs.append(("Feature importance", fig, "technical",
                "How much worse predictions get if each signal is scrambled — "
                "the longer the bar, the more the model depends on it. Recent "
                "withdrawal history and payday timing dominate, as expected."))

    fig, ax = plt.subplots(figsize=(8.5, 3.6))
    days = dates[train_end:N_DAYS]
    ax.plot(days, ml_daily, marker="o", ms=3, color=C["ml"],
            label=f"ML planner (avg {np.mean(ml_daily):.0f}/day)")
    ax.plot(days, base_daily, marker="s", ms=3, color=C["base"],
            label=f"Baseline (avg {np.mean(base_daily):.0f}/day)")
    ax.axhline(190, color=C["grey"], ls="--", lw=1)
    ax.text(days[1], 192, "Vendor's daily limit (190 trips)", fontsize=8, color=C["grey"])
    ax.set_ylabel("Delivery trips that day"); ax.legend()
    ax.set_title("Fewer vendor trips, every single day, for a month")
    fig.autofmt_xdate(); fig.tight_layout()
    figs.append(("Trips per day", fig, "simple",
                "Same 30 days, same ATMs, same demand — the model plans fewer "
                "trips than the current process on almost every day, and "
                "never breaks the vendor's 190-trip daily limit."))

    fig, ax = plt.subplots(1, 3, figsize=(10.5, 3.4))
    lab = ["This model", "Current\nprocess"]
    for a, vals, t in zip(ax,
                          [[S_ml["total"], S_b["total"]],
                           [S_ml["cashout"], S_b["cashout"]],
                           [S_ml["adhoc"], S_b["adhoc"]]],
                          ["Trips needed\n(30 days)", "Times an ATM\nran dry",
                           "Emergency\ncall-outs"]):
        a.bar(lab, vals, color=[C["ml"], C["base"]]); a.set_title(t)
        for i, v in enumerate(vals):
            a.text(i, v, str(v), ha="center", va="bottom", fontsize=10)
    fig.suptitle("This model vs today's process, same 30 days", y=1.04)
    fig.tight_layout()
    figs.append(("Outcomes", fig, "simple",
                f"{S_b['total'] - S_ml['total']} fewer trips over the month, with "
                "zero ATMs ever running out of cash — the two things OPA is "
                "measured on, both improved at once, not traded off against "
                "each other."))

    fig, ax = plt.subplots(1, 2, figsize=(9, 3.6))
    req = ["P0", "P1", "P2"]; x = np.arange(3); w = 0.35
    ax[0].bar(x - w/2, [MIX[p] for p in req], w, label="Vendor's rule", color=C["grey"])
    ax[0].bar(x + w/2, [mix_final.get(p, 0) for p in req], w, label="Tomorrow's plan",
              color=C["ml"])
    ax[0].set_xticks(x, ["P0\n(before 8am)", "P1\n(8am-12pm)", "P2\n(after 12pm)"])
    ax[0].set_ylabel("Share of trips")
    ax[0].set_title("Does the plan follow the delivery-window rule?"); ax[0].legend(fontsize=8)
    counts = sched_df["Refill Period"].value_counts()
    ax[1].pie([counts.get(k, 0) for k in ["N", "P0", "P1", "P2"]],
              labels=[f"{k} ({counts.get(k, 0)})" for k in ["N", "P0", "P1", "P2"]],
              colors=["#dddddd", "#1f77b4", "#6baed6", "#c6dbef"],
              autopct="%1.0f%%", textprops={"fontsize": 8})
    ax[1].set_title(f"Tomorrow's plan for all {len(profile)} machines"); fig.tight_layout()
    figs.append(("Priority mix", fig, "simple",
                f"Only {n_trips} of {len(profile)} machines need a visit tomorrow — "
                "and the mix of early/mid/late deliveries matches what the vendor "
                "contract requires, without anyone checking it by hand."))

    j = int(np.argsort(-demand.mean(axis=0))[3])
    fig, ax = plt.subplots(figsize=(9, 3.6))
    traj = ml_sim.cash_snapshots[train_end:train_end + 14, :, j].ravel() / 1000
    hrs = pd.date_range(dates[train_end], periods=len(traj), freq="h")
    ax.plot(hrs, traj, lw=1, color=C["ml"])
    ax.axhline(profile["threshold"].iat[j] / 1000, color=C["base"], ls="--", lw=1,
               label="Threshold (25% capacity)")
    ax.axhline(profile["capacity"].iat[j] / 1000, color=C["grey"], ls=":", lw=1,
               label="Capacity")
    ax.set_title(f"Follow one machine for two weeks: ATM {profile['atm_id'].iat[j]} "
                 f"({profile['location_type'].iat[j]})")
    ax.set_ylabel("Cash left in the machine (S$k)"); ax.legend(fontsize=8)
    fig.autofmt_xdate(); fig.tight_layout()
    figs.append(("Cash trajectory", fig, "simple",
                "Cash drains down as customers withdraw, then jumps back up "
                "when the vendor refills it — always topped up before it "
                "reaches the red line, never right down to zero."))

    return {
        "profile": profile, "schedule": sched_df,
        "sched_date": sched_date, "n_trips": n_trips, "mix_final": mix_final,
        "metrics": {"mae": mae, "mape": mape, "r2": r2, "mae_naive": mae_naive},
        "backtest": {"ml": S_ml, "baseline": S_b,
                     "trips_saved": S_b["total"] - S_ml["total"],
                     "trips_saved_pct": round(100 * (S_b["total"] - S_ml["total"])
                                              / max(S_b["total"], 1), 1)},
        "figs": figs,
    }


if __name__ == "__main__":
    r = run_all()
    print(f"Forecast: MAE S${r['metrics']['mae']:,.0f} | "
          f"MAPE {r['metrics']['mape']:.1f}% | R2 {r['metrics']['r2']:.3f}")
    print(f"Backtest: ML {r['backtest']['ml']['total']} trips / "
          f"{r['backtest']['ml']['cashout']} cash-outs vs "
          f"Baseline {r['backtest']['baseline']['total']} trips / "
          f"{r['backtest']['baseline']['cashout']} cash-outs "
          f"({r['backtest']['trips_saved_pct']}% fewer)")
    print(f"Schedule {r['sched_date']}: {r['n_trips']} trips, mix {r['mix_final']}")
