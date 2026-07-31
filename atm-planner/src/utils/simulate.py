"""Hourly simulation engine.

Executes a planning policy day-by-day against the true demand matrix and
records everything the real world would produce:
  - hourly Cash Position snapshots (available up to 'last hour')
  - Vendor replenishment report (available T-1)
  - ATM Txn actual withdrawals (available T-2)
  - scheduled trips, ad-hoc trips, cash-out hours / incidents

Rules implemented (Operational Flow & Constraints slide):
  - replenishment refills to full capacity, remaining cash cleared
  - P0 executes at hour 02, P1 at hour 09, P2 at hour 13
  - ad-hoc trip fires when cash has already fallen below threshold and the
    machine is NOT on today's schedule (vendor arrives ~3h later)
  - an ATM cannot be replenished more than once a day
"""
import numpy as np
from .datagen import HOURLY_PROFILE

EXEC_HOUR = {"P0": 2, "P1": 9, "P2": 13}
ADHOC_DELAY_H = 3


class SimState:
    def __init__(self, profile, demand):
        self.n_days, self.n_atms = demand.shape
        self.capacity = profile["capacity"].to_numpy(float)
        self.threshold = profile["threshold"].to_numpy(float)
        self.demand = demand
        self.cash = self.capacity.copy() * 0.9          # start near full
        self.days_since_refill = np.zeros(self.n_atms, int)
        # logs
        self.cash_snapshots = np.zeros((self.n_days, 24, self.n_atms))
        self.actual_withdrawn = np.zeros((self.n_days, self.n_atms))
        self.sched_trips = []       # (day, atm, priority)
        self.adhoc_trips = []       # (day, atm, hour)
        self.cashout_hours = []     # (day, atm, hour, lost_amount)
        self.residual_cleared = []  # cash cleared at each replenishment

    def run_day(self, d, schedule):
        """schedule: dict atm_index -> 'P0'|'P1'|'P2' (or absent = N)."""
        replenished_today = np.zeros(self.n_atms, bool)
        adhoc_pending = {}          # atm -> hour it will be serviced
        hourly = np.outer(HOURLY_PROFILE, np.ones(self.n_atms)) * self.demand[d]

        for h in range(24):
            # 1. scheduled replenishments due this hour
            for atm, prio in schedule.items():
                if EXEC_HOUR[prio] == h and not replenished_today[atm]:
                    self.residual_cleared.append(self.cash[atm])
                    self.cash[atm] = self.capacity[atm]
                    replenished_today[atm] = True
                    self.days_since_refill[atm] = 0
                    self.sched_trips.append((d, atm, prio))
            # 2. ad-hoc arrivals due this hour
            for atm, due in list(adhoc_pending.items()):
                if due == h and not replenished_today[atm]:
                    self.residual_cleared.append(self.cash[atm])
                    self.cash[atm] = self.capacity[atm]
                    replenished_today[atm] = True
                    self.days_since_refill[atm] = 0
                    self.adhoc_trips.append((d, atm, h))
                    del adhoc_pending[atm]
            # 3. withdrawals
            want = hourly[h]
            served = np.minimum(want, self.cash)
            lost = want - served
            self.cash -= served
            self.actual_withdrawn[d] += served
            for atm in np.where(lost > 1)[0]:
                self.cashout_hours.append((d, atm, h, lost[atm]))
            # 4. ad-hoc trigger: already below threshold, not scheduled today
            trig = np.where((self.cash < self.threshold * 0.5))[0]
            for atm in trig:
                if (atm not in schedule and atm not in adhoc_pending
                        and not replenished_today[atm]):
                    adhoc_pending[atm] = min(23, h + ADHOC_DELAY_H)
            # 5. snapshot
            self.cash_snapshots[d, h] = self.cash

        self.days_since_refill[~replenished_today] += 1
