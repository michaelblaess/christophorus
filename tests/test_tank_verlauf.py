"""Tankverlauf: Fuellstand je Tag, Pruefung je Abschnitt und Anzeige im Kalender."""

import asyncio
from datetime import date

from textual.app import App, ComposeResult

from christo.i18n import load_locale
from christo.models.trip import MonthData, Trip
from christo.services.tank_verlauf import (
    STATUS_OK,
    STATUS_ZU_VIELE_KM,
    STATUS_ZU_WENIG_KM,
    berechne_tankverlauf,
)
from christo.widgets.calendar_view import CalendarView, DayTile

TANK = 56.0
SOLL = 8.0


def _fahrt(fid: int, tag: str, km_start: int, km_end: int) -> Trip:
    return Trip(id=fid, date=tag, category="private", km_start=km_start, km_end=km_end, km_private=km_end - km_start)


def _tanken(fid: int, tag: str, km: int, liter: float, voll: bool = True) -> Trip:
    return Trip(
        id=fid,
        date=tag,
        category="fuel_private",
        km_start=km,
        km_end=km,
        fuel_liters=liter,
        fuel_full_tank=voll,
    )


def _november(liter_am_ende: float) -> list[Trip]:
    # 500 km zwischen zwei Volltankungen, Soll also 40 L
    return [
        _tanken(1, "2025-11-03", 1000, 50.0),
        _fahrt(2, "2025-11-04", 1000, 1300),
        _fahrt(3, "2025-11-06", 1300, 1500),
        _tanken(4, "2025-11-07", 1500, liter_am_ende),
    ]


def test_passende_tankung_ist_ok_und_der_stand_sinkt_je_tag() -> None:
    verlauf = berechne_tankverlauf(_november(40.0), TANK, SOLL, winterzuschlag=False)
    assert [a.status for a in verlauf.abschnitte] == [STATUS_OK]
    assert verlauf.stand[date(2025, 11, 4)] == TANK - 24.0
    assert verlauf.stand[date(2025, 11, 6)] == TANK - 40.0
    assert verlauf.stand[date(2025, 11, 7)] == TANK
    # Am 05.11. gab es keine Fahrt, es gilt der Stand vom Vortag
    assert verlauf.stand_am(date(2025, 11, 5)) == TANK - 24.0
    assert verlauf.stand_am(date(2025, 11, 2)) is None


def test_zu_viel_getankt_heisst_es_fehlen_kilometer() -> None:
    verlauf = berechne_tankverlauf(_november(56.0), TANK, SOLL, winterzuschlag=False)
    abschnitt = verlauf.abschnitte[0]
    assert abschnitt.status == STATUS_ZU_WENIG_KM
    assert abschnitt.km_differenz(SOLL) == 200


def test_zu_wenig_getankt_heisst_es_sind_zu_viele_kilometer() -> None:
    verlauf = berechne_tankverlauf(_november(25.0), TANK, SOLL, winterzuschlag=False)
    assert verlauf.abschnitte[0].status == STATUS_ZU_VIELE_KM
    assert verlauf.abschnitte[0].km_differenz(SOLL) == -188


def test_winterzuschlag_laesst_mehr_verbrauch_durch() -> None:
    # 52 L auf 500 km sind 10,4 l/100 km: ueber 20 %, aber unter 35 %
    assert berechne_tankverlauf(_november(52.0), TANK, SOLL, winterzuschlag=False).abschnitte[0].status != STATUS_OK
    assert berechne_tankverlauf(_november(52.0), TANK, SOLL, winterzuschlag=True).abschnitte[0].status == STATUS_OK


def test_zwei_volltankungen_am_selben_tag_werden_zusammengefasst() -> None:
    trips = [
        _tanken(1, "2025-10-29", 1000, 40.0),
        _fahrt(2, "2025-10-31", 1000, 1200),
        _tanken(3, "2025-10-31", 1200, 16.0),
        _fahrt(4, "2025-10-31", 1200, 1300),
        _tanken(5, "2025-10-31", 1300, 30.0),
    ]
    tag = berechne_tankverlauf(trips, TANK, SOLL, winterzuschlag=False).abschnitt_endet_am(date(2025, 10, 31))
    assert tag is not None
    assert (tag.km, tag.liter_ist, tag.status) == (300, 46.0, STATUS_ZU_WENIG_KM)


def test_nach_der_rueckgabe_gibt_es_keinen_tankstand() -> None:
    trips = [*_november(40.0), Trip(id=9, date="2025-11-10", category="return")]
    verlauf = berechne_tankverlauf(trips, TANK, SOLL, winterzuschlag=False)
    assert verlauf.stand_am(date(2025, 11, 10)) == TANK
    assert verlauf.stand_am(date(2025, 11, 11)) is None


def test_vor_der_ersten_volltankung_ist_der_stand_unbekannt() -> None:
    trips = [_fahrt(1, "2025-11-01", 900, 1000), *_november(40.0)]
    verlauf = berechne_tankverlauf(trips, TANK, SOLL)
    assert date(2025, 11, 1) not in verlauf.stand


def test_ohne_fahrzeugdaten_gibt_es_keinen_verlauf() -> None:
    verlauf = berechne_tankverlauf(_november(56.0), 0.0, SOLL)
    assert verlauf.stand == {}
    assert verlauf.abschnitte == []


class _NurKalender(App[None]):
    def compose(self) -> ComposeResult:
        yield CalendarView(id="kal")


def _kacheln(trips: list[Trip]) -> dict[date, tuple[set[str], str]]:
    load_locale("de")

    async def lauf() -> dict[date, tuple[set[str], str]]:
        app = _NurKalender()
        async with app.run_test(size=(160, 50)) as pilot:
            verlauf = berechne_tankverlauf(trips, TANK, SOLL, winterzuschlag=False)
            app.query_one(CalendarView).load_data(MonthData(year=2025, month=11, trips=trips), tank_verlauf=verlauf)
            await pilot.pause()
            return {
                kachel._date: (set(kachel.classes), str(kachel.render()))
                for kachel in app.query(DayTile)
                if not kachel._is_outside
            }

    return asyncio.run(lauf())


def test_kalender_markiert_den_ganzen_abschnitt_und_nennt_soll_und_ist() -> None:
    kacheln = _kacheln(_november(56.0))
    for tag in (4, 5, 6, 7):
        assert "tank-zu-wenig-km" in kacheln[date(2025, 11, tag)][0]
    assert "tank-zu-wenig-km" not in kacheln[date(2025, 11, 3)][0]
    assert "tank-zu-wenig-km" not in kacheln[date(2025, 11, 8)][0]
    tanktag = kacheln[date(2025, 11, 7)][1]
    assert "Soll 40L Ist 56L" in tanktag
    assert "fehlen ~200 km" in tanktag


def test_kalender_zeigt_den_fuellstand_ohne_markierung_wenn_alles_passt() -> None:
    kacheln = _kacheln(_november(40.0))
    assert not any(c.startswith("tank-") for klassen, _ in kacheln.values() for c in klassen)
    assert "16L" in kacheln[date(2025, 11, 6)][1]
    assert "Soll" not in kacheln[date(2025, 11, 7)][1]
