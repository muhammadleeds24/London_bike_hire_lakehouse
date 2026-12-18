# Fabric notebook source

# METADATA ********************
# META {"kernel_info": {"name": "synapse_pyspark"}, "dependencies": {"lakehouse": {}}}

# MARKDOWN ********************
# # 01 · Bronze: land raw files exactly as received
# Writes to the attached lakehouse under `Files/bronze/`, with a manifest row (URL, bytes, SHA-256, time) for every file.

# CELL ********************

import hashlib, json, os, datetime as dt
import requests

BRONZE = "/lakehouse/default/Files/bronze"
TFL = "https://cycling.data.tfl.gov.uk/usage-stats/"
FILES = [  # extend each fortnight as TfL publishes new extracts
    "421JourneyDataExtract01Jun2025-15Jun2025.csv",
    # ... see src/lakehouse/config.py for the full list
    "444JourneyDataExtract17May2026-31May2026.csv",
]
START, END = "2025-06-01", "2026-05-31"

def land(url, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        return
    r = requests.get(url, timeout=300); r.raise_for_status()
    open(path, "wb").write(r.content)
    with open(f"{BRONZE}/_manifest.jsonl", "a") as m:
        m.write(json.dumps({"url": url, "file": path, "bytes": len(r.content),
                            "sha256": hashlib.sha256(r.content).hexdigest(),
                            "loaded_at": dt.datetime.utcnow().isoformat()}) + "\n")

for f in FILES:
    land(TFL + f, f"{BRONZE}/journeys/{f}")
land("https://api.tfl.gov.uk/BikePoint", f"{BRONZE}/stations/bikepoint_{dt.date.today()}.json")
land("https://archive-api.open-meteo.com/v1/archive?latitude=51.5074&longitude=-0.1278"
     f"&start_date={START}&end_date={END}&timezone=Europe%2FLondon&hourly=temperature_2m,apparent_temperature,"
     "precipitation,rain,wind_speed_10m,relative_humidity_2m,cloud_cover,weather_code",
     f"{BRONZE}/weather/open_meteo_{START}_{END}.json")
land("https://www.gov.uk/bank-holidays.json", f"{BRONZE}/calendar/uk_bank_holidays.json")
