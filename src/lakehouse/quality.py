"""Data-quality checks on the gold layer. Each check returns (name, passed, detail)."""

import json

from lakehouse.config import END_DATE, GOLD, START_DATE
from lakehouse.silver import connect

CHECKS = [
    ("every day in the period is present", "SELECT COUNT(*) = DATE_DIFF('day', DATE '{s}', DATE '{e}') + 1 FROM dim_date", None),
    ("8,760 weather hours with no gaps", "SELECT COUNT(*) = COUNT(DISTINCT hour_ts) AND COUNT(*) >= 8760 FROM dim_weather_hour", None),
    ("journey ids are unique", "SELECT COUNT(*) = COUNT(DISTINCT journey_id) FROM fact_journeys", None),
    (
        "no journey without a station key",
        "SELECT COUNT(*) = 0 FROM fact_journeys WHERE start_station_key IS NULL OR end_station_key IS NULL",
        None,
    ),
    ("durations between 1 minute and 24 hours", "SELECT MIN(duration_min) >= 1 AND MAX(duration_min) <= 1440 FROM fact_journeys", None),
    (
        "hourly totals reconcile with journeys",
        "SELECT (SELECT SUM(hires) FROM fact_hourly_demand) = (SELECT COUNT(*) FROM fact_journeys)",
        None,
    ),
    (
        "daily departures reconcile with journeys",
        "SELECT (SELECT SUM(departures) FROM fact_station_daily) = (SELECT COUNT(*) FROM fact_journeys)",
        None,
    ),
    (
        "≥ 95% of journeys start at a station with coordinates",
        "SELECT AVG((s.lat IS NOT NULL)::INT) >= 0.95 FROM fact_journeys f JOIN dim_station s ON s.station_key = f.start_station_key",
        None,
    ),
    (
        "weather values in plausible London ranges",
        "SELECT MIN(temp_c) > -15 AND MAX(temp_c) < 42 AND MIN(precip_mm) >= 0 AND MAX(wind_kmh) < 150 FROM dim_weather_hour",
        None,
    ),
    (
        "every abnormal day (< 20% of median hires) is explained by a known event",
        """SELECT COUNT(*) = 0 FROM (SELECT date_key, SUM(hires) h FROM fact_hourly_demand GROUP BY 1) t
        JOIN dim_date d USING (date_key)
        WHERE h < 0.2 * (SELECT MEDIAN(h2) FROM (SELECT SUM(hires) h2 FROM fact_hourly_demand GROUP BY date_key)) AND d.event IS NULL""",
        None,
    ),
    (
        "rejected rows under 2% of raw journeys",
        "SELECT (SELECT COUNT(*) FROM silver_journeys_rejected) < 0.02 * ((SELECT COUNT(*) FROM silver_journeys) + (SELECT COUNT(*) FROM silver_journeys_rejected))",
        None,
    ),
]


def run() -> list[tuple[str, bool]]:
    con = connect()
    results = [(name, bool(con.execute(sql.format(s=START_DATE, e=END_DATE)).fetchone()[0])) for name, sql, _ in CHECKS]
    con.close()
    (GOLD / "_quality_report.json").write_text(json.dumps([{"check": n, "passed": p} for n, p in results], indent=2))
    return results


if __name__ == "__main__":
    for name, ok in run():
        print(("PASS " if ok else "FAIL ") + name)
