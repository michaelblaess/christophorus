"""Die Belegansicht der TUI zeigt auch Belege ohne Fahrt mit Datum und Bezug."""

from __future__ import annotations

from pathlib import Path

from textual.app import App, ComposeResult
from textual.widgets import DataTable, Tab, Tabs

from christo.i18n import load_locale
from christo.widgets.documents_view import DocumentsView


class _Rahmen(App[None]):
    def __init__(self) -> None:
        super().__init__()
        self.fremde_reiter: list[str] = []

    def compose(self) -> ComposeResult:
        yield DocumentsView(id="docs")

    def on_tabs_tab_activated(self, event: Tabs.TabActivated) -> None:
        self.fremde_reiter.append(event.tab.id or "")


def _zeilen(app: _Rahmen) -> list[list[str]]:
    tabelle = app.query_one("#docs-data", DataTable)
    return [[str(zelle) for zelle in tabelle.get_row_at(i)] for i in range(tabelle.row_count)]


async def test_offene_und_zugeordnete_belege_stehen_in_eigenen_reitern(tmp_path: Path) -> None:
    load_locale("de")
    belege: list[dict[str, object]] = [
        {
            "id": 5,
            "trip_id": None,
            "blacklist_id": None,
            "path": r"belege\tanken\2025-07-31 1413 tanken Musterstation Beispielort.pdf",
        },
        {
            "id": 1,
            "trip_id": 3,
            "blacklist_id": None,
            "path": r"belege\tanken\2025-01-11 1708 tanken HEM.jpg",
            "trip_date": "2025-01-11",
            "trip_time_from": "17:00",
            "trip_purpose": "Tanken",
            "trip_category": "fuel_private",
            "trip_fuel_liters": 44.68,
        },
        {
            "id": 7,
            "trip_id": None,
            "blacklist_id": None,
            "vehicle": 1,
            "path": r"belege\sonstiges\2025-02-18 sonstiges FINN 667,00.pdf",
        },
    ]
    app = _Rahmen()
    async with app.run_test(size=(160, 20)) as pilot:
        await pilot.pause()
        ansicht = app.query_one(DocumentsView)
        ansicht.load_data(belege, tmp_path)
        await pilot.pause()
        offen = _zeilen(app)
        reiter = [str(tab.label) for tab in app.query(Tab)]

        # Umschalten auf die zugeordneten Belege, wie ein Klick auf den Reiter
        app.query_one("#docs-part", Tabs).active = DocumentsView.PART_ASSIGNED
        await pilot.pause()
        zugeordnet = _zeilen(app)
        # Die App darf den Reiterwechsel nicht als Wechsel der Hauptansicht sehen
        assert not app.fremde_reiter

    assert reiter == ["Offen (1)", "Zugeordnet (2)"]
    assert offen == [["offen", "31.07.2025", "14:13", "Tanken: Musterstation Beispielort", "", offen[0][5]]]
    assert len(zugeordnet) == 2
    assert zugeordnet[0][:3] == ["Fahrt", "11.01.2025", "17:00"]
    assert zugeordnet[1][:2] == ["Fahrzeug", "18.02.2025"]
