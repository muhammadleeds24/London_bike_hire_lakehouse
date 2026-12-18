"""Hourly demand model: how much do weather and calendar explain bike hires?"""

import duckdb
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import GroupKFold

from lakehouse.config import WAREHOUSE

FEATURES = [
    "hour",
    "day_of_week",
    "is_working_day",
    "is_bank_holiday",
    "month_num",
    "temp_c",
    "feels_like_c",
    "precip_mm",
    "wind_kmh",
    "humidity_pct",
    "cloud_pct",
]
CALENDAR_ONLY = ["hour", "day_of_week", "is_working_day", "is_bank_holiday", "month_num"]


def load_hourly(con=None) -> pd.DataFrame:
    con = con or duckdb.connect(str(WAREHOUSE), read_only=True)
    df = con.execute("""
        SELECT f.*, d.day_of_week, d.is_working_day, d.is_bank_holiday, d.month_num, d.date, d.event
        FROM fact_hourly_demand f JOIN dim_date d USING (date_key)""").df()
    df[["is_working_day", "is_bank_holiday"]] = df[["is_working_day", "is_bank_holiday"]].astype(int)
    return df


def make_model() -> HistGradientBoostingRegressor:
    # Poisson loss suits counts; categorical hour/day so the trees don't need to learn their order
    return HistGradientBoostingRegressor(
        loss="poisson", max_iter=400, learning_rate=0.05, max_leaf_nodes=31, categorical_features=[0, 1], random_state=42
    )


def cross_validate(df: pd.DataFrame, features: list[str], n_splits: int = 5) -> dict:
    """Grouped by date so hours of the same day never sit in both train and test."""
    preds = np.zeros(len(df))
    for tr, te in GroupKFold(n_splits).split(df, groups=df["date"]):
        m = make_model().fit(df.iloc[tr][features], df.iloc[tr]["hires"])
        preds[te] = m.predict(df.iloc[te][features])
    return {"MAE": mean_absolute_error(df["hires"], preds), "R2": r2_score(df["hires"], preds), "pred": preds}


def baseline(df: pd.DataFrame, n_splits: int = 5) -> dict:
    """Seasonal-profile baseline: average hires for the same hour, day type and month (no weather)."""
    preds = np.zeros(len(df))
    keys = ["hour", "is_working_day", "month_num"]
    for tr, te in GroupKFold(n_splits).split(df, groups=df["date"]):
        means = df.iloc[tr].groupby(keys)["hires"].mean()
        preds[te] = df.iloc[te][keys].apply(tuple, axis=1).map(means).fillna(df.iloc[tr]["hires"].mean()).to_numpy()
    return {"MAE": mean_absolute_error(df["hires"], preds), "R2": r2_score(df["hires"], preds)}


def rain_cost(df: pd.DataFrame, model) -> dict:
    """Counterfactual: predict every wet hour as if it had been dry, and compare."""
    wet = df[df["precip_mm"] > 0]
    dry = wet.copy()
    dry["precip_mm"] = 0.0
    actual_pred, dry_pred = model.predict(wet[FEATURES]).sum(), model.predict(dry[FEATURES]).sum()
    return {"wet_hours": len(wet), "hires_lost": dry_pred - actual_pred, "pct_of_wet_hour_demand": (dry_pred - actual_pred) / dry_pred}
