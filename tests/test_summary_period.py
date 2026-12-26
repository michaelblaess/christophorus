"""Die Summenzeile zeigt Monatswerte, nur in der Jahresliste die des Jahres."""

from pathlib import Path
from typing import Any

import pytest
from textual.widgets import Tabs

from christo.app import FahrtenbuchApp
from christo.models.settings import GlobalConfig
from christo.models.vehicle import Vehicle
from christo.services.fahrtenbuch import Fahrtenbuch
from christo.widgets.summary_panel import SummaryPanel
from tests.conftest import make_trip


@pytest.fixture
def fahrtenbuch(tmp_path: Path, vehicle: Vehicle) -> Path:
    pfad = tmp_path / "fahrtenbuch"
    pfad.mkdir()
    fb = Fahrtenbuch.create(pfad, vehicle)
    fb.database.add_trip(make_trip("2024-04-02", 300))
    fb.database.add_trip(make_trip("2024-05-02", 50))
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


@pytest.mark.parametrize(("reiter", "km"), [("tab-list", 50), ("tab-calendar", 50), ("tab-list-year", 350)])
@pytest.mark.parametrize("aktion", ["action_check_plausibility", "_refresh_all_views"])
async def test_summary_keeps_the_period_of_the_view(fahrtenbuch: Path, reiter: str, km: int, aktion: str) -> None:
    app = FahrtenbuchApp()
    async with app.run_test(size=(140, 45)) as pilot:
        await _ruhe(pilot)
        app.query_one("#view-tabs", Tabs).active = reiter
        await _ruhe(pilot)
        getattr(app, aktion)()
        await _ruhe(pilot)
        daten = app.query_one("#summary-panel", SummaryPanel)._month_data
        assert daten is not None
        assert daten.km_total == km
