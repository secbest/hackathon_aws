"""Per-ATM daily cash-demand forecasting.

Data-latency aware (Data Used slide):
  ATM Txn is only available T-2  ->  lag features start at lag 2.
  Cash Position is available to the last hour -> used by the scheduler,
  not the demand model.

Model: sklearn HistGradientBoostingRegressor over pooled panel data
(all ATMs share one model; ATM identity captured via static features).
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance

from ..utils.datagen import is_public_holiday

LAGS = [3, 4, 5, 7, 10, 14]   # >= 3: target day is planned T-1 with txn data at T-2

FEATURES = (
    [f"lag_{l}" for l in LAGS]
    + ["roll7_mean", "roll7_std", "dow", "is_weekend", "is_payday",
       "is_holiday_eve", "capacity", "loc_code"]
)


def build_panel(txn: np.ndarray, profile: pd.DataFrame,
                dates: pd.DatetimeIndex) -> pd.DataFrame:
    """txn: (n_days, n_atms) daily withdrawal amounts (T-2 available)."""
    n_days, n_atms = txn.shape
    loc_code = pd.Categorical(profile["location_type"]).codes
    rows = []
    for d in range(max(LAGS) + 8, n_days):
        date = dates[d]
        feat_common = dict(
            dow=date.dayofweek,
            is_weekend=int(date.dayofweek >= 5),
            is_payday=int(date.day >= 25 or date.day == 1),
            is_holiday_eve=int(is_public_holiday(date + pd.Timedelta(days=1))),
        )
        lag_block = {f"lag_{l}": txn[d - l] for l in LAGS}
        roll = txn[d - 9:d - 2]              # only T-2-and-older data
        roll_mean, roll_std = roll.mean(axis=0), roll.std(axis=0)
        for j in range(n_atms):
            rows.append({
                "day": d, "atm": j, "y": txn[d, j],
                **{k: v[j] for k, v in lag_block.items()},
                "roll7_mean": roll_mean[j], "roll7_std": roll_std[j],
                **feat_common,
                "capacity": profile["capacity"].iat[j],
                "loc_code": loc_code[j],
            })
    return pd.DataFrame(rows)


class DemandForecaster:
    def __init__(self):
        self.model = HistGradientBoostingRegressor(
            max_iter=400, learning_rate=0.06, max_depth=6,
            l2_regularization=1.0, random_state=42)

    def fit(self, panel: pd.DataFrame):
        self.model.fit(panel[FEATURES], panel["y"])
        return self

    def predict_day(self, txn, profile, dates, target_day):
        """Forecast every ATM's demand for `target_day` using only data
        with the correct latency (txn up to target_day-2)."""
        loc_code = pd.Categorical(profile["location_type"]).codes
        date = dates[target_day]
        X = pd.DataFrame({
            **{f"lag_{l}": txn[target_day - l] for l in LAGS},
            "roll7_mean": txn[target_day - 9:target_day - 2].mean(axis=0),
            "roll7_std": txn[target_day - 9:target_day - 2].std(axis=0),
            "dow": date.dayofweek,
            "is_weekend": int(date.dayofweek >= 5),
            "is_payday": int(date.day >= 25 or date.day == 1),
            "is_holiday_eve": int(is_public_holiday(date + pd.Timedelta(days=1))),
            "capacity": profile["capacity"].to_numpy(),
            "loc_code": loc_code,
        })[FEATURES]
        return np.maximum(0, self.model.predict(X))

    def importance(self, panel, n_repeats=3):
        sub = panel.sample(min(20000, len(panel)), random_state=0)
        r = permutation_importance(self.model, sub[FEATURES], sub["y"],
                                   n_repeats=n_repeats, random_state=0)
        return pd.Series(r.importances_mean, index=FEATURES).sort_values()
