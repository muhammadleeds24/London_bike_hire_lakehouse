# London bike hire & weather: a medallion lakehouse

![CI](https://github.com/muhammadleeds24/London_bike_hire_lakehouse/actions/workflows/ci.yml/badge.svg)

An end-to-end data engineering and analytics project on **9 million Santander Cycles journeys** (TfL open data, June 2025 – May 2026), joined to hourly London weather and UK bank holidays.

**Question:** how much do rain, temperature and the calendar drive London's bike-hire demand, and where does the network fall out of balance?

![Daily hires with flagged events](reports/figures/01_daily_hires_events.png)

## Key findings

| | |
|---|---|
| **Rain** | Light rain cuts hires by **~17%**, moderate rain by **~36%**, compared with dry hours at the same time of day, day type and month |
| **Who's put off** | Leisure riders more than commuters: **−24%** in rain at weekends vs **−18%** on working days |
| **Temperature** | Demand rises **~42%** from 0°C to 20°C (model, all else equal), then plateaus |
| **Cost of rain** | About **186,000 hires** lost over the year, 13% of demand in wet hours |
| **Weather adds signal** | Adding weather to the model cuts hourly error by **35%** (MAE 163 → 107 hires/hour; R² 0.91 → 0.95) |
| **Events** | The RMT Tube strike (8–11 Sep 2025) nearly doubled demand: **45,384** hires on 9 Sep |
| **Rebalancing** | Main-line stations empty out (Waterloo −7,800 bikes/yr); office districts fill up (St James's Square +12,200) |

## Architecture

```
TfL journey CSVs (24 files, 1.5 GB) ─┐
TfL BikePoint API (stations) ────────┤      BRONZE            SILVER                      GOLD (star schema)
Open-Meteo hourly weather ───────────┼──►  raw files    ──►  typed, validated,     ──►  dim_date  dim_hour  dim_station
GOV.UK bank holidays ────────────────┘     + manifest        de-duplicated,              dim_weather_hour
                                           (SHA-256)         rejects with reasons        fact_journeys (9.0M)
                                                                                         fact_hourly_demand (8,760)
                                                                                         fact_station_daily (291k)
                                                                         │
                                       11 automated quality checks ◄─────┤
                                                                         ▼
                                     Notebooks · demand model · Streamlit dashboard · Power BI · Fabric
```

| Layer | Tooling | Detail |
|---|---|---|
| Bronze | `requests`, idempotent downloads | Files land exactly as received. A manifest records URL, size, SHA-256 and load time |
| Silver | DuckDB SQL | Casts types and applies 8 reject rules (sub-1-minute trips, over 24 h, missing end time…). De-duplicates on journey ID. **Every dropped row is kept with its reason** |
| Gold | DuckDB SQL → Parquet | Star schema, with journeys partitioned by month. `dim_date.event` flags unrepresentative days |
| Quality | `lakehouse/quality.py` | Completeness, uniqueness, reconciliation between facts, plausibility, and "every abnormal day is explained". The pipeline exits non-zero if any check fails |

The full pipeline runs in **about 25 seconds** after download.

### Data quality, in numbers

- **9,015,438** journeys kept. **77,606 rejected (0.85%)**: 71,496 under 1 minute (failed undocks), 5,857 over 24 hours, 184 never closed, 66 ending before they started, 3 outside the period.
- **0 duplicates** across file boundaries. The de-duplication step is there, and the check confirms TfL splits extracts cleanly.
- **98.1%** of journeys match a station in TfL's current network. Closed or renumbered stations stay in `dim_station`, flagged.
- **Pipeline validation against an outside source:** TfL reported 45,898 hires on 9 Sep 2025 (strike day). This pipeline counts 45,384 after cleaning, within 1.1%.
- **Anomaly found:** 5 Aug 2025 has only 184 journeys in TfL's own extract (a source gap, not a pipeline bug). It's flagged and excluded.

## Dashboard

```bash
streamlit run app/dashboard.py
```

The small gold tables are committed, so the dashboard works straight after cloning, with no download needed.

![Dashboard](reports/figures/dashboard_overview.png)
![Weather tab](reports/figures/dashboard_weather.png)

## Demand model

`HistGradientBoostingRegressor` with Poisson loss on hourly hires. Cross-validation is **grouped by day** so hours from the same day never leak between train and test. Event days are excluded.

| Model | MAE (hires/hour) | R² |
|---|---|---|
| Seasonal average (hour × day type × month) | 163.3 | 0.910 |
| Gradient boosting: calendar only | 154.7 | 0.912 |
| **Gradient boosting: calendar + weather** | **106.7** | **0.954** |

The rain cost is a counterfactual: each wet hour is predicted again with precipitation set to zero.

## Run it yourself

```bash
python -m venv .venv && .venv\Scripts\activate        # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt && pip install -e .
python -m lakehouse.run                # download (≈1.5 GB) + bronze → silver → gold + quality checks
python -m lakehouse.run --skip-ingest  # rebuild from files already downloaded
streamlit run app/dashboard.py
pytest                                 # pipeline rules on fixtures, model behaviour, dashboard smoke test
```

## Repository layout

```
src/lakehouse/     config · ingest (bronze) · silver · gold · quality · model · run
sql/               silver_journeys.sql · gold.sql
notebooks/         01 pipeline & data quality · 02 weather & demand analysis
app/dashboard.py   Streamlit dashboard
docs/              Power BI guide (relationships, DAX measures, report pages)
fabric/            PySpark notebook versions for a Microsoft Fabric lakehouse (Delta tables)
tests/             pytest with a hand-built CSV fixture covering every reject rule
.github/workflows  CI (lint + tests) · monthly scheduled refresh with quality gate
```

## Limitations

- One weather point (central London) for the whole network.
- One year of data, so there's only one example of each season.
- Hourly rain totals don't show *when* in the hour the rain fell.
- Heavy rain occurred in only 7 daytime hours, too few for a reliable estimate.
- The Fabric notebooks mirror the tested DuckDB logic but haven't been run on a live Fabric capacity.

## Data sources & licence

- Journey data and BikePoint: **Transport for London**, *Powered by TfL Open Data*, under the [Open Government Licence v2.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/2/). Contains OS data © Crown copyright and database rights.
- Weather: [Open-Meteo](https://open-meteo.com/) historical API (CC BY 4.0).
- Bank holidays: [GOV.UK](https://www.gov.uk/bank-holidays), Open Government Licence.
- Tube strike figure for validation: TfL, as reported by *Cycling Weekly* (September 2025).

---
Muhammad Arhum · MSc Data Science, Leeds Beckett University
