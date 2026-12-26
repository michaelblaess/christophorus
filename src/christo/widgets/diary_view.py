"""Tagebuch als eigener Reiter: alle Notizen in einer Tabelle, die neuesten zuerst."""

from __future__ import annotations

from datetime import date
from typing import Any

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Vertical
from textual.message import Message
from textual.widgets import DataTable

from christo.i18n import t, weekday_short
from christo.services.formatting import format_km, iso_to_de
from christo.widgets.navigable_data_table import NavigableDataTable


def _wochentag(iso: str) -> str:
    try:
        return weekday_short(date.fromisoformat(iso).weekday())
    except ValueError:
        return ""


class DiaryView(Vertical):
    """Tabelle aller Notizen. Dialoge oeffnet die App, das Widget meldet nur den Wunsch."""

    DEFAULT_CSS = """
    DiaryView {
        height: 1fr;
        min-height: 10;
        border: solid $accent;
    }
    DiaryView DataTable {
        height: 1fr;
    }
    """

    class EntrySelected(Message):
        """Eine Notiz wurde ausgewaehlt (Enter oder Klick)."""

        def __init__(self, entry_id: int) -> None:
            super().__init__()
            self.entry_id = entry_id

    def compose(self) -> ComposeResult:
        yield NavigableDataTable(id="diary-data", cursor_type="row", zebra_stripes=True)

    def on_mount(self) -> None:
        table = self.query_one("#diary-data", DataTable)
        table.add_column(t("table.col.date"), width=12)
        table.add_column(t("table.col.weekday"), width=5)
        table.add_column(t("diary.col.status"), width=10)
        table.add_column(t("diary.col.odometer"), width=9)
        table.add_column(t("diary.col.trips"), width=8)
        table.add_column(t("diary.col.text"))

    def load_data(self, entries: list[dict[str, Any]]) -> None:
        """Zeigt die Notizen an, der Cursor bleibt auf seiner Zeile."""
        table = self.query_one("#diary-data", DataTable)
        zeile = table.cursor_row
        table.clear()
        for entry in entries:
            erledigt = bool(entry["done"])
            km = entry["odometer"]
            iso = str(entry["date"])
            table.add_row(
                Text(iso_to_de(iso), style="dim" if erledigt else "bold"),
                Text(_wochentag(iso), style="dim"),
                Text(
                    t("diary.status.done") if erledigt else t("diary.status.open"),
                    style="dim" if erledigt else "bold yellow",
                ),
                Text(format_km(int(km)) if km is not None else "", justify="right"),
                Text(str(entry["trip_count"] or ""), justify="right", style="dim"),
                # Eine Zeile je Notiz, der volle Text steht im Dialog
                Text(" ".join(str(entry["text"]).split()), style="dim" if erledigt else ""),
                key=str(entry["id"]),
            )
        if table.row_count:
            table.move_cursor(row=min(zeile, table.row_count - 1))

    def selected_id(self) -> int:
        """Die Notiz unter dem Cursor, 0 wenn die Tabelle leer ist."""
        table = self.query_one("#diary-data", DataTable)
        if not table.row_count:
            return 0
        return int(str(table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value))

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.row_key.value is not None:
            self.post_message(self.EntrySelected(int(event.row_key.value)))
