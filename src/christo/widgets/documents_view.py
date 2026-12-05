"""Belege-Ansicht als einbettbares Widget."""

from pathlib import Path
from typing import Any

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Vertical
from textual.message import Message
from textual.widgets import DataTable, Tab, Tabs

from christo.i18n import t
from christo.services import document_store
from christo.services.formatting import format_receipt
from christo.widgets.navigable_data_table import NavigableDataTable


class DocumentsView(Vertical):
    """Tabelle aller Belege/Dokumente."""

    DEFAULT_CSS = """
    DocumentsView {
        height: 1fr;
        min-height: 10;
        border: solid $accent;
    }
    DocumentsView DataTable {
        height: 1fr;
    }
    DocumentsView #docs-part {
        height: 2;
    }
    """

    PART_OPEN = "docs-part-open"
    PART_ASSIGNED = "docs-part-assigned"

    class DocumentOpened(Message):
        """Wird gesendet wenn der Benutzer einen Beleg oeffnen will."""

        def __init__(self, path: Path) -> None:
            super().__init__()
            self.path = path

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._documents: list[dict[str, Any]] = []
        self._base_path: Path = Path(".")
        self._show_id: bool = False
        # Alle Belege sortiert, und die davon gerade sichtbaren - die Zeilenschluessel zeigen
        # in _visible, damit Enter den richtigen Beleg oeffnet
        self._visible: list[dict[str, Any]] = []
        self._part = self.PART_OPEN

    def compose(self) -> ComposeResult:
        yield Tabs(
            Tab(t("documents.part.open", count=0), id=self.PART_OPEN),
            Tab(t("documents.part.assigned", count=0), id=self.PART_ASSIGNED),
            id="docs-part",
        )
        yield NavigableDataTable(id="docs-data", cursor_type="row", zebra_stripes=True)

    def on_mount(self) -> None:
        """Spalten anlegen."""
        self._setup_columns()

    def _setup_columns(self) -> None:
        """Legt die Spalten an (optional mit ID-Spalte am Anfang)."""
        table = self.query_one("#docs-data", DataTable)
        if self._show_id:
            table.add_column(t("table.col.id"), key="id", width=5)
        table.add_columns(
            t("documents.column.type"),
            t("documents.column.date"),
            t("documents.column.time"),
            t("documents.column.context"),
            t("documents.column.note"),
            t("documents.column.file"),
        )

    def set_show_id(self, value: bool) -> None:
        """Schaltet die ID-Spalte ein/aus."""
        if self._show_id == value:
            return
        self._show_id = value
        try:
            table = self.query_one("#docs-data", DataTable)
        except Exception:
            return
        table.clear(columns=True)
        self._setup_columns()
        if self._documents:
            self.load_data(self._documents, self._base_path)

    def load_data(
        self,
        documents: list[dict[str, object]],
        base_path: Path,
    ) -> None:
        """Laedt die Dokumente in die Tabelle, sortiert nach Datum (aufsteigend)."""
        self._base_path = base_path

        # Nach Datum sortieren: Trip-Datum oder Blacklist-Datum, ISO-Form sortiert lexikographisch
        def sort_key(doc: dict[str, object]) -> str:
            trip_date = str(doc.get("trip_date") or "")
            bl_date = str(doc.get("bl_date") or "")
            if trip_date or bl_date:
                return trip_date or bl_date
            # Belege ohne Fahrt nach dem Tag aus dem Dateinamen einsortieren
            return document_store.inbox_info(str(doc.get("path", ""))).date

        self._documents = sorted(documents, key=sort_key)
        self._render_rows()

    @staticmethod
    def _is_assigned(doc: dict[str, Any]) -> bool:
        return bool(doc.get("trip_id") or doc.get("blacklist_id") or doc.get("vehicle"))

    def on_tabs_tab_activated(self, event: Tabs.TabActivated) -> None:
        """Umschalten zwischen offenen und zugeordneten Belegen."""
        if event.tabs.id != "docs-part":
            return
        # Nicht zur App durchreichen - die haelt TabActivated fuer einen Wechsel der Ansicht
        event.stop()
        part = event.tab.id or self.PART_OPEN
        if part != self._part:
            self._part = part
            self._render_rows()

    def _render_rows(self) -> None:
        """Fuellt die Tabelle mit dem gewaehlten Teil und zieht die Zaehler in den Reitern nach."""
        assigned = [d for d in self._documents if self._is_assigned(d)]
        open_docs = [d for d in self._documents if not self._is_assigned(d)]
        try:
            self.query_one(f"#{self.PART_OPEN}", Tab).label = t("documents.part.open", count=len(open_docs))
            self.query_one(f"#{self.PART_ASSIGNED}", Tab).label = t("documents.part.assigned", count=len(assigned))
        except Exception:
            pass
        self._visible = assigned if self._part == self.PART_ASSIGNED else open_docs

        table = self.query_one("#docs-data", DataTable)
        table.clear()

        for idx, doc in enumerate(self._visible):
            doc_id = str(doc.get("id", ""))
            path = str(doc.get("path", ""))
            filename = Path(path).name or path

            trip_id = doc.get("trip_id")
            bl_id = doc.get("blacklist_id")

            uhrzeit = ""
            bemerkung = ""

            typ_kind = ""  # "trip" | "bl" | "inbox"
            if trip_id:
                typ_kind = "trip"
                typ = t("documents.type.trip")
                trip_date = str(doc.get("trip_date", ""))
                purpose = str(doc.get("trip_purpose", ""))
                date_de = self._format_date(trip_date)
                bezug = purpose
                uhrzeit = str(doc.get("trip_time_from") or "")[:5]
                category = str(doc.get("trip_category") or "")
                fuel_liters = doc.get("trip_fuel_liters")
                if category in ("fuel", "fuel_private") and fuel_liters:
                    try:
                        bemerkung = f"{float(fuel_liters):.2f} L"
                    except (TypeError, ValueError):
                        bemerkung = ""
            elif bl_id:
                typ_kind = "bl"
                typ = t("documents.type.blacklist")
                bl_date = str(doc.get("bl_date", ""))
                reason = str(doc.get("bl_reason", ""))
                date_de = self._format_date(bl_date)
                bezug = reason
            elif doc.get("vehicle"):
                typ_kind = "vehicle"
                typ = t("documents.type.vehicle")
                info = document_store.inbox_info(path)
                date_de = self._format_date(info.date)
                uhrzeit = info.time
                bezug = info.label
            else:
                typ_kind = "inbox"
                typ = t("documents.type.inbox")
                info = document_store.inbox_info(path)
                date_de = self._format_date(info.date)
                uhrzeit = info.time
                bezug = info.label

            # Was auf dem Tankbeleg steht, geht vor dem, was an der Fahrt steht
            beleg_text = format_receipt(doc.get("fuel_liters"), doc.get("price_per_liter"), doc.get("amount"))
            if beleg_text:
                bemerkung = beleg_text

            cells: list[Text] = []
            if self._show_id:
                cells.append(Text(doc_id, style="dim"))
            type_style = {"trip": "green", "bl": "red", "inbox": "yellow", "vehicle": "cyan"}.get(typ_kind, "dim")
            cells.extend(
                [
                    Text(typ, style=type_style),
                    Text(date_de),
                    Text(uhrzeit, style="dim"),
                    Text(bezug),
                    Text(bemerkung, style="cyan" if bemerkung else "dim"),
                    Text(filename, style="dim"),
                ]
            )
            table.add_row(*cells, key=str(idx))

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        """Oeffnet den Beleg bei Enter/Doppelklick auf einer Zeile."""
        try:
            idx = int(str(event.row_key.value))
        except (ValueError, TypeError):
            return
        if idx < 0 or idx >= len(self._visible):
            return
        path = str(self._visible[idx].get("path", ""))
        if not path:
            return
        file_path = Path(path)
        if not file_path.is_absolute():
            file_path = self._base_path / file_path
        self.post_message(self.DocumentOpened(file_path))

    @staticmethod
    def _format_date(date_str: str) -> str:
        """Wandelt ISO-Datum in deutsches Format."""
        try:
            parts = date_str.split("-")
            if len(parts) == 3:
                return f"{parts[2]}.{parts[1]}.{parts[0]}"
        except (ValueError, IndexError):
            pass
        return date_str
