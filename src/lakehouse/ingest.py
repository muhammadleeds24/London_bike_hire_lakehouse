"""Bronze layer: land raw source data exactly as received, with a load manifest.

python -m lakehouse.ingest            # all sources
python -m lakehouse.ingest --only weather
"""

import argparse
import hashlib
import json
from datetime import UTC, datetime

import requests

from lakehouse.config import (
    BANK_HOLIDAYS_URL,
    BRONZE,
    END_DATE,
    JOURNEY_FILES,
    LAT,
    LON,
    START_DATE,
    TFL_BIKEPOINT_URL,
    TFL_USAGE_URL,
    WEATHER_URL,
    WEATHER_VARS,
)

HEADERS = {"User-Agent": "london-bike-hire-lakehouse (portfolio project)"}


def _manifest(entry: dict) -> None:
    """Append one line per landed file: what, from where, when, size and checksum."""
    BRONZE.mkdir(parents=True, exist_ok=True)
    with (BRONZE / "_manifest.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def _sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def ingest_journeys(session: requests.Session) -> None:
    out_dir = BRONZE / "journeys"
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in JOURNEY_FILES:
        dest = out_dir / name
        if dest.exists() and dest.stat().st_size > 0:
            continue  # idempotent: re-running only fetches what's missing
        tmp = dest.with_suffix(".part")
        with session.get(TFL_USAGE_URL + name, headers=HEADERS, stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
        tmp.rename(dest)
        _manifest(
            {
                "source": "tfl_journeys",
                "file": f"journeys/{name}",
                "url": TFL_USAGE_URL + name,
                "bytes": dest.stat().st_size,
                "sha256": _sha256(dest),
                "loaded_at": datetime.now(UTC).isoformat(timespec="seconds"),
            }
        )
        print(f"  ✓ {name} ({dest.stat().st_size / 1e6:.0f} MB)")


def ingest_stations(session: requests.Session) -> None:
    r = session.get(TFL_BIKEPOINT_URL, headers=HEADERS, timeout=60)
    r.raise_for_status()
    stamp = datetime.now(UTC).strftime("%Y%m%d")
    dest = BRONZE / "stations" / f"bikepoint_{stamp}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(r.text, encoding="utf-8")
    _manifest(
        {
            "source": "tfl_bikepoint",
            "file": f"stations/{dest.name}",
            "url": TFL_BIKEPOINT_URL,
            "records": len(r.json()),
            "loaded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
    )
    print(f"  ✓ {len(r.json())} docking stations")


def ingest_weather(session: requests.Session) -> None:
    params = {
        "latitude": LAT,
        "longitude": LON,
        "start_date": START_DATE,
        "end_date": END_DATE,
        "hourly": ",".join(WEATHER_VARS),
        "timezone": "Europe/London",
    }
    r = session.get(WEATHER_URL, params=params, headers=HEADERS, timeout=120)
    r.raise_for_status()
    dest = BRONZE / "weather" / f"open_meteo_hourly_{START_DATE}_{END_DATE}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(r.text, encoding="utf-8")
    _manifest(
        {
            "source": "open_meteo",
            "file": f"weather/{dest.name}",
            "url": r.url,
            "records": len(r.json()["hourly"]["time"]),
            "loaded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
    )
    print(f"  ✓ {len(r.json()['hourly']['time'])} hours of weather")


def ingest_bank_holidays(session: requests.Session) -> None:
    r = session.get(BANK_HOLIDAYS_URL, headers=HEADERS, timeout=60)
    r.raise_for_status()
    dest = BRONZE / "calendar" / "uk_bank_holidays.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(r.text, encoding="utf-8")
    n = len(r.json()["england-and-wales"]["events"])
    _manifest(
        {
            "source": "govuk_bank_holidays",
            "file": "calendar/uk_bank_holidays.json",
            "url": BANK_HOLIDAYS_URL,
            "records": n,
            "loaded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
    )
    print(f"  ✓ {n} England & Wales bank holidays")


SOURCES = {"journeys": ingest_journeys, "stations": ingest_stations, "weather": ingest_weather, "bank_holidays": ingest_bank_holidays}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=list(SOURCES))
    args = ap.parse_args()
    with requests.Session() as s:
        for name, fn in SOURCES.items():
            if args.only in (None, name):
                print(f"Ingesting {name}...")
                fn(s)
