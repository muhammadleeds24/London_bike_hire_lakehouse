# Microsoft Fabric version

The same medallion pipeline written as **PySpark notebooks for a Fabric lakehouse**, storing each layer as Delta tables. Use this to show the Fabric / Databricks flavour of the project. The DuckDB pipeline in `src/` is the one that runs locally and in CI.

| Notebook | Does |
|---|---|
| `01_bronze_ingest.py` | Downloads TfL journey CSVs, BikePoint stations, Open-Meteo weather and GOV.UK bank holidays into `Files/bronze/` |
| `02_silver_transform.py` | Types, validates and de-duplicates journeys into `silver_journeys`, and logs every rejected row with its reason in `silver_journeys_rejected` |
| `03_gold_model.py` | Builds the star schema (`dim_*`, `fact_*`) as Delta tables, ready for a Direct Lake Power BI semantic model |

**To use:** create a lakehouse in a Fabric workspace, then *Import notebook* for each `.py` file and attach the lakehouse. Run them in order, or chain them in a Data Factory pipeline with a schedule.

> These notebooks mirror the tested DuckDB SQL rule for rule, but they haven't been run against a live Fabric capacity here. Check them in your workspace before relying on them.
