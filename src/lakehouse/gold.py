"""Gold layer: star schema built with DuckDB SQL, exported to Parquet for BI tools."""

import json

import pandas as pd

from lakehouse.config import BRONZE, END_DATE, GOLD, ROOT, START_DATE
from lakehouse.silver import connect

TABLES = ["dim_date", "dim_hour", "dim_station", "dim_weather_hour", "fact_hourly_demand", "fact_station_daily"]


def load_bank_holidays(con) -> None:
    events = json.loads((BRONZE / "calendar" / "uk_bank_holidays.json").read_text())["england-and-wales"]["events"]
    df = pd.DataFrame({"holiday": pd.to_datetime([e["date"] for e in events]).date, "title": [e["title"] for e in events]})
    con.register("bank_holidays_df", df)
    con.execute("CREATE OR REPLACE TABLE bank_holidays AS SELECT * FROM bank_holidays_df")


def run() -> dict:
    con = connect()
    load_bank_holidays(con)
    con.execute((ROOT / "sql" / "gold.sql").read_text().format(start_date=START_DATE, end_date=END_DATE))
    GOLD.mkdir(parents=True, exist_ok=True)
    counts = {}
    for t in TABLES:
        con.execute(f"COPY {t} TO '{(GOLD / f'{t}.parquet').as_posix()}' (FORMAT parquet)")
        counts[t] = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    # The journey-level fact is large (~9M rows): partition it by month
    con.execute(f"""COPY (SELECT *, date_key // 100 AS year_month FROM fact_journeys)
                    TO '{(GOLD / "fact_journeys").as_posix()}' (FORMAT parquet, PARTITION_BY (year_month), OVERWRITE_OR_IGNORE)""")
    counts["fact_journeys"] = con.execute("SELECT COUNT(*) FROM fact_journeys").fetchone()[0]
    con.close()
    return counts


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
