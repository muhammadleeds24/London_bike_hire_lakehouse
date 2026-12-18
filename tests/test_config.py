import re
from datetime import date, timedelta

from lakehouse.config import END_DATE, JOURNEY_FILES, START_DATE


def _dates(name):
    a, b = re.search(r"Extract(\d{2}\w{3}\d{4})-(\d{2}\w{3}\d{4})", name).groups()
    from datetime import datetime

    return datetime.strptime(a, "%d%b%Y").date(), datetime.strptime(b, "%d%b%Y").date()


def test_journey_files_cover_the_period_without_gaps():
    spans = sorted(_dates(f) for f in JOURNEY_FILES)
    assert spans[0][0] == date.fromisoformat(START_DATE)
    assert spans[-1][1] == date.fromisoformat(END_DATE)
    for (_, end), (start, _) in zip(spans, spans[1:], strict=False):
        assert start <= end + timedelta(days=1)
