-- Gold: star schema for analysis and BI.
--   dim_date, dim_hour, dim_station, dim_weather_hour
--   fact_journeys        one row per journey (grain: journey)
--   fact_hourly_demand   hires per hour joined to weather (grain: hour) - main analysis table
--   fact_station_daily   departures/arrivals per station per day (grain: station x day)

CREATE OR REPLACE TABLE dim_date AS
WITH days AS (SELECT CAST(d AS DATE) AS d FROM range(DATE '{start_date}', DATE '{end_date}' + INTERVAL 1 DAY, INTERVAL 1 DAY) t(d))
SELECT
    CAST(strftime(d, '%Y%m%d') AS INTEGER)   AS date_key,
    d                                        AS date,
    dayname(d)                               AS day_name,
    isodow(d)                                AS day_of_week,       -- 1 = Monday
    isodow(d) >= 6                           AS is_weekend,
    d IN (SELECT holiday FROM bank_holidays) AS is_bank_holiday,
    NOT (isodow(d) >= 6 OR d IN (SELECT holiday FROM bank_holidays)) AS is_working_day,
    month(d)                                 AS month_num,
    monthname(d)                             AS month_name,
    strftime(d, '%Y-%m')                     AS year_month,
    CASE WHEN month(d) IN (12, 1, 2) THEN 'Winter' WHEN month(d) IN (3, 4, 5) THEN 'Spring'
         WHEN month(d) IN (6, 7, 8) THEN 'Summer' ELSE 'Autumn' END AS season,
    -- Known events that make a day unrepresentative (excluded from weather analysis and modelling)
    CASE WHEN d BETWEEN DATE '2025-09-08' AND DATE '2025-09-11' THEN 'Tube strike'      -- RMT strike, Tube largely shut
         WHEN d = DATE '2025-08-05'                             THEN 'Source data gap'  -- TfL extract has ~190 journeys
         ELSE NULL END AS event
FROM days;

CREATE OR REPLACE TABLE dim_hour AS
SELECT h AS hour,
       CASE WHEN h BETWEEN 7 AND 9 THEN 'AM peak' WHEN h BETWEEN 16 AND 19 THEN 'PM peak'
            WHEN h BETWEEN 10 AND 15 THEN 'Daytime' WHEN h BETWEEN 20 AND 23 THEN 'Evening' ELSE 'Night' END AS time_band
FROM range(24) t(h);

CREATE OR REPLACE TABLE dim_station AS
WITH seen AS (
    SELECT station_number, arg_max(station_name, ts) AS latest_name
    FROM (SELECT start_station_number AS station_number, start_station_name AS station_name, start_ts AS ts FROM silver_journeys
          UNION ALL
          SELECT end_station_number, end_station_name, end_ts FROM silver_journeys)
    GROUP BY 1
)
SELECT
    ROW_NUMBER() OVER (ORDER BY seen.station_number) AS station_key,
    seen.station_number,
    COALESCE(s.name, seen.latest_name)               AS station_name,
    trim(split_part(COALESCE(s.name, seen.latest_name), ',', -1)) AS area,
    s.lat, s.lon, s.docks,
    s.terminal_number IS NOT NULL                    AS in_current_network   -- false = closed/renumbered since
FROM seen LEFT JOIN silver_stations s ON s.terminal_number = seen.station_number;

CREATE OR REPLACE TABLE dim_weather_hour AS
SELECT
    hour_ts, temp_c, feels_like_c, precip_mm, rain_mm, wind_kmh, humidity_pct, cloud_pct, weather_code,
    CASE WHEN precip_mm = 0 THEN 'Dry' WHEN precip_mm < 1 THEN 'Light rain' WHEN precip_mm < 4 THEN 'Moderate rain' ELSE 'Heavy rain' END AS rain_band,
    CASE WHEN temp_c < 5 THEN '< 5°C' WHEN temp_c < 10 THEN '5-10°C' WHEN temp_c < 15 THEN '10-15°C'
         WHEN temp_c < 20 THEN '15-20°C' WHEN temp_c < 25 THEN '20-25°C' ELSE '25°C+' END AS temp_band
FROM silver_weather;

CREATE OR REPLACE TABLE fact_journeys AS
SELECT
    j.journey_id,
    CAST(strftime(j.start_ts, '%Y%m%d') AS INTEGER) AS date_key,
    hour(j.start_ts)                                AS hour,
    date_trunc('hour', j.start_ts)                  AS hour_ts,
    ss.station_key                                  AS start_station_key,
    es.station_key                                  AS end_station_key,
    j.bike_model,
    ROUND(j.duration_ms / 60000.0, 2)               AS duration_min,
    j.start_station_number = j.end_station_number   AS is_round_trip
FROM silver_journeys j
JOIN dim_station ss ON ss.station_number = j.start_station_number
JOIN dim_station es ON es.station_number = j.end_station_number;

CREATE OR REPLACE TABLE fact_hourly_demand AS
WITH hires AS (
    SELECT hour_ts, COUNT(*) AS hires, AVG(duration_min) AS avg_duration_min,
           AVG((bike_model = 'PBSC_EBIKE')::INT) AS ebike_share
    FROM fact_journeys GROUP BY 1
)
SELECT
    w.hour_ts,
    CAST(strftime(w.hour_ts, '%Y%m%d') AS INTEGER) AS date_key,
    hour(w.hour_ts)                                AS hour,
    COALESCE(h.hires, 0)                           AS hires,
    ROUND(h.avg_duration_min, 2)                   AS avg_duration_min,
    ROUND(h.ebike_share, 4)                        AS ebike_share,
    w.temp_c, w.feels_like_c, w.precip_mm, w.wind_kmh, w.humidity_pct, w.cloud_pct, w.rain_band, w.temp_band
FROM dim_weather_hour w LEFT JOIN hires h USING (hour_ts);

CREATE OR REPLACE TABLE fact_station_daily AS
WITH dep AS (SELECT start_station_key AS station_key, date_key, COUNT(*) AS departures FROM fact_journeys GROUP BY 1, 2),
     arr AS (SELECT end_station_key AS station_key, date_key, COUNT(*) AS arrivals FROM fact_journeys GROUP BY 1, 2)
SELECT station_key, date_key, COALESCE(departures, 0) AS departures, COALESCE(arrivals, 0) AS arrivals,
       COALESCE(arrivals, 0) - COALESCE(departures, 0) AS net_flow   -- > 0: bikes pile up, < 0: station empties
FROM dep FULL OUTER JOIN arr USING (station_key, date_key);
