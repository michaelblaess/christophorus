"""Der Knopf "Aktueller Monat" in TUI und Web und die Regel dahinter."""

from __future__ import annotations

from datetime import date

import pytest
from textual.app import App, ComposeResult
from textual.widgets import Static

from christo.i18n import load_locale
from christo.models.vehicle import Vehicle
from christo.services.period import current_month
from christo.widgets.config_panel import TODAY_BUTTON_ID, ConfigPanel

HEUTE = date(2026, 11, 20)


def test_heute_im_vertrag_bleibt_heute() -> None:
    assert current_month("2026-01-01", "2026-12-31", HEUTE) == (2026, 11)


def test_nach_vertragsende_der_letzte_vertragsmonat() -> None:
    assert current_month("2024-12-18", "2025-12-22", HEUTE) == (2025, 12)


def test_deutsches_datumsformat_wie_in_der_echten_datenbank() -> None:
    # Die Mazda-Datenbank speichert 18.12.2024 / 22.12.2025, nicht ISO
    assert current_month("18.12.2024", "22.12.2025", HEUTE) == (2025, 12)


def test_vor_vertragsbeginn_der_erste_vertragsmonat() -> None:
    assert current_month("2027-03-05", "2028-03-04", HEUTE) == (2027, 3)


def test_ohne_vertragsdaten_der_heutige_monat() -> None:
    assert current_month("", "kaputt", HEUTE) == (2026, 11)


class _Panel(App[None]):
    def __init__(self, vehicle: Vehicle) -> None:
        super().__init__()
        self.vehicle = vehicle
        self.changes: list[tuple[int, int]] = []

    def compose(self) -> ComposeResult:
        yield ConfigPanel(vehicle=self.vehicle, year=2024, month=3, fb_path="x", id="config-panel")

    def on_config_panel_month_changed(self, event: ConfigPanel.MonthChanged) -> None:
        self.changes.append((event.year, event.month))


@pytest.mark.asyncio
async def test_knopf_springt_und_ueberlebt_den_fahrzeugwechsel(vehicle: Vehicle) -> None:
    load_locale("de")
    erwartet = current_month(vehicle.start_date, vehicle.end_date)
    app = _Panel(vehicle)
    async with app.run_test(size=(140, 30)) as pilot:
        for _ in range(5):
            await pilot.pause()
        knopf = app.query_one(f"#{TODAY_BUTTON_ID}", Static)
        assert knopf.region.width > 0, "der Knopf ist nicht sichtbar"
        assert knopf.region.right <= 140

        await pilot.click(f"#{TODAY_BUTTON_ID}")
        await pilot.pause()
        assert app.changes == [erwartet]

        # set_items baut die Zeilen neu - der Knopf muss danach wieder da sein
        app.query_one(ConfigPanel).update_vehicle(vehicle, "y")
        for _ in range(5):
            await pilot.pause()
        assert len(app.query(f"#{TODAY_BUTTON_ID}")) == 1
