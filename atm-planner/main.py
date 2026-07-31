"""End-to-end pipeline: data -> forecast -> schedule -> backtest -> outputs."""
import copy, json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.utils.datagen import (make_atm_profile, make_demand_matrix,
                               N_DAYS, HOURLY_PROFILE)
from src.utils.simulate import SimState
from src.forecasting.model import DemandForecaster, build_panel
from src.scheduling.planner import plan_next_day, baseline_plan, PLAN_HOUR, MIX

OUT = "output"
START = pd.Timestamp("2026-04-03")
DATES = pd.date_range(START, periods=N_DAYS + 1, freq="D")
TRAIN_END = 90                       # days 0..89 history, 90..119 backtest
np.random.seed(42)

C = {"ml": "#1f77b4", "base": "#d62728", "grey": "#888888"}
plt.rcParams.update({"figure.dpi": 130, "axes.grid": True,
                     "grid.alpha": 0.3, "font.size": 9})

# ------------------------------------------------------------------ data
profile = make_atm_profile()
demand = make_demand_matrix(profile, START)
profile.to_csv("data/atm_profile.csv", index=False)
print(f"[data] {len(profile)} ATMs | {N_DAYS} days simulated demand")

# --------------------------------------------------- history simulation
hist = SimState(profile, demand)
recent = demand[:7].mean(axis=0)     # bootstrap demand estimate
for d in range(TRAIN_END):
    cash16 = hist.cash_snapshots[d - 1, PLAN_HOUR] if d > 0 else hist.cash
    if d >= 8:
        recent = hist.actual_withdrawn[d - 8:d - 1].mean(axis=0)
    sched = baseline_plan(cash16, recent, hist.threshold, hist.days_since_refill)
    hist.run_day(d, sched)
print(f"[history] {len(hist.sched_trips)} scheduled + {len(hist.adhoc_trips)} ad-hoc trips over {TRAIN_END} days")

# ------------------------------------------------------------- training
txn_hist = hist.actual_withdrawn.copy()          # this is the 'ATM Txn' dataset
panel = build_panel(txn_hist[:TRAIN_END], profile, DATES)
holdout = panel[panel.day >= TRAIN_END - 14]
train = panel[panel.day < TRAIN_END - 14]
fc = DemandForecaster().fit(train)

pred_h = fc.model.predict(holdout[[c for c in holdout.columns if c not in ("day", "atm", "y")]][fc.model.feature_names_in_])
y_h = holdout["y"].to_numpy()
mae = float(np.mean(np.abs(pred_h - y_h)))
mape = float(np.mean(np.abs(pred_h - y_h) / np.maximum(y_h, 1)) * 100)
ss_res = np.sum((y_h - pred_h) ** 2); ss_tot = np.sum((y_h - y_h.mean()) ** 2)
r2 = float(1 - ss_res / ss_tot)
naive = holdout["lag_7"].to_numpy()
mae_naive = float(np.mean(np.abs(naive - y_h)))
print(f"[model] holdout MAE S${mae:,.0f} | MAPE {mape:.1f}% | R2 {r2:.3f} | naive-lag7 MAE S${mae_naive:,.0f}")

# ------------------------------------------------------------- backtest
def branch(state):  # deep copy of sim state at day TRAIN_END
    return copy.deepcopy(state)

ml_sim, base_sim = branch(hist), branch(hist)
ml_daily, base_daily = [], []
final_schedule = None

