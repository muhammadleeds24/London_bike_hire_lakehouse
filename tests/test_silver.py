from pathlib import Path

import duckdb
import pytest

from lakehouse.silver import build_journeys

FIXTURE = Path(__file__).parent / "fixtures" / "journeys_sample.csv"


@pytest.fixture(scope="module")
def built():
    c = duckdb.connect()
    return c, build_journeys(c, FIXTURE.as_posix())


@pytest.fixture
def con(built):
    return built[0]


@pytest.fixture
def stats(built):
    return built[1]


def test_valid_journeys_kept(con):
    ids = [r[0] for r in con.execute("SELECT journey_id FROM silver_journeys ORDER BY 1").fetchall()]
    assert ids == [1, 2]


def test_every_rejected_row_has_a_reason(stats):
    assert stats["rejected"] == {
        "duplicate_journey_id": 1,
        "under_1_minute": 1,
        "missing_end_time": 1,
        "over_24_hours": 1,
        "outside_period": 1,
        "missing_station": 1,
        "missing_journey_id": 1,
    }


def test_rows_are_conserved(stats):
    total = sum(1 for _ in FIXTURE.open()) - 1
    assert stats["kept"] + sum(stats["rejected"].values()) == total


def test_types_and_derived_columns(con):
    row = con.execute("SELECT start_ts, duration_ms / 60000.0, bike_model FROM silver_journeys WHERE journey_id = 2").fetchone()
    assert str(row[0]) == "2025-06-02 08:05:00"
    assert row[1] == pytest.approx(15.0)
    assert row[2] == "PBSC_EBIKE"
