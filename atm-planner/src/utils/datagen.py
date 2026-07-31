"""Synthetic data generation for the 4 datasets on the 'Data Used' slide:
ATM Profile, Cash Position (hourly), Vendor report (T-1), ATM Txn (T-2).

350 ATMs across Singapore location archetypes, with weekly seasonality,
payday surges and noise. Threshold = 25% of capacity (glossary slide).
"""
import numpy as np
import pandas as pd

RNG = np.random.default_rng(42)
N_ATMS = 350
N_DAYS = 120                      # 120 simulated days of history
THRESHOLD_PCT = 0.25              # glossary: threshold = 25% of ATM capacity
N_CARTRIDGES = 4                  # all 4 cartridges replaced per visit

LOCATION_TYPES = {
    #  name        share  base_daily  weekend_mult  volatility
    "MRT":        (0.25,  27000,      0.75,         0.18),
    "Mall":       (0.20,  33000,      1.35,         0.22),
    "Heartland":  (0.30,  21000,      1.10,         0.15),
    "CBD":        (0.15,  37000,      0.35,         0.20),
    "Hospital":   (0.10,  17000,      0.90,         0.12),
}

# intra-day withdrawal profile (fraction of daily demand per hour, sums to 1)
HOURLY_PROFILE = np.array([
    .010, .006, .004, .003, .003, .006, .015, .035,   # 00-07
    .055, .060, .058, .062, .075, .070, .058, .055,   # 08-15
    .060, .068, .072, .066, .058, .048, .033, .020,   # 16-23
])
HOURLY_PROFILE = HOURLY_PROFILE / HOURLY_PROFILE.sum()

DOW_FACTORS = np.array([1.00, 0.96, 0.97, 1.00, 1.18, 1.22, 1.05])  # Mon..Sun

# Singapore public holidays (flagged for review on the 'Data Used' slide —
# withdrawals spike ahead of a holiday much like a weekend/payday effect).
SG_HOLIDAYS_2026 = pd.to_datetime([
    "2026-01-01",  # New Year's Day
    "2026-02-17", "2026-02-18",  # Chinese New Year
    "2026-04-03",  # Good Friday
    "2026-05-01",  # Labour Day
    "2026-05-31",  # Vesak Day
    "2026-06-17",  # Hari Raya Haji (approx.)
    "2026-08-09",  # National Day
    "2026-11-08",  # Deepavali (approx.)
    "2026-12-25",  # Christmas Day
])
HOLIDAY_SET = set(SG_HOLIDAYS_2026)


def is_public_holiday(date: pd.Timestamp) -> bool:
    return date.normalize() in HOLIDAY_SET


def make_atm_profile() -> pd.DataFrame:
    """ATM Profile dataset — details of ATMs (updated 'as needed')."""
    types, probs = zip(*[(k, v[0]) for k, v in LOCATION_TYPES.items()])
    loc = RNG.choice(types, size=N_ATMS, p=probs)
    capacity = RNG.choice([200_000, 300_000, 400_000], size=N_ATMS, p=[0.35, 0.45, 0.20])
    df = pd.DataFrame({
        "atm_id": [f"A{i+1:03d}" for i in range(N_ATMS)],
        "location_type": loc,
        "capacity": capacity,
        "n_cartridges": N_CARTRIDGES,
        "threshold": (capacity * THRESHOLD_PCT).astype(int),
        "region": RNG.choice(["North", "South", "East", "West", "Central"], size=N_ATMS),
    })
    return df


def make_demand_matrix(profile: pd.DataFrame, start_date: pd.Timestamp) -> np.ndarray:
    """True (unconstrained) daily withdrawal demand, shape (N_DAYS, N_ATMS)."""
    dates = pd.date_range(start_date, periods=N_DAYS, freq="D")
    demand = np.zeros((N_DAYS, N_ATMS))
    for j, row in profile.iterrows():
        base, wk_mult, vol = (LOCATION_TYPES[row.location_type][1],
                              LOCATION_TYPES[row.location_type][2],
                              LOCATION_TYPES[row.location_type][3])
        atm_scale = RNG.lognormal(0, 0.25)          # per-ATM idiosyncratic level
        for d, date in enumerate(dates):
            dow = date.dayofweek
            f = DOW_FACTORS[dow]
            if dow >= 5:                             # weekend location effect
                f *= wk_mult
            # payday surge: 25th–1st of month
            if date.day >= 25 or date.day == 1:
                f *= 1.30
            # public-holiday eve surge (customers stock up on cash)
            if (date + pd.Timedelta(days=1)) in HOLIDAY_SET:
                f *= 1.20
            mu = base * atm_scale * f
            demand[d, j] = max(0, RNG.normal(mu, mu * vol))
    return demand