for d in range(TRAIN_END, N_DAYS):
    # ---------- ML policy: plan for day d was made on day d-1 ----------
    txn_ml = ml_sim.actual_withdrawn
    cash16 = ml_sim.cash_snapshots[d - 1, PLAN_HOUR]
    fc_today = fc.predict_day(txn_ml, profile, DATES, d - 1)   # rest of planning day
    fc_tmrw = fc.predict_day(txn_ml, profile, DATES, d)
    sched_ml = plan_next_day(cash16, fc_today, fc_tmrw,
                             ml_sim.threshold, ml_sim.days_since_refill)
    ml_sim.run_day(d, sched_ml)
    ml_daily.append(len(sched_ml))

    # ---------- baseline policy ----------
    cash16b = base_sim.cash_snapshots[d - 1, PLAN_HOUR]
    recent = base_sim.actual_withdrawn[d - 8:d - 1].mean(axis=0)
    sched_b = baseline_plan(cash16b, recent, base_sim.threshold,
                            base_sim.days_since_refill)
    base_sim.run_day(d, sched_b)
    base_daily.append(len(sched_b))

    if d == N_DAYS - 1:              # tomorrow's real deliverable
        fc_today = fc.predict_day(ml_sim.actual_withdrawn, profile, DATES, d)
        fc_tmrw = fc.predict_day(ml_sim.actual_withdrawn, profile, DATES, d + 1) \
            if d + 1 < len(DATES) else fc_today
        final_schedule = plan_next_day(
            ml_sim.cash_snapshots[d, PLAN_HOUR], fc_today, fc_tmrw,
            ml_sim.threshold, ml_sim.days_since_refill)

TEST_DAYS = N_DAYS - TRAIN_END

def stats(sim):
    s = [t for t in sim.sched_trips if t[0] >= TRAIN_END]
    a = [t for t in sim.adhoc_trips if t[0] >= TRAIN_END]
    co = [t for t in sim.cashout_hours if t[0] >= TRAIN_END]
    co_incidents = len({(t[0], t[1]) for t in co})
    lost = sum(t[3] for t in co)
    mix = pd.Series([t[2] for t in s]).value_counts(normalize=True).to_dict()
    return dict(scheduled=len(s), adhoc=len(a), total=len(s) + len(a),
                cashout_incidents=co_incidents, cashout_hours=len(co),
                lost_demand=float(lost), mix=mix)

S_ml, S_b = stats(ml_sim), stats(base_sim)
res_ml = np.mean([hist.capacity.mean()]) # placeholder unused
avg_res_ml = float(np.mean(ml_sim.residual_cleared[-S_ml["total"]:]))
avg_res_b = float(np.mean(base_sim.residual_cleared[-S_b["total"]:]))

print(f"[backtest {TEST_DAYS}d] ML: {S_ml['total']} trips, {S_ml['cashout_incidents']} cash-outs | "
      f"Baseline: {S_b['total']} trips, {S_b['cashout_incidents']} cash-outs")

# ------------------------------------------------- final schedule CSV
import os
sched_date = DATES[N_DAYS].strftime("%#d %b %Y" if os.name == "nt" else "%-d %b %Y")
rows = []
for j in range(len(profile)):
    rows.append({"ATM ID": profile["atm_id"].iat[j],
                 "Schedule Date": sched_date,
                 "Refill Period": final_schedule.get(j, "N")})
sched_df = pd.DataFrame(rows)
csv_path = f"{OUT}/schedule_{DATES[N_DAYS].date()}.csv"
sched_df.to_csv(csv_path, index=False)
n_trips = (sched_df["Refill Period"] != "N").sum()
mix_final = sched_df[sched_df["Refill Period"] != "N"]["Refill Period"] \
    .value_counts(normalize=True).round(3).to_dict()
print(f"[schedule] {csv_path}: {n_trips} trips / {len(sched_df)} machines | mix {mix_final}")

