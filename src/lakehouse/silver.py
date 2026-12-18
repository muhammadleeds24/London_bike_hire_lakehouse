"""Silver layer: clean, typed, de-duplicated tables with data-quality rejects logged."""

import glob
import json

import duckdb
import pandas as pd

from lakehouse.config import BRONZE, END_DATE, ROOT, SILVER, START_DATE, WAREHOUSE


def connect() -> duckdb.DuckDBPyConnection:
    WAREHOUSE.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(WAREHOUSE))
    con.execute("SET preserve_insertion_order = false")  # lower memory for large loads
    return con


def build_journeys(con, journeys_glob: str | None = None) -> dict:
    sql = (ROOT / "sql" / "silver_journeys.sql").read_text()
    sql = sql.format(
        journeys_glob=(journeys_glob or str(BRONZE / "journeys" / "*.csv")).replace("\\", "/"), start_date=START_DATE, end_date=END_DATE
    )
    con.execute(sql)
    kept = con.execute("SELECT COUNT(*) FROM silver_journeys").fetchone()[0]
    rejected = dict(con.execute("SELECT reason, COUNT(*) FROM silver_journeys_rejected GROUP BY 1 ORDER BY 2 DESC").fetchall())
    return {"kept": kept, "rejected": rejected}


def build_stations(con) -> int:
    latest = sorted(glob.glob(str(BRONZE / "stations" / "*.json")))[-1]
    rows = []
    for s in json.loads(open(latest, encoding="utf-8").read()):
        props = {p["key"]: p["value"] for p in s.get("additionalProperties", [])}
        rows.append(
            {
                "bikepoint_id": s["id"],
                "terminal_number": props.get("TerminalName"),
                "name": s["commonName"],
                "lat": s["lat"],
                "lon": s["lon"],
                "docks": pd.to_numeric(props.get("NbDocks"), errors="coerce"),
            }
        )
    df = pd.DataFrame(rows).drop_duplicates("terminal_number")
    con.execute("CREATE OR REPLACE TABLE silver_stations AS SELECT * FROM df")
    return len(df)


def build_weather(con) -> int:
    latest = sorted(glob.glob(str(BRONZE / "weather" / "*.json")))[-1]
    h = json.loads(open(latest, encoding="utf-8").read())["hourly"]
    df = pd.DataFrame(h).rename(
        columns={
            "time": "hour_ts",
            "temperature_2m": "temp_c",
            "apparent_temperature": "feels_like_c",
            "precipitation": "precip_mm",
            "rain": "rain_mm",
            "wind_speed_10m": "wind_kmh",
            "relative_humidity_2m": "humidity_pct",
            "cloud_cover": "cloud_pct",
        }
    )
    df["hour_ts"] = pd.to_datetime(df["hour_ts"])  # local London time, matching the journey timestamps
    df = df.drop_duplicates("hour_ts")
    con.execute("CREATE OR REPLACE TABLE silver_weather AS SELECT * FROM df")
    return len(df)


def export(con) -> None:
    """Write silver tables to Parquet (journeys partitioned by month) for other tools, e.g. Power BI or Fabric."""
    SILVER.mkdir(parents=True, exist_ok=True)
    con.execute(f"""COPY (SELECT *, strftime(start_ts, '%Y-%m') AS month FROM silver_journeys)
                    TO '{(SILVER / "journeys").as_posix()}' (FORMAT parquet, PARTITION_BY (month), OVERWRITE_OR_IGNORE)""")
    for t in ("stations", "weather", "journeys_rejected"):
        con.execute(f"COPY silver_{t} TO '{(SILVER / f'{t}.parquet').as_posix()}' (FORMAT parquet)")


def run() -> dict:
    con = connect()
    stats = {"journeys": build_journeys(con), "stations": build_stations(con), "weather_hours": build_weather(con)}
    export(con)
    con.close()
    return stats


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
