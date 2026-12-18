"""Paths, sources and settings for the London bike hire lakehouse."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
BRONZE, SILVER, GOLD = DATA / "bronze", DATA / "silver", DATA / "gold"
WAREHOUSE = DATA / "warehouse.duckdb"

TFL_USAGE_URL = "https://cycling.data.tfl.gov.uk/usage-stats/"
TFL_BIKEPOINT_URL = "https://api.tfl.gov.uk/BikePoint"
WEATHER_URL = "https://archive-api.open-meteo.com/v1/archive"
BANK_HOLIDAYS_URL = "https://www.gov.uk/bank-holidays.json"

# Central London (Westminster); the hire scheme covers ~100 km² so one weather point is representative
LAT, LON = 51.5074, -0.1278
WEATHER_VARS = [
    "temperature_2m",
    "apparent_temperature",
    "precipitation",
    "rain",
    "wind_speed_10m",
    "relative_humidity_2m",
    "cloud_cover",
    "weather_code",
]

# 12 months of TfL Santander Cycles journey extracts (June 2025 - May 2026)
JOURNEY_FILES = [
    "421JourneyDataExtract01Jun2025-15Jun2025.csv",
    "422JourneyDataExtract15Jun2025-30Jun2025.csv",
    "423JourneyDataExtract01Jul2025-15Jul2025.csv",
    "424JourneyDataExtract16Jul2025-31Jul2025.csv",
    "425JourneyDataExtract01Aug2025-15Aug2025.csv",
    "426JourneyDataExtract16Aug2025-31Aug2025.csv",
    "427JourneyDataExtract01Sep2025-15Sep2025.csv",
    "428JourneyDataExtract16Sep2025-30Sep2025.csv",
    "429JourneyDataExtract01Oct2025-15Oct2025.csv",
    "430JourneyDataExtract16Oct2025-31Oct2025.csv",
    "431JourneyDataExtract01Nov2025-15Nov2025.csv",
    "432JourneyDataExtract16Nov2025-30Nov2025.csv",
    "433JourneyDataExtract01Dec2025-15Dec2025.csv",
    "434JourneyDataExtract16Dec2025-31Dec2025.csv",
    "435JourneyDataExtract01Jan2026-15Jan2026.csv",
    "436JourneyDataExtract16Jan2026-31Jan2026.csv",
    "437JourneyDataExtract01Feb2026-14Feb2026.csv",
    "438JourneyDataExtract15Feb2026-28Feb2026.csv",
    "439JourneyDataExtract01Mar2026-15Mar2026.csv",
    "440JourneyDataExtract15Mar2026-31Mar2026.csv",
    "441JourneyDataExtract01Apr2026-15Apr2026.csv",
    "442JourneyDataExtract16Apr2026-30Apr2026.csv",
    "443JourneyDataExtract01May2026-16May2026.csv",
    "444JourneyDataExtract17May2026-31May2026.csv",
]
START_DATE, END_DATE = "2025-06-01", "2026-05-31"
