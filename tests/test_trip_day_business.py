"""Ein Tag gilt als geschaeftlich, sobald eine Fahrt geschaeftliche Kilometer traegt.

Vorher zaehlte nur die Kategorie business. Ein Geschaeftsessen mit Tankstopp (Kategorie fuel)
stand deshalb im Kalender als privat.
"""

from datetime import date

from christo.models.trip import Trip, TripDay


def _tag(*kategorien: str) -> TripDay:
    tag = TripDay(day=date(2025, 8, 31))
    tag.trips.extend(Trip(category=k, km_business=10) for k in kategorien)
    return tag


def test_geschaeftliches_tanken_zaehlt_als_geschaeftlich() -> None:
    assert _tag("fuel").has_business


def test_werkstatt_zaehlt_als_geschaeftlich() -> None:
    assert _tag("service").has_business


def test_privates_tanken_zaehlt_nicht() -> None:
    assert not _tag("fuel_private", "private").has_business


def test_farbe_bleibt_fuer_tanken_und_werkstatt() -> None:
    assert _tag("fuel").primary_type == "fuel"
    assert _tag("service").primary_type == "service"
    assert _tag("business", "fuel").primary_type == "business"


def test_kalender_beschriftet_geschaeftsessen_am_wochenende_nicht_als_privat() -> None:
    from christo.widgets.calendar_view import DayTile

    tag = TripDay(day=date(2025, 8, 31))
    tag.trips.append(Trip(category="fuel", km_business=170, purpose="Geschäftsessen + Tanken", fuel_liters=38.0))
    text = str(DayTile(date(2025, 8, 31), tag).render())
    assert "170 km" in text
    assert "privat" not in text
    assert "Geschäftsessen" in text


def test_kalender_beschriftet_private_wochenendfahrt_weiter_als_privat() -> None:
    from christo.widgets.calendar_view import DayTile

    tag = TripDay(day=date(2025, 8, 30))
    tag.trips.append(Trip(category="private", km_private=41, purpose="Einkaufen"))
    assert "privat" in str(DayTile(date(2025, 8, 30), tag).render())


def test_kalender_kuerzt_feiertagsnamen_nicht() -> None:
    from christo.widgets.calendar_view import DayTile

    tag = date(2025, 10, 3)
    assert "Tag der Deutschen Einheit" in str(DayTile(tag, None, holiday_name="Tag der Deutschen Einheit").render())
