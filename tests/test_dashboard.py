from pathlib import Path

import pytest

GOLD = Path(__file__).resolve().parents[1] / "data" / "gold"
pytestmark = pytest.mark.skipif(not (GOLD / "fact_hourly_demand.parquet").exists(), reason="gold tables not built")


def test_dashboard_renders_without_errors():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app" / "dashboard.py"), default_timeout=120).run()
    assert not at.exception
    assert [m.label for m in at.metric] == ["Journeys", "Average per day", "Busiest day", "E-bike share"]


def test_dashboard_filters_change_the_numbers():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app" / "dashboard.py"), default_timeout=120).run()
    all_days = at.metric[0].value
    at.radio[0].set_value("Working days").run()
    assert not at.exception and at.metric[0].value != all_days
