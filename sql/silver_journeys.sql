-- Silver: typed, de-duplicated journeys + a rejects table with the reason for every dropped row.
-- {journeys_glob}, {start_date}, {end_date} are filled in by lakehouse.silver.

CREATE OR REPLACE TEMP TABLE journeys_typed AS
SELECT
    TRY_CAST("Number" AS BIGINT)                          AS journey_id,
    TRY_STRPTIME("Start date", '%Y-%m-%d %H:%M')          AS start_ts,
    TRY_STRPTIME("End date",   '%Y-%m-%d %H:%M')          AS end_ts,
    NULLIF(TRIM("Start station number"), '')              AS start_station_number,
    TRIM("Start station")                                 AS start_station_name,
    NULLIF(TRIM("End station number"), '')                AS end_station_number,
    TRIM("End station")                                   AS end_station_name,
    TRY_CAST("Bike number" AS BIGINT)                     AS bike_number,
    UPPER(TRIM("Bike model"))                             AS bike_model,
    TRY_CAST("Total duration (ms)" AS BIGINT)             AS duration_ms,
    filename                                              AS source_file
FROM read_csv('{journeys_glob}', header = true, all_varchar = true, filename = true);

-- Rank duplicates: the same journey can appear in two extracts that share a boundary day
CREATE OR REPLACE TEMP TABLE journeys_checked AS
SELECT *,
    ROW_NUMBER() OVER (PARTITION BY journey_id ORDER BY source_file) AS dup_rank,
    CASE
        WHEN journey_id IS NULL                                   THEN 'missing_journey_id'
        WHEN start_ts IS NULL                                     THEN 'missing_start_time'
        WHEN end_ts IS NULL                                       THEN 'missing_end_time'   -- bike not returned / trip not closed
        WHEN start_ts < DATE '{start_date}' OR start_ts >= DATE '{end_date}' + INTERVAL 1 DAY
                                                                  THEN 'outside_period'
        WHEN start_station_number IS NULL OR end_station_number IS NULL THEN 'missing_station'
        WHEN duration_ms IS NULL OR duration_ms < 60000           THEN 'under_1_minute'
        WHEN duration_ms > 24 * 3600 * 1000                       THEN 'over_24_hours'
        WHEN end_ts < start_ts                                    THEN 'ends_before_start'
        ELSE NULL
    END AS reject_reason
FROM journeys_typed;

CREATE OR REPLACE TABLE silver_journeys AS
SELECT journey_id, start_ts, end_ts, start_station_number, start_station_name,
       end_station_number, end_station_name, bike_number, bike_model, duration_ms
FROM journeys_checked
WHERE dup_rank = 1 AND reject_reason IS NULL;

CREATE OR REPLACE TABLE silver_journeys_rejected AS
SELECT *, COALESCE(reject_reason, 'duplicate_journey_id') AS reason
FROM journeys_checked
WHERE dup_rank > 1 OR reject_reason IS NOT NULL;
