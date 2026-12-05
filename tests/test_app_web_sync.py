"""TUI und Weboberflaeche auf derselben Datenbank: die TUI sieht fremde Aenderungen."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from textual.widgets import DataTable

from christo.app import FahrtenbuchApp
from christo.models.settings import GlobalConfig
from christo.models.vehicle import Vehicle
from christo.services import web_launcher
from christo.services.database import Database
from christo.services.fahrtenbuch import Fahrtenbuch
from tests.conftest import make_trip


async def _settle(pilot: Any) -> None:
    await pilot.pause()
    await pilot.pause()


@pytest.fixture
def fahrtenbuch(tmp_path: Path, vehicle: Vehicle) -> Path:
    pfad = tmp_path / "fahrtenbuch"
    pfad.mkdir()
    fb = Fahrtenbuch.create(pfad, vehicle)
    fb.database.add_trip(make_trip("2024-05-02", 50, destination="Kunde Nord"))
    fb.database.set_setting("last_viewed_year", "2024")
    fb.database.set_setting("last_viewed_month", "5")
    fb.close()
    config = GlobalConfig.load()
    config.last_opened_path = str(pfad)
    config.save()
    return pfad


def _zeilen(app: FahrtenbuchApp) -> int:
    return app.query_one("#trip-data", DataTable).row_count


async def test_tui_reloads_after_a_foreign_write(fahrtenbuch: Path) -> None:
    app = FahrtenbuchApp()
    async with app.run_test() as pilot:
        await _settle(pilot)
        app._check_external_changes()  # Stand merken
        vorher = _zeilen(app)

        web = Database(fahrtenbuch)
        web.open()
        try:
            web.add_trip(make_trip("2024-05-03", 20, destination="Markt"))
        finally:
            web.close()

        app._check_external_changes()
        await _settle(pilot)
        assert _zeilen(app) == vorher + 1


async def test_tui_waits_while_a_dialog_is_open(fahrtenbuch: Path) -> None:
    app = FahrtenbuchApp()
    async with app.run_test() as pilot:
        await _settle(pilot)
        app._check_external_changes()
        vorher = _zeilen(app)
        web = Database(fahrtenbuch)
        web.open()
        try:
            web.add_trip(make_trip("2024-05-03", 20, destination="Markt"))
        finally:
            web.close()

        await pilot.press("question_mark")  # irgendein Dialog
        await _settle(pilot)
        assert len(app.screen_stack) > 1
        app._check_external_changes()
        assert _zeilen(app) == vorher

        await pilot.press("escape")
        await _settle(pilot)
        app._check_external_changes()
        await _settle(pilot)
        assert _zeilen(app) == vorher + 1


async def test_w_opens_the_web(fahrtenbuch: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    aufrufe: list[Path] = []
    monkeypatch.setattr(FahrtenbuchApp, "_open_web_worker", lambda self, logbook: aufrufe.append(logbook))
    config = GlobalConfig.load()
    config.keymap_style = "classic"
    config.save()
    app = FahrtenbuchApp()
    async with app.run_test() as pilot:
        await _settle(pilot)
        await pilot.press("w")
        await _settle(pilot)
        await app.workers.wait_for_complete()
    assert aufrufe == [fahrtenbuch]


def test_probe_without_server_is_none() -> None:
    # Port 9 (discard) lauscht auf einem Entwicklerrechner nicht
    assert web_launcher.probe(port=9, timeout=0.2) is None


def test_same_logbook_ignores_case_on_windows(tmp_path: Path) -> None:
    import sys

    assert web_launcher.same_logbook(tmp_path, tmp_path / "." / "")
    if sys.platform == "win32":
        assert web_launcher.same_logbook(tmp_path, Path(str(tmp_path).upper()))
    assert not web_launcher.same_logbook(tmp_path, tmp_path / "anderes")