# ============================================================== CHARTS
# 1. demand patterns
fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
dow_avg = pd.DataFrame(demand, index=DATES[:N_DAYS]).groupby(DATES[:N_DAYS].dayofweek).mean().mean(axis=1)
ax[0].bar(range(7), dow_avg / 1000, color=C["ml"])
ax[0].set_xticks(range(7), ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
ax[0].set_ylabel("Avg withdrawal / ATM (S$k)")
ax[0].set_title("Weekly seasonality of cash demand")
for lt, g in profile.groupby("location_type"):
    idx = g.index[:1]
    ax[1].plot(DATES[:60], demand[:60, idx[0]] / 1000, lw=1, label=lt)
ax[1].legend(fontsize=7); ax[1].set_title("Sample ATM demand by location type (60d)")
ax[1].set_ylabel("S$k / day"); fig.autofmt_xdate()
fig.tight_layout(); fig.savefig(f"{OUT}/01_demand_patterns.png"); plt.close(fig)

# 2. forecast accuracy
fig, ax = plt.subplots(1, 2, figsize=(10, 3.8))
samp = np.random.choice(len(y_h), 4000, replace=False)
ax[0].scatter(y_h[samp] / 1000, pred_h[samp] / 1000, s=4, alpha=0.25, color=C["ml"])
lim = [0, np.percentile(y_h, 99.5) / 1000]
ax[0].plot(lim, lim, "k--", lw=1); ax[0].set_xlim(lim); ax[0].set_ylim(lim)
ax[0].set_xlabel("Actual (S$k)"); ax[0].set_ylabel("Predicted (S$k)")
ax[0].set_title(f"Holdout: actual vs predicted  (R²={r2:.3f})")
err = (pred_h - y_h) / 1000
ax[1].hist(err, bins=60, color=C["ml"], alpha=0.8)
ax[1].axvline(0, color="k", lw=1)
ax[1].set_title(f"Error distribution  (MAE=S${mae/1000:.1f}k, MAPE={mape:.1f}%)")
ax[1].set_xlabel("Prediction error (S$k)")
fig.tight_layout(); fig.savefig(f"{OUT}/02_forecast_accuracy.png"); plt.close(fig)

# 3. feature importance
imp = fc.importance(train)
fig, ax = plt.subplots(figsize=(6.5, 3.6))
imp.plot.barh(ax=ax, color=C["ml"])
ax.set_title("Permutation feature importance (demand model)")
fig.tight_layout(); fig.savefig(f"{OUT}/03_feature_importance.png"); plt.close(fig)

# 4. trips per day ML vs baseline
fig, ax = plt.subplots(figsize=(8.5, 3.6))
days = DATES[TRAIN_END:N_DAYS]
ax.plot(days, ml_daily, marker="o", ms=3, color=C["ml"],
        label=f"ML planner (avg {np.mean(ml_daily):.0f}/day)")
ax.plot(days, base_daily, marker="s", ms=3, color=C["base"],
        label=f"Baseline (avg {np.mean(base_daily):.0f}/day)")
ax.axhline(190, color=C["grey"], ls="--", lw=1)
ax.text(days[1], 192, "190 trips/day cap", fontsize=7, color=C["grey"])
ax.set_ylabel("Scheduled trips"); ax.legend()
ax.set_title(f"30-day backtest: scheduled trips per day")
fig.autofmt_xdate()
fig.tight_layout(); fig.savefig(f"{OUT}/04_trips_per_day.png"); plt.close(fig)

# 5. outcomes comparison
fig, ax = plt.subplots(1, 3, figsize=(10.5, 3.4))
labels = ["ML planner", "Baseline"]
ax[0].bar(labels, [S_ml["total"], S_b["total"]], color=[C["ml"], C["base"]])
ax[0].set_title("Total trips (30d)\nscheduled + ad-hoc")
for i, v in enumerate([S_ml["total"], S_b["total"]]):
    ax[0].text(i, v, f"{v}", ha="center", va="bottom", fontsize=9)
ax[1].bar(labels, [S_ml["cashout_incidents"], S_b["cashout_incidents"]],
          color=[C["ml"], C["base"]])
ax[1].set_title("Cash-out incidents (30d)")
for i, v in enumerate([S_ml["cashout_incidents"], S_b["cashout_incidents"]]):
    ax[1].text(i, v, f"{v}", ha="center", va="bottom", fontsize=9)
ax[2].bar(labels, [S_ml["adhoc"], S_b["adhoc"]], color=[C["ml"], C["base"]])
ax[2].set_title("Ad-hoc (urgent) trips (30d)")
for i, v in enumerate([S_ml["adhoc"], S_b["adhoc"]]):
    ax[2].text(i, v, f"{v}", ha="center", va="bottom", fontsize=9)
fig.tight_layout(); fig.savefig(f"{OUT}/05_outcomes.png"); plt.close(fig)

# 6. priority mix of final schedule
fig, ax = plt.subplots(1, 2, figsize=(9, 3.6))
req = ["P0", "P1", "P2"]
actual_mix = [mix_final.get(p, 0) for p in req]
x = np.arange(3); w = 0.35
ax[0].bar(x - w/2, [MIX[p] for p in req], w, label="Required", color=C["grey"])
ax[0].bar(x + w/2, actual_mix, w, label="Schedule", color=C["ml"])
ax[0].set_xticks(x, req); ax[0].set_ylabel("Share of trips")
ax[0].set_title(f"Priority mix — {sched_date} schedule"); ax[0].legend()
counts = sched_df["Refill Period"].value_counts()
ax[1].pie([counts.get(k, 0) for k in ["N", "P0", "P1", "P2"]],
          labels=[f"N ({counts.get('N',0)})", f"P0 ({counts.get('P0',0)})",
                  f"P1 ({counts.get('P1',0)})", f"P2 ({counts.get('P2',0)})"],
          colors=["#dddddd", "#1f77b4", "#6baed6", "#c6dbef"],
          autopct="%1.0f%%", textprops={"fontsize": 8})
ax[1].set_title(f"All 350 machines — {sched_date}")
fig.tight_layout(); fig.savefig(f"{OUT}/06_priority_mix.png"); plt.close(fig)

# 7. example cash trajectory
j = int(np.argsort(-demand.mean(axis=0))[3])
fig, ax = plt.subplots(figsize=(9, 3.6))
traj = ml_sim.cash_snapshots[TRAIN_END:TRAIN_END + 14, :, j].ravel() / 1000
hrs = pd.date_range(DATES[TRAIN_END], periods=len(traj), freq="h")
ax.plot(hrs, traj, lw=1, color=C["ml"])
ax.axhline(profile["threshold"].iat[j] / 1000, color=C["base"], ls="--", lw=1,
           label="Threshold (25% capacity)")
ax.axhline(profile["capacity"].iat[j] / 1000, color=C["grey"], ls=":", lw=1,
           label="Capacity")
ax.set_title(f"ATM {profile['atm_id'].iat[j]} ({profile['location_type'].iat[j]}) — "
             f"hourly cash position under ML planner, 14 days")
ax.set_ylabel("Cash (S$k)"); ax.legend(fontsize=8); fig.autofmt_xdate()
fig.tight_layout(); fig.savefig(f"{OUT}/07_cash_trajectory.png"); plt.close(fig)

# ------------------------------------------------------------- report
report = {
    "forecast": {"holdout_MAE_SGD": round(mae), "holdout_MAPE_pct": round(mape, 1),
                 "holdout_R2": round(r2, 3), "naive_lag7_MAE_SGD": round(mae_naive)},
    "backtest_30d": {
        "ml": S_ml, "baseline": S_b,
        "trips_saved": S_b["total"] - S_ml["total"],
        "trips_saved_pct": round(100 * (S_b["total"] - S_ml["total"]) / S_b["total"], 1),
        "avg_residual_cleared_ml_SGD": round(avg_res_ml),
        "avg_residual_cleared_baseline_SGD": round(avg_res_b),
    },
    "final_schedule": {"date": sched_date, "machines": len(sched_df),
                       "trips": int(n_trips), "mix": mix_final,
                       "trip_cap_ok": bool(n_trips <= 190)},
}
with open(f"{OUT}/stats.json", "w") as f:
    json.dump(report, f, indent=2)
print(json.dumps(report, indent=2))
