"""Das Tagebuch in der TUI: Reiter, Notizdialog, Stift im Kalender und Fahrt aus einer Notiz."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from textual.widgets import Checkbox, DataTable, Input, Static, Tab, Tabs, TextArea

from christo.app import FahrtenbuchApp
from christo.models.settings import GlobalConfig
from christo.models.vehicle import Vehicle
from christo.screens.confirm_screen import ConfirmScreen
from christo.screens.diary_screen import DiaryScreen
from christo.screens.trip_screen import TripScreen
from christo.services.database import Database
from christo.services.fahrtenbuch import Fahrtenbuch
from christo.widgets.calendar_view import DayTile
from tests.conftest import make_trip

GROESSE = (160, 60)
TEXT = "Morgens getankt [voll], danach Markt"


@pytest.fixture
def fahrtenbuch(tmp_path: Path, vehicle: Vehicle) -> Path:
    pfad = tmp_path / "fahrtenbuch"
    pfad.mkdir()
    fb = Fahrtenbuch.create(pfad, vehicle)
    fb.database.add_trip(make_trip("2024-05-02", 50, destination="Kunde Nord"))
    fb.database.add_diary_entry("2024-05-03", TEXT, 10050)
    fb.database.set_setting("last_viewed_year", "2024")
    fb.database.set_setting("last_viewed_month", "5")
    fb.close()
    config = GlobalConfig.load()
    config.last_opened_path = str(pfad)
    config.save()
    return pfad


async def _ruhe(pilot: Any) -> None:
    for _ in range(4):
        await pilot.pause()


async def _reiter(app: FahrtenbuchApp, pilot: Any, name: str) -> None:
    await _ruhe(pilot)
    app.query_one("#view-tabs", Tabs).active = name
    await _ruhe(pilot)


def _db(app: FahrtenbuchApp) -> Database:
    assert app._fahrtenbuch is not None
    return app._fahrtenbuch.database


async def test_tab_lists_notes_and_counts_the_open_ones(fahrtenbuch: Path) -> None:
    app = FahrtenbuchApp()
    async with app.run_test(size=GROESSE) as pilot:
        await _reiter(app, pilot, "tab-diary")
        table = app.query_one("#diary-data", DataTable)
        assert [str(zelle) for zelle in table.get_row_at(0)] == ["03.05.2024", "Fr", "offen", "10.050", "", TEXT]
        assert str(app.query_one("#tab-diary", Tab).label) == "Tagebuch (1)"


async def test_new_note_is_saved_with_ctrl_s(fahrtenbuch: Path) -> None:
    app = FahrtenbuchApp()
    async with app.run_test(size=GROESSE) as pilot:
        await _reiter(app, pilot, "tab-diary")
        app.action_new_trip()
        await _ruhe(pilot)
        screen = app.screen
        assert isinstance(screen, DiaryScreen)
        assert screen.query_one("#diary-text", TextArea).has_focus
        screen.query_one("#diary-date", Input).value = "04.05.2024"
        await pilot.press("a", "b", "ctrl+s")
        await _ruhe(pilot)
        neu = _db(app).get_diary_entries()[0]
        assert (neu["date"], neu["text"], neu["odometer"], bool(neu["done"])) == ("2024-05-04", "ab", None, False)
        assert app.query_one("#diary-data", DataTable).row_count == 2


@pytest.mark.parametrize(
    ("feld", "wert"),
    [("#diary-date", "31.02.2024"), ("#diary-km", "12,5"), ("#diary-km", "abc"), ("#diary-km", "0")],
)
async def test_invalid_input_keeps_the_dialog_open(fahrtenbuch: Path, feld: str, wert: str) -> None:
    app = FahrtenbuchApp()
    async with app.run_test(size=GROESSE) as pilot:
        await _reiter(app, pilot, "tab-diary")
        app._show_diary_entry(0)
        await _ruhe(pilot)
        app.screen.query_one("#diary-text", TextArea).text = "Notiz"
        app.screen.query_one(feld, Input).value = wert
        await pilot.press("ctrl+s")
        await _ruhe(pilot)
        assert isinstance(app.screen, DiaryScreen)
        assert len(_db(app).get_diary_entries()) == 1


async def test_escape_changes_nothing(fahrtenbuch: Path) -> None:
    app = FahrtenbuchApp()
    async with app.run_test(size=GROESSE) as pilot:
        await _reiter(app, pilot, "tab-diary")
        app.query_one("#diary-data", DataTable).focus()
        await pilot.press("enter")
        await _ruhe(pilot)
        assert isinstance(app.screen, DiaryScreen)
        app.screen.query_one("#diary-done", Checkbox).value = True
        await pilot.press("x", "escape")
        await _ruhe(pilot)
        eintrag = _db(app).get_diary_entries()[0]
        assert (eintrag["text"], bool(eintrag["done"])) == (TEXT, False)


async def test_trip_from_note_is_linked_and_note_done(fahrtenbuch: Path) -> None:
    app = FahrtenbuchApp()
    async with app.run_test(size=GROESSE) as pilot:
        await _reiter(app, pilot, "tab-diary")
        eintrag = _db(app).get_diary_entries()[0]["id"]
        app._show_diary_entry(eintrag)
        await _ruhe(pilot)
        app.screen.query_one("#btn-trip").press()  # type: ignore[attr-defined]
        await _ruhe(pilot)
        assert isinstance(app.screen, TripScreen)
        assert TEXT in str(app.screen.query_one("#diary-note", Static).render())
        assert app.screen.query_one("#input-date", Input).value == "03.05.2024"

        app.screen.dismiss(make_trip("2024-05-03", 20, destination="Markt"))
        await _ruhe(pilot)
        assert [fahrt.destination for fahrt in _db(app).get_diary_trips(eintrag)] == ["Markt"]
        assert app.query_one("#diary-data", DataTable).get_row_at(0)[2].plain == "erledigt"
        assert str(app.query_one("#tab-diary", Tab).label) == "Tagebuch"


async def test_cancelled_trip_leaves_the_note_open(fahrtenbuch: Path) -> None:
    app = FahrtenbuchApp()
    async with app.run_test(size=GROESSE) as pilot:
        await _reiter(app, pilot, "tab-diary")
        app._show_diary_entry(_db(app).get_diary_entries()[0]["id"])
        await _ruhe(pilot)
        app.screen.query_one("#btn-trip").press()  # type: ignore[attr-defined]
        await _ruhe(pilot)
        await pilot.press("escape")
        await _ruhe(pilot)
        eintrag = _db(app).get_diary_entries()[0]
        assert (bool(eintrag["done"]), eintrag["trip_count"]) == (False, 0)


async def test_delete_asks_first(fahrtenbuch: Path) -> None:
    app = FahrtenbuchApp()
    async with app.run_test(size=GROESSE) as pilot:
        await _reiter(app, pilot, "tab-diary")
        for antwort, uebrig in ((False, 1), (True, 0)):
            app.action_delete_trip()
            await _ruhe(pilot)
            assert isinstance(app.screen, ConfirmScreen)
            app.screen.dismiss(antwort)
            await _ruhe(pilot)
            assert len(_db(app).get_diary_entries()) == uebrig


async def test_calendar_pencil_opens_the_note_and_the_rest_the_trip(fahrtenbuch: Path) -> None:
    app = FahrtenbuchApp()
    async with app.run_test(size=GROESSE) as pilot:
        await _ruhe(pilot)
        notiz = _db(app).add_diary_entry("2024-05-02", "Notiz am Fahrttag")
        await _reiter(app, pilot, "tab-calendar")
        kachel = next(k for k in app.query(DayTile) if k._date.isoformat() == "2024-05-02")
        assert "\u270e" in str(kachel.render())

        # Rahmen und Innenabstand: der Stift steht in Spalte 2, Zeile 1
        await pilot.click(kachel, offset=(2, 1))
        await _ruhe(pilot)
        assert isinstance(app.screen, DiaryScreen)
        assert app.screen._entry is not None and app.screen._entry["id"] == notiz
        await pilot.press("escape")
        await _ruhe(pilot)

        kachel = next(k for k in app.query(DayTile) if k._date.isoformat() == "2024-05-02")
        await pilot.click(kachel, offset=(6, 1))
        await _ruhe(pilot)
        assert isinstance(app.screen, TripScreen)


async def test_anonymous_mode_hides_the_text_and_blocks_the_dialog(fahrtenbuch: Path) -> None:
    app = FahrtenbuchApp()
    async with app.run_test(size=GROESSE) as pilot:
        await _reiter(app, pilot, "tab-diary")
        app.action_toggle_anon()
        await _ruhe(pilot)
        assert "Markt" not in str(app.query_one("#diary-data", DataTable).get_row_at(0)[5])
        app.action_new_trip()
        await _ruhe(pilot)
        assert not isinstance(app.screen, DiaryScreen)


@pytest.mark.parametrize("groesse", [(80, 24), (120, 40), (160, 60)])
async def test_dialog_fits_the_terminal(fahrtenbuch: Path, groesse: tuple[int, int]) -> None:
    app = FahrtenbuchApp()
    async with app.run_test(size=groesse) as pilot:
        await _reiter(app, pilot, "tab-diary")
        app._show_diary_entry(_db(app).get_diary_entries()[0]["id"])
        await _ruhe(pilot)
        bild = app.screen.query_one("DiaryScreen > Vertical").content_region
        for feld in (
            "#diary-text",
            "#diary-date",
            "#diary-km",
            "#diary-done",
            "#btn-delete",
            "#btn-save",
            "#btn-cancel",
        ):
            region = app.screen.query_one(feld).region
            assert region.area > 0 and bild.contains_region(region), (feld, region)
        assert app.screen.query_one("#diary-text").region.height >= 4
