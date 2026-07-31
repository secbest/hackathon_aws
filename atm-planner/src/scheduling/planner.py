"""Trip scheduling engine.

Planned today (by 4:30pm) for tomorrow, using:
  - Cash Position snapshot at 16:00 today (available 'last hour')
  - demand forecasts for the rest of today + tomorrow
  - days-since-last-replenishment from the Vendor report (T-1)

Constraints (Business Constraints panel of the slides):
  - <= 190 total trips per day
  - ATM replenished at most once a day (one slot per ATM by construction)
  - priority mix P0:65% | P1:25% | P2:10%
  - 14-day rule: machine un-replenished for 14 days MUST be refilled on day 15

Trigger (Operational Flow panel): ATM is scheduled if its projected cash
trajectory hits the threshold (25% of capacity) at any point tomorrow.
"""
import numpy as np
from ..utils.datagen import HOURLY_PROFILE

MAX_TRIPS = 190
MIX = {"P0": 0.65, "P1": 0.25, "P2": 0.10}
PLAN_HOUR = 16                     # snapshot used when planning at 4:30pm


def project_cashout_hour(cash_now, fc_today, fc_tomorrow, threshold):
    """Walk the hourly profile forward; return (hits_threshold, hour_hit)
    where hour_hit is the hour tomorrow the balance first dips below
    threshold (24 = never during tomorrow)."""
    bal = cash_now - fc_today * HOURLY_PROFILE[PLAN_HOUR + 1:].sum()
    for h in range(24):
        bal -= fc_tomorrow * HOURLY_PROFILE[h]
        if bal < threshold:
            return True, h
    return False, 24


def plan_next_day(cash_snapshot_16, fc_today, fc_tomorrow, threshold,
                  days_since_refill):
    """Return dict atm_index -> 'P0'|'P1'|'P2'."""
    n = len(cash_snapshot_16)
    need, urgency, forced = [], {}, set()

    for j in range(n):
        hits, hour = project_cashout_hour(
            cash_snapshot_16[j], fc_today[j], fc_tomorrow[j], threshold[j])
        must_14d = days_since_refill[j] >= 14          # refill on Day 15
        if hits or must_14d:
            need.append(j)
            urgency[j] = hour if hits else 24          # forced-but-healthy = least urgent
            if must_14d:
                forced.add(j)

    # ---- enforce <=190 cap: keep all 14-day-forced, then most urgent ----
    if len(need) > MAX_TRIPS:
        optional = sorted([j for j in need if j not in forced],
                          key=lambda j: urgency[j])
        keep = list(forced) + optional[: MAX_TRIPS - len(forced)]
        need = keep[:MAX_TRIPS]

    if not need:
        return {}

    # ---- allocate priority slots to satisfy the 65/25/10 mix ----
    n_trips = len(need)
    n_p0 = int(round(n_trips * MIX["P0"]))
    n_p1 = int(round(n_trips * MIX["P1"]))
    n_p0 = min(n_p0, n_trips)
    n_p1 = min(n_p1, n_trips - n_p0)

    ordered = sorted(need, key=lambda j: urgency[j])   # most urgent first
    schedule = {}
    for rank, j in enumerate(ordered):
        if rank < n_p0:
            schedule[j] = "P0"
        elif rank < n_p0 + n_p1:
            schedule[j] = "P1"
        else:
            schedule[j] = "P2"

    # safety: anything projected to run dry before its window opens (P0's
    # 0000-0800 window) must get P0. Swap with the least-urgent current P0
    # slot instead of just overwriting, so the 65/25/10 mix is preserved
    # exactly rather than merely approximated.
    urgent_not_p0 = [j for j in schedule if urgency[j] < 8 and schedule[j] != "P0"]
    p0_slots = sorted([j for j in schedule if schedule[j] == "P0"],
                      key=lambda j: -urgency[j])   # least urgent first
    for j in urgent_not_p0:
        swap = next((k for k in p0_slots if urgency[k] >= 8), None)
        if swap is None:
            break   # every P0 slot is itself urgent; mix trade-off unavoidable
        schedule[swap], schedule[j] = schedule[j], schedule[swap]
        p0_slots.remove(swap)
    return schedule


def baseline_plan(cash_snapshot_16, recent_avg_daily, threshold,
                  days_since_refill, buffer_days=2.0):
    """Manual-style baseline reflecting today's process ('simple demand
    estimates'): schedule a trip once cash falls within a fixed safety
    buffer (2 average days of demand) ABOVE the threshold, plus the
    14-day rule. Priorities assigned by simple cash-level ordering."""
    need = [j for j in range(len(cash_snapshot_16))
            if cash_snapshot_16[j] < threshold[j]
            + recent_avg_daily[j] * buffer_days
            or days_since_refill[j] >= 14]
    forced = {j for j in need if days_since_refill[j] >= 14}
    if len(need) > MAX_TRIPS:
        optional = sorted([j for j in need if j not in forced],
                          key=lambda j: cash_snapshot_16[j])
        need = list(forced) + optional[: MAX_TRIPS - len(forced)]
        need = need[:MAX_TRIPS]
    n_trips = len(need)
    if n_trips == 0:
        return {}
    n_p0 = int(round(n_trips * MIX["P0"]))
    n_p1 = int(round(n_trips * MIX["P1"]))
    ordered = sorted(need, key=lambda j: cash_snapshot_16[j])
    out = {}
    for rank, j in enumerate(ordered):
        out[j] = "P0" if rank < n_p0 else ("P1" if rank < n_p0 + n_p1 else "P2")
    return out
