# Fragment projektu Jarvis – wersja pokazowa. Kod tylko do wglądu (patrz LICENSE).
"""Trasy z Traccara przypisane do dnia, w którym się ZACZĘŁY (czas lokalny, Europe/Warsaw). Czyste funkcje + fetch.

Traccar /api/reports/trips liczy trasy tylko z pozycji w oknie [from, to], więc trasę przecinającą granicę okna
ucina: zaczęta przed `from` pojawia się z początkiem = from, a trwająca po `to` kończy się na `to`. Dlatego:
  - okno dla dni D1..D2 = [D1 00:00 − SPILL, D2+1 00:00 + SPILL] (SPILL = TRIP_SPILL_H, domyślnie 6 h),
  - bierzemy tylko trasy ze startem w [D1 00:00, D2+1 00:00) – zaczęte wcześniej należą do poprzedniego dnia
    (cofnięcie o SPILL pokazuje ich prawdziwy, wcześniejszy start),
  - trasa ze startem w zakresie, ucięta na końcu okna, dociągana jest kolejnymi dobami (max 3) i liczona w całości.
Granice dni liczone w TZ przez datetime.combine, więc dni ze zmianą czasu mają 23/25 h, nie 24.
"""
import datetime as dt

MAX_EXTEND_DAYS = 3


def parse_ts(s, tz):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(tz)


def day_start(d, tz):
    return dt.datetime.combine(d, dt.time.min, tzinfo=tz)


def trips_in_days(d1, d2, fetch, tz, spill_h=6, now=None, with_all=False):
    """Trasy ze startem w dniach d1..d2 (włącznie), każda w całości i raz.
    fetch(from_dt, to_dt) -> lista tras Traccara (startTime/endTime ISO, distance w m).
    with_all=True -> (wybrane, wszystkie z okna) – „wszystkie” do foreign_until."""
    start, end = day_start(d1, tz), day_start(d2 + dt.timedelta(days=1), tz)
    spill = dt.timedelta(hours=spill_h)
    f_from, f_to = start - spill, end + spill
    now = now or dt.datetime.now(tz)
    for _ in range(MAX_EXTEND_DAYS + 1):
        trips = [t for t in (fetch(f_from, f_to) or []) if t.get("startTime")]
        kept = [t for t in trips if start <= parse_ts(t["startTime"], tz) < end]
        cut = any(t.get("endTime") and parse_ts(t["endTime"], tz) >= f_to - dt.timedelta(minutes=1) for t in kept)
        if not cut or f_to >= now:
            break
        f_to += dt.timedelta(days=1)  # trasa ucięta końcem okna: dociągnij
    return (kept, trips) if with_all else kept


def trips_for_day(d, fetch, tz, spill_h=6, now=None):
    return trips_in_days(d, d, fetch, tz, spill_h, now)


def km(trips):
    return sum((t.get("distance") or 0) for t in trips) / 1000


def by_day(trips, tz):
    """{'YYYY-MM-DD': km} wg dnia startu."""
    out = {}
    for t in trips:
        k = parse_ts(t["startTime"], tz).date().isoformat()
        out[k] = out.get(k, 0) + (t.get("distance") or 0) / 1000
    return out


def foreign_until(trips_window, d, tz):
    """Koniec ostatniej trasy zaczętej przed dniem d, a trwającej po jego północy (żeby jej punkty
    nie trafiły na mapę dnia d). None, gdy takiej nie ma."""
    s = day_start(d, tz)
    ends = [parse_ts(t["endTime"], tz) for t in trips_window
            if t.get("startTime") and t.get("endTime") and parse_ts(t["startTime"], tz) < s < parse_ts(t["endTime"], tz)]
    return max(ends) if ends else None
