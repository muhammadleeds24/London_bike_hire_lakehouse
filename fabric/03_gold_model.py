# Fabric notebook source

# METADATA ********************
# META {"kernel_info": {"name": "synapse_pyspark"}, "dependencies": {"lakehouse": {}}}

# MARKDOWN ********************
# # 03 · Gold: star schema for Direct Lake
# Spark SQL port of `sql/gold.sql`. Run after 02. Create a semantic model on these tables and add the DAX from `docs/power_bi_guide.md`.

# CELL ********************

import json, pandas as pd
ev = json.load(open("/lakehouse/default/Files/bronze/calendar/uk_bank_holidays.json"))["england-and-wales"]["events"]
spark.createDataFrame(pd.DataFrame({"holiday": pd.to_datetime([e["date"] for e in ev]), "title": [e["title"] for e in ev]})) \
     .createOrReplaceTempView("bank_holidays")

# CELL ********************

# MAGIC %%sql
# MAGIC CREATE OR REPLACE TABLE dim_date AS
# MAGIC SELECT CAST(date_format(d, 'yyyyMMdd') AS INT) AS date_key, d AS date, date_format(d, 'EEEE') AS day_name,
# MAGIC        dayofweek(d) AS day_of_week, dayofweek(d) IN (1, 7) AS is_weekend,
# MAGIC        d IN (SELECT to_date(holiday) FROM bank_holidays) AS is_bank_holiday,
# MAGIC        NOT (dayofweek(d) IN (1, 7) OR d IN (SELECT to_date(holiday) FROM bank_holidays)) AS is_working_day,
# MAGIC        month(d) AS month_num, date_format(d, 'MMMM') AS month_name, date_format(d, 'yyyy-MM') AS year_month,
# MAGIC        CASE WHEN month(d) IN (12,1,2) THEN 'Winter' WHEN month(d) IN (3,4,5) THEN 'Spring'
# MAGIC             WHEN month(d) IN (6,7,8) THEN 'Summer' ELSE 'Autumn' END AS season,
# MAGIC        CASE WHEN d BETWEEN DATE'2025-09-08' AND DATE'2025-09-11' THEN 'Tube strike'
# MAGIC             WHEN d = DATE'2025-08-05' THEN 'Source data gap' END AS event
# MAGIC FROM (SELECT explode(sequence(DATE'2025-06-01', DATE'2026-05-31', INTERVAL 1 DAY)) AS d);

# CELL ********************

# MAGIC %%sql
# MAGIC CREATE OR REPLACE TABLE dim_station AS
# MAGIC WITH seen AS (
# MAGIC   SELECT start_station_number AS n, max(start_station_name) AS nm FROM silver_journeys GROUP BY 1
# MAGIC   UNION SELECT end_station_number, max(end_station_name) FROM silver_journeys GROUP BY 1)
# MAGIC SELECT row_number() OVER (ORDER BY n) AS station_key, n AS station_number, coalesce(s.name, max(nm)) AS station_name,
# MAGIC        trim(element_at(split(coalesce(s.name, max(nm)), ','), -1)) AS area, s.lat, s.lon, CAST(s.docks AS INT) AS docks,
# MAGIC        s.terminal_number IS NOT NULL AS in_current_network
# MAGIC FROM seen LEFT JOIN silver_stations s ON s.terminal_number = seen.n
# MAGIC GROUP BY n, s.name, s.lat, s.lon, s.docks, s.terminal_number;

# CELL ********************

# MAGIC %%sql
# MAGIC CREATE OR REPLACE TABLE dim_weather_hour AS
# MAGIC SELECT *, CASE WHEN precip_mm = 0 THEN 'Dry' WHEN precip_mm < 1 THEN 'Light rain'
# MAGIC                WHEN precip_mm < 4 THEN 'Moderate rain' ELSE 'Heavy rain' END AS rain_band,
# MAGIC           CASE WHEN temp_c < 5 THEN '< 5°C' WHEN temp_c < 10 THEN '5-10°C' WHEN temp_c < 15 THEN '10-15°C'
# MAGIC                WHEN temp_c < 20 THEN '15-20°C' WHEN temp_c < 25 THEN '20-25°C' ELSE '25°C+' END AS temp_band
# MAGIC FROM silver_weather;
# MAGIC
# MAGIC CREATE OR REPLACE TABLE fact_journeys PARTITIONED BY (year_month) AS
# MAGIC SELECT j.journey_id, CAST(date_format(j.start_ts, 'yyyyMMdd') AS INT) AS date_key, hour(j.start_ts) AS hour,
# MAGIC        date_trunc('HOUR', j.start_ts) AS hour_ts, ss.station_key AS start_station_key, es.station_key AS end_station_key,
# MAGIC        j.bike_model, j.duration_ms / 60000.0 AS duration_min, date_format(j.start_ts, 'yyyy-MM') AS year_month
# MAGIC FROM silver_journeys j
# MAGIC JOIN dim_station ss ON ss.station_number = j.start_station_number
# MAGIC JOIN dim_station es ON es.station_number = j.end_station_number;
# MAGIC
# MAGIC CREATE OR REPLACE TABLE fact_hourly_demand AS
# MAGIC SELECT w.hour_ts, CAST(date_format(w.hour_ts, 'yyyyMMdd') AS INT) AS date_key, hour(w.hour_ts) AS hour,
# MAGIC        coalesce(count(f.journey_id), 0) AS hires, avg(f.duration_min) AS avg_duration_min,
# MAGIC        avg(CASE WHEN f.bike_model = 'PBSC_EBIKE' THEN 1.0 ELSE 0.0 END) AS ebike_share,
# MAGIC        w.temp_c, w.feels_like_c, w.precip_mm, w.wind_kmh, w.humidity_pct, w.cloud_pct, w.rain_band, w.temp_band
# MAGIC FROM dim_weather_hour w LEFT JOIN fact_journeys f ON f.hour_ts = w.hour_ts
# MAGIC GROUP BY ALL;
# MAGIC
# MAGIC CREATE OR REPLACE TABLE fact_station_daily AS
# MAGIC WITH dep AS (SELECT date_key, start_station_key AS station_key, count(*) AS departures FROM fact_journeys GROUP BY 1, 2),
# MAGIC      arr AS (SELECT CAST(date_format(j.end_ts, 'yyyyMMdd') AS INT) AS date_key, s.station_key, count(*) AS arrivals
# MAGIC              FROM silver_journeys j JOIN dim_station s ON s.station_number = j.end_station_number GROUP BY 1, 2)
# MAGIC SELECT coalesce(dep.date_key, arr.date_key) AS date_key, coalesce(dep.station_key, arr.station_key) AS station_key,
# MAGIC        coalesce(departures, 0) AS departures, coalesce(arrivals, 0) AS arrivals,
# MAGIC        coalesce(arrivals, 0) - coalesce(departures, 0) AS net_flow
# MAGIC FROM dep FULL OUTER JOIN arr ON dep.date_key = arr.date_key AND dep.station_key = arr.station_key;
