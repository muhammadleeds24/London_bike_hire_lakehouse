# Fabric notebook source

# METADATA ********************
# META {"kernel_info": {"name": "synapse_pyspark"}, "dependencies": {"lakehouse": {}}}

# MARKDOWN ********************
# # 02 · Silver: typed, validated, de-duplicated
# Same rules as `sql/silver_journeys.sql`. Every dropped row is kept in `silver_journeys_rejected` with a reason.

# CELL ********************

from pyspark.sql import functions as F, Window

START, END = "2025-06-01", "2026-05-31"
raw = (spark.read.option("header", True).csv("Files/bronze/journeys/*.csv")
       .withColumn("source_file", F.input_file_name()))

typed = raw.select(
    F.col("Number").cast("bigint").alias("journey_id"),
    F.to_timestamp("Start date", "yyyy-MM-dd HH:mm").alias("start_ts"),
    F.to_timestamp("End date", "yyyy-MM-dd HH:mm").alias("end_ts"),
    F.nullif(F.trim("Start station number"), F.lit("")).alias("start_station_number"),
    F.trim("Start station").alias("start_station_name"),
    F.nullif(F.trim("End station number"), F.lit("")).alias("end_station_number"),
    F.trim("End station").alias("end_station_name"),
    F.col("Bike number").cast("bigint").alias("bike_number"),
    F.upper(F.trim("Bike model")).alias("bike_model"),
    F.col("Total duration (ms)").cast("bigint").alias("duration_ms"),
    "source_file",
)

reason = (F.when(F.col("journey_id").isNull(), "missing_journey_id")
          .when(F.col("start_ts").isNull(), "missing_start_time")
          .when(F.col("end_ts").isNull(), "missing_end_time")
          .when((F.col("start_ts") < F.lit(START)) | (F.col("start_ts") >= F.date_add(F.lit(END), 1)), "outside_period")
          .when(F.col("start_station_number").isNull() | F.col("end_station_number").isNull(), "missing_station")
          .when(F.col("duration_ms").isNull() | (F.col("duration_ms") < 60_000), "under_1_minute")
          .when(F.col("duration_ms") > 24 * 3600 * 1000, "over_24_hours")
          .when(F.col("end_ts") < F.col("start_ts"), "ends_before_start"))

checked = (typed.withColumn("reject_reason", reason)
           .withColumn("dup_rank", F.row_number().over(Window.partitionBy("journey_id").orderBy("source_file"))))

(checked.filter("dup_rank = 1 AND reject_reason IS NULL").drop("reject_reason", "dup_rank", "source_file")
 .write.mode("overwrite").format("delta").saveAsTable("silver_journeys"))
(checked.filter("dup_rank > 1 OR reject_reason IS NOT NULL")
 .withColumn("reason", F.coalesce("reject_reason", F.lit("duplicate_journey_id")))
 .write.mode("overwrite").format("delta").saveAsTable("silver_journeys_rejected"))

display(spark.table("silver_journeys_rejected").groupBy("reason").count().orderBy(F.desc("count")))

# CELL ********************

import json, glob, pandas as pd
stations = json.load(open(sorted(glob.glob("/lakehouse/default/Files/bronze/stations/*.json"))[-1]))
rows = [{"terminal_number": {p["key"]: p["value"] for p in s["additionalProperties"]}.get("TerminalName"),
         "name": s["commonName"], "lat": s["lat"], "lon": s["lon"],
         "docks": {p["key"]: p["value"] for p in s["additionalProperties"]}.get("NbDocks")} for s in stations]
spark.createDataFrame(pd.DataFrame(rows).drop_duplicates("terminal_number")).write.mode("overwrite").format("delta").saveAsTable("silver_stations")

w = json.load(open(sorted(glob.glob("/lakehouse/default/Files/bronze/weather/*.json"))[-1]))["hourly"]
wdf = pd.DataFrame(w).rename(columns={"time": "hour_ts", "temperature_2m": "temp_c", "apparent_temperature": "feels_like_c",
                                      "precipitation": "precip_mm", "rain": "rain_mm", "wind_speed_10m": "wind_kmh",
                                      "relative_humidity_2m": "humidity_pct", "cloud_cover": "cloud_pct"})
wdf["hour_ts"] = pd.to_datetime(wdf["hour_ts"])
spark.createDataFrame(wdf.drop_duplicates("hour_ts")).write.mode("overwrite").format("delta").saveAsTable("silver_weather")
