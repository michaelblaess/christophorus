"""Der Spielraum ueber dem Tankinhalt im Einstellungsdialog der TUI."""

from __future__ import annotations

from pathlib import Path

from textual.app import App
from textual.widgets import Input

from christo.i18n import load_locale
from christo.models.settings import GlobalConfig
from christo.models.vehicle import Vehicle
from christo.screens.settings_screen import SettingsScreen
from christo.services.database import Database
from christo.services.fahrtenbuch import Fahrtenbuch


class _Rahmen(App[None]):
    def __init__(self, database: Database) -> None:
        super().__init__()
        self.database = database

    def on_mount(self) -> None:
        self.push_screen(SettingsScreen(self.database, GlobalConfig()))


async def _speichern(tmp_path: Path, eingabe: str | None) -> tuple[str, str]:
    load_locale("de")
    fb = Fahrtenbuch.create(tmp_path / "fb", Vehicle(name="Puma", tank_capacity_l=42.0))
    app = _Rahmen(fb.database)
    async with app.run_test(size=(140, 50)) as pilot:
        await pilot.pause()
        feld = app.screen.query_one("#tank-overfill", Input)
        angezeigt = feld.value
        if eingabe is not None:
            feld.value = eingabe
            app.screen.collect_app_settings({})
        await pilot.pause()
    gespeichert = fb.database.get_setting("tank_overfill_percent", "")
    fb.close()
    return angezeigt, gespeichert


async def test_the_field_shows_the_default_of_ten_percent(tmp_path: Path) -> None:
    angezeigt, gespeichert = await _speichern(tmp_path, None)
    assert angezeigt == "10"
    assert gespeichert == ""


async def test_a_german_decimal_is_saved(tmp_path: Path) -> None:
    _, gespeichert = await _speichern(tmp_path, "7,5")
    assert gespeichert == "7.5"


async def test_a_value_over_twenty_is_not_saved(tmp_path: Path) -> None:
    _, gespeichert = await _speichern(tmp_path, "25")
    assert gespeichert == ""
