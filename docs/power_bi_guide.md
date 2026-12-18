# Power BI report on the gold layer

The gold layer is a star schema in Parquet, so Power BI can read it directly. These steps build a three-page report: **Overview**, **Weather**, **Stations**.

## 1. Load the tables

1. Run the pipeline (`python -m lakehouse.run`) so `data/gold/` is up to date.
2. **Get data → Parquet**, and load each file from `data/gold/`:
   `dim_date`, `dim_hour`, `dim_station`, `dim_weather_hour`, `fact_hourly_demand`, `fact_station_daily`.
3. For journey-level detail, use **Get data → Folder** on `data/gold/fact_journeys`, then **Combine files**. That's 9 million rows, so leave it out unless you need trip-level visuals. Everything below works from the two aggregated fact tables.

> In Microsoft Fabric, point a Direct Lake semantic model at the gold Delta tables produced by the notebooks in `fabric/` instead.

## 2. Relationships (Model view)

| From (many) | To (one) | Key |
|---|---|---|
| `fact_hourly_demand` | `dim_date` | `date_key` |
| `fact_hourly_demand` | `dim_hour` | `hour` |
| `fact_hourly_demand` | `dim_weather_hour` | `hour_ts` |
| `fact_station_daily` | `dim_date` | `date_key` |
| `fact_station_daily` | `dim_station` | `station_key` |

All relationships are single-direction, one-to-many. Mark `dim_date` as the **date table** (column `date`). Sort `dim_date[month_name]` by `month_num` and `dim_date[day_name]` by `day_of_week`.

## 3. DAX measures

Create these in a `_Measures` table:

```DAX
Hires = SUM ( fact_hourly_demand[hires] )

Days = DISTINCTCOUNT ( dim_date[date] )

Hires per Day = DIVIDE ( [Hires], [Days] )

Hires (excl. events) =
CALCULATE ( [Hires], ISBLANK ( dim_date[event] ) )

E-bike Share =
DIVIDE (
    SUMX ( fact_hourly_demand, fact_hourly_demand[hires] * fact_hourly_demand[ebike_share] ),
    [Hires]
)

Avg Hires per Hour = AVERAGE ( fact_hourly_demand[hires] )

-- Like-for-like rain effect: compare wet hours with dry hours in the same hour, day type and month
Dry Baseline per Hour =
AVERAGEX (
    SUMMARIZE ( fact_hourly_demand, dim_hour[hour], dim_date[is_working_day], dim_date[month_num] ),
    CALCULATE (
        AVERAGE ( fact_hourly_demand[hires] ),
        fact_hourly_demand[precip_mm] = 0,
        ISBLANK ( dim_date[event] ),
        REMOVEFILTERS ( dim_weather_hour )
    )
)

Rain Effect % =
VAR wet = CALCULATE ( [Avg Hires per Hour], fact_hourly_demand[precip_mm] > 0, ISBLANK ( dim_date[event] ) )
RETURN DIVIDE ( wet, [Dry Baseline per Hour] ) - 1

Hires vs Same Day Last Week % =
VAR lastWeek = CALCULATE ( [Hires], DATEADD ( dim_date[date], -7, DAY ) )
RETURN DIVIDE ( [Hires] - lastWeek, lastWeek )

Departures = SUM ( fact_station_daily[departures] )
Arrivals   = SUM ( fact_station_daily[arrivals] )
Net Flow   = SUM ( fact_station_daily[net_flow] )
```

## 4. Report pages

**Overview**
- Cards: `Hires`, `Hires per Day`, `E-bike Share`.
- Line chart: `dim_date[date]` × `Hires`, with `dim_date[event]` in the tooltip. The Tube strike (8–11 Sep 2025) and the 5 Aug data gap stand out.
- Line chart: `dim_hour[hour]` × `Avg Hires per Hour`, legend `dim_date[is_working_day]`. This shows commuter peaks against the weekend leisure curve.
- Slicers: `dim_date[year_month]`, `dim_date[season]`, `dim_date[is_working_day]`.

**Weather**
- Clustered column: `dim_weather_hour[rain_band]` × `Rain Effect %`, filtered to hours 7–21.
- Scatter: `dim_date[date]` as details, X = average `temp_c`, Y = `Hires`, legend `is_working_day`.
- Matrix: rows `dim_weather_hour[temp_band]`, columns `rain_band`, values `Avg Hires per Hour`.

**Stations**
- Map (or Azure Map): latitude/longitude from `dim_station`, bubble size `Departures`, colour `Net Flow` (diverging, centre 0).
- Two tables: top 10 by `Departures`, and top 10 by absolute `Net Flow`. These are the rebalancing hotspots.

## 5. Refresh

Point the data source at a OneDrive or SharePoint copy of `data/gold/` (or the Fabric lakehouse), and schedule a refresh after the monthly GitHub Actions run (`.github/workflows/refresh.yml`).
