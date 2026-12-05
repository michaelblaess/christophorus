"""Anlieferung und Rueckgabe stehen in der Fahrtenliste mit Namen, Werkstatt hat das Kuerzel S."""

import asyncio
from pathlib import Path

from textual.app import App, ComposeResult
from textual.widgets import DataTable

from christo.models.trip import MonthData, Trip
from christo.services.database import Database
from christo.widgets.trip_table import TripTable


class _NurTabelle(App[None]):
    def compose(self) -> ComposeResult:
        yield TripTable(id="tt")


def _zeile(trip: Trip) -> list[str]:
    async def lauf() -> list[str]:
        app = _NurTabelle()
        async with app.run_test() as pilot:
            tt = app.query_one(TripTable)
            tt.load_data(MonthData(year=2025, month=12, trips=[trip]))
            await pilot.pause()
            tabelle = tt.query_one(DataTable)
            return [str(z) for z in tabelle.get_row_at(0)]

    return asyncio.run(lauf())


def test_rueckgabe_zeigt_kategorie_statt_leerem_ziel() -> None:
    zellen = _zeile(Trip(id=1, date="2025-12-22", time_from="13:30", category="return"))
    text = " ".join(zellen)
    assert "Rückgabe" in text
    assert "0" not in [z.strip() for z in zellen]


def test_normale_fahrt_behaelt_ihr_ziel() -> None:
    trip = Trip(
        id=2,
        date="2025-12-03",
        destination="Markt Beispielort\nAdresse",
        category="private",
        km_start=10,
        km_end=12,
        km_private=2,
    )
    zellen = _zeile(trip)
    assert "Markt Beispielort" in zellen
    assert "Rückgabe" not in " ".join(zellen)


def test_werkstatt_bekommt_kuerzel_s(tmp_path: Path) -> None:
    db = Database(tmp_path)
    db.open()
    assert db.get_category_codes().get("service") == "S"
