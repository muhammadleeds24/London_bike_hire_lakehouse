"""Run the full pipeline: bronze -> silver -> gold -> quality checks.

python -m lakehouse.run              # everything
python -m lakehouse.run --skip-ingest
"""

import argparse
import sys
import time

from lakehouse import gold, quality, silver


def main(skip_ingest: bool = False) -> int:
    t0 = time.perf_counter()
    if not skip_ingest:
        import requests

        from lakehouse import ingest

        with requests.Session() as s:
            for name, fn in ingest.SOURCES.items():
                print(f"[bronze] {name}")
                fn(s)
    print("[silver]", silver.run())
    print("[gold]  ", gold.run())
    results = quality.run()
    for name, ok in results:
        print(("  PASS " if ok else "  FAIL ") + name)
    print(f"Done in {time.perf_counter() - t0:.0f}s")
    return 0 if all(ok for _, ok in results) else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-ingest", action="store_true")
    sys.exit(main(ap.parse_args().skip_ingest))
