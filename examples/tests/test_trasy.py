# Fragment projektu Jarvis – wersja pokazowa. Dane fikcyjne.
"""Trasy przez północ: liczone w dniu startu, bez dubli, z poprawnymi dobami przy zmianie czasu (DST).
Traccar zamockowany: ucina trasy na brzegach okna jak prawdziwe /api/reports/trips.
  python -m pytest -q examples/tests
"""
import datetime as dt
import os
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import trasy as TR  # noqa: E402
TZ = ZoneInfo("Europe/Warsaw")
NOW = dt.datetime(2027, 6, 1, tzinfo=TZ)


def T(y, mo, d, h, mi=0):
    return dt.datetime(y, mo, d, h, mi, tzinfo=TZ)


def iso(t):
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000+00:00")


class FakeTraccar:
    """Prawdziwe trasy (start, koniec, km); fetch ucina je do okna i skaluje km proporcjonalnie do czasu."""

    def __init__(self, trips):
        self.trips = trips
        self.calls = []

    def __call__(self, a, b):
        self.calls.append((a, b))
        out = []
        for s, e, km in self.trips:
            cs, ce = max(s, a), min(e, b)
            if cs >= ce:
                continue
            frac = (ce - cs) / (e - s)
            out.append({"startTime": iso(cs), "endTime": iso(ce), "distance": km * 1000 * frac,
                        "duration": (ce - cs).total_seconds() * 1000})
        return out


def day_km(fake, d):
    return round(TR.km(TR.trips_for_day(d, fake, TZ, 6, NOW)), 3)


def test_trip_across_midnight_counted_once_on_start_day():
    fake = FakeTraccar([(T(2026, 12, 10, 23, 40), T(2026, 12, 11, 0, 25), 30.0)])
    assert day_km(fake, dt.date(2026, 12, 10)) == 30.0
    assert day_km(fake, dt.date(2026, 12, 11)) == 0.0
    trips = TR.trips_for_day(dt.date(2026, 12, 10), fake, TZ, 6, NOW)
    assert len(trips) == 1 and TR.parse_ts(trips[0]["endTime"], TZ) == T(2026, 12, 11, 0, 25)


def test_dst_days():
    # 28.03.2027: 23 h (02:00 -> 03:00), 31.10.2027: 25 h
    fake = FakeTraccar([(T(2027, 3, 27, 23, 50), T(2027, 3, 28, 0, 20), 10.0),
                        (T(2027, 3, 28, 23, 30), T(2027, 3, 29, 0, 30), 20.0),
                        (T(2027, 10, 31, 1, 30), T(2027, 10, 31, 2, 30), 5.0),
                        (T(2027, 10, 31, 23, 50), T(2027, 11, 1, 0, 10), 8.0)])
    assert day_km(fake, dt.date(2027, 3, 27)) == 10.0
    assert day_km(fake, dt.date(2027, 3, 28)) == 20.0
    assert day_km(fake, dt.date(2027, 10, 31)) == 13.0
    assert day_km(fake, dt.date(2027, 11, 1)) == 0.0
