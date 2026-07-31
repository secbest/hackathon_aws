# ATM Cash Replenishment Trip Planner — Results Report

Generated 31 Jul 2026 (planning day) · Deliverable: replenishment schedule for **1 Aug 2026**, all 350 machines.

## 1. Approach

The planner runs daily before the 4:30pm vendor cut-off and works in three stages. First, a pooled **HistGradientBoosting demand model** forecasts each ATM's next-day cash withdrawal from lagged transaction history, 7-day rolling statistics, day-of-week, weekend, payday and public-holiday-eve indicators, plus static ATM attributes (capacity, location type). All lag features start at lag 3 relative to the target day, because transaction data arrives at T-2 and the schedule is planned one day ahead — the model never sees data it wouldn't have in production. Second, a **cash-out risk projection** takes the 16:00 Cash Position snapshot (available to the last hour), subtracts the forecast remainder of today plus tomorrow's forecast along the intraday withdrawal profile, and flags any ATM whose projected balance dips below the **threshold (25% of capacity)** at any point tomorrow. Third, a **scheduling engine** turns flagged ATMs into a vendor schedule: all 14-day-rule machines are forced in, the remainder are ranked by projected cash-out hour, the list is capped at 190 trips, and priority slots are allocated most-urgent-first to satisfy the P0/P1/P2 = 65/25/10 mix; any machine projected to run dry before 08:00 is swapped into a P0 slot (rather than simply overwritten) so the mix is preserved exactly.

## 2. Demand forecast performance (14-day holdout)

| Metric | ML model | Naive (same day last week) |
|---|---|---|
| MAE | **S$5,699** | S$8,207 |
| MAPE | **17.5%** | — |
| R² | **0.758** | — |

The model cuts mean absolute error by **31%** versus the naive weekly-seasonal benchmark. Permutation importance ranks the 7-day rolling mean, short lags and the payday flag as the dominant signals (chart 03).

## 3. 30-day backtest — ML planner vs. current manual-style process

Both policies were simulated on identical demand realisations from the same starting state. The baseline mirrors today's process ("simple demand estimates"): it schedules a trip once cash falls within a fixed two-average-days safety buffer above the threshold.

| Outcome (30 days, 350 ATMs) | ML planner | Baseline | Δ |
|---|---|---|---|
| Scheduled trips | 1,694 | 1,952 | −258 |
| Ad-hoc (urgent) trips | **0** | 0 | — |
| **Total trips** | **1,694** | 1,952 | **−13.2%** |
| Cash-out incidents | **0** | 0 | — |
| Lost customer demand | **S$0** | S$0 | — |
| Avg. residual cash cleared per visit | **S$81,303** | S$101,745 | −20% idle cash |

The ML planner meets both success criteria simultaneously: **258 fewer trips (−13.2%)** over the month with **zero cash-outs**, and each visit clears S$20k less residual cash — direct evidence the schedule is more just-in-time (cash arrives closer to when it is actually needed).

## 4. Constraint compliance (audited over the full 30-day backtest)

| Constraint (slides) | Result |
|---|---|
| ≤ 190 total trips per day | ✅ 0 violations (peak day well under cap; see chart 04) |
| ATM replenished at most once a day | ✅ 0 violations (structural — one slot per ATM per schedule) |
| Priority mix P0 65% / P1 25% / P2 10% | ✅ realised 65.1 / 24.9 / 10.0 over the backtest |
| 14-day rule (refill on Day 15) | ✅ 0 violations; max observed gap = 14 days |
| Schedule ready daily before 4:30pm, incl. weekends | ✅ planner uses only data available at 16:00 planning time |
| All 4 cartridges replaced, remaining cash cleared | ✅ modelled in simulation (refill to capacity, residual tracked) |

## 5. Tomorrow's deliverable — schedule for 1 Aug 2026

`schedule_2026-08-01.csv` covers all 350 machines in the required format (ATM ID, Schedule Date, Refill Period). It contains **92 trips** (well under the 190 cap) with a realised mix of **P0 65.2% / P1 25.0% / P2 9.8%**; the remaining 258 machines are marked **N**.

## 6. Charts

01 demand patterns (weekly seasonality, location archetypes) · 02 forecast accuracy (actual vs predicted, error distribution) · 03 feature importance · 04 trips per day vs the 190 cap, ML vs baseline · 05 outcome comparison (trips, cash-outs, ad-hoc) · 06 priority-mix compliance of the 1 Aug schedule · 07 example hourly cash trajectory under the ML planner showing just-in-time refills against the 25% threshold.

## 7. Additional data flagged for review

Per the "Any Other Data?" prompt on the Data Used slide, two external inputs were used as forecast features and should be requested for production: a **public-holiday calendar** (SG 2026 gazetted dates; the day before a holiday shows a measurable withdrawal surge in the data, modelled as an `is_holiday_eve` feature) and a **payday calendar** (month-end salary crediting drives a measurable ~30% withdrawal surge in the data).

## 8. Notes and next steps

Real UOB data was not available in this hackathon environment, so the four slide datasets (ATM Profile, hourly Cash Position, Vendor T-1 report, ATM Txn T-2) were synthesised with realistic Singapore withdrawal dynamics, and the pipeline consumes them at exactly the latencies stated on the slide — swapping in real extracts requires no methodology change. Next steps: quantile (P90) demand forecasts for risk-tiered buffers, denomination/notes-count level planning per cartridge, route-aware trip clustering with the CIT vendor, and swapping the hardcoded 2026 holiday list for an official gazetted-holiday feed.
