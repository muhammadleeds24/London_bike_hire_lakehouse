import numpy as np
import pandas as pd

from lakehouse.model import CALENDAR_ONLY, FEATURES, baseline, cross_validate, make_model, rain_cost


def synthetic(days=120, seed=0):
    """Fake hourly demand with a commuter profile, a temperature effect and a 30% rain penalty."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2025-01-01", periods=days * 24, freq="h")
    df = pd.DataFrame({"hour": idx.hour, "day_of_week": idx.dayofweek, "date": idx.date, "month_num": idx.month})
    df["is_working_day"] = (df["day_of_week"] < 5).astype(int)
    df["is_bank_holiday"] = 0
    df["temp_c"] = 10 + 8 * np.sin(np.arange(len(df)) / 24 / 30) + rng.normal(0, 2, len(df))
    df["feels_like_c"] = df["temp_c"] - 2
    df["precip_mm"] = np.where(rng.random(len(df)) < 0.15, rng.gamma(1.5, 1.0, len(df)), 0.0)
    df["wind_kmh"], df["humidity_pct"], df["cloud_pct"] = 15.0, 70.0, 50.0
    peak = np.exp(-((df["hour"] - 8) ** 2) / 4) + np.exp(-((df["hour"] - 17) ** 2) / 4)
    mean = (
        (100 + 900 * peak * df["is_working_day"] + 300 * (1 - df["is_working_day"]))
        * (1 + 0.03 * df["temp_c"])
        * np.where(df["precip_mm"] > 0, 0.7, 1.0)
    )
    df["hires"] = rng.poisson(mean)
    return df


def test_weather_features_beat_calendar_only():
    df = synthetic()
    assert cross_validate(df, FEATURES, n_splits=3)["MAE"] < cross_validate(df, CALENDAR_ONLY, n_splits=3)["MAE"]


def test_model_beats_seasonal_baseline():
    df = synthetic()
    assert cross_validate(df, FEATURES, n_splits=3)["MAE"] < baseline(df, n_splits=3)["MAE"]


def test_rain_cost_recovers_known_penalty():
    df = synthetic(days=200)
    rc = rain_cost(df, make_model().fit(df[FEATURES], df["hires"]))
    assert 0.15 < rc["pct_of_wet_hour_demand"] < 0.45  # true penalty is 30%
