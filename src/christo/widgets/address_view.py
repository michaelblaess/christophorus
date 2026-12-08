"""Adressbuch als eigener Reiter: alle Adressen in einer Tabelle, mit Suche und Kategoriefilter."""

from __future__ import annotations

from typing import Any

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widgets import DataTable, Input, Select

from christo.i18n import t
from christo.services.adressbuch import KATEGORIE_WOHNUNG, KATEGORIEN, Adresse, adressliste, passt
from christo.services.database import Database
from christo.widgets.navigable_data_table import NavigableDataTable

ALLE = "__alle__"


def kategorie_text(kategorie: str) -> str:
    """Beschriftung einer Adresskategorie fuer die Oberflaeche."""
    schluessel = {
        "customer": "trip.cat_addr.customer",
        "gas_station": "trip.cat_addr.gas_station",
        "shopping": "trip.cat_addr.shopping",
        "steuerberaterin": "trip.cat_addr.tax_advisor",
        "restaurant": "trip.cat_addr.restaurant",
        "other": "trip.cat_addr.other",
        KATEGORIE_WOHNUNG: "addresses.home",
    }.get(kategorie)
    return t(schluessel) if schluessel else kategorie


class AddressView(Vertical):
    """Tabelle aller Adressen. Dialoge oeffnet die App, das Widget meldet nur den Wunsch."""

    class EditRequested(Message):
        """Adresse bearbeiten, ohne Adresse eine neue anlegen."""

        def __init__(self, adresse: Adresse | None) -> None:
            super().__init__()
            self.adresse = adresse

    class DeleteRequested(Message):
        """Adresse nach Rueckfrage loeschen."""

        def __init__(self, adresse: Adresse) -> None:
            super().__init__()
            self.adresse = adresse

    DEFAULT_CSS = """
    AddressView {
        height: 1fr;
        min-height: 10;
        border: solid $accent;
    }
    AddressView #adr-werkzeuge {
        height: 3;
    }
    AddressView #adr-suche {
        width: 1fr;
    }
    AddressView #adr-filter {
        width: 30;
    }
    AddressView DataTable {
        height: 1fr;
    }
    """

    BINDINGS = [
        Binding("slash", "focus_search", "Suche", key_display="/", show=False),
    ]

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._database: Database | None = None
        self._alle: list[Adresse] = []
        self._zeilen: dict[str, Adresse] = {}

    def compose(self) -> ComposeResult:
        with Horizontal(id="adr-werkzeuge"):
            yield Input(placeholder=t("addresses.search_placeholder"), id="adr-suche")
            yield Select(
                [(t("addresses.filter_all"), ALLE)]
                + [(kategorie_text(k), k) for k in (KATEGORIE_WOHNUNG, *KATEGORIEN)],
                value=ALLE,
                allow_blank=False,
                id="adr-filter",
            )
        yield NavigableDataTable(id="adr-tabelle", cursor_type="row", zebra_stripes=True)

    def on_mount(self) -> None:
        table = self.query_one("#adr-tabelle", DataTable)
        table.add_column(t("addresses.col.category"), width=16)
        table.add_column(t("addresses.col.name"), width=32)
        table.add_column(t("addresses.col.address"), width=50)
        table.add_column(t("addresses.col.km"), width=6)
        table.add_column(t("addresses.col.trips"), width=8)

    def load_data(self, database: Database) -> None:
        """Liest das Adressbuch neu und wendet Suche und Filter an."""
        self._database = database
        self._alle = adressliste(database, t("addresses.home"))
        self._zeige()

    def _zeige(self) -> None:
        table = self.query_one("#adr-tabelle", DataTable)
        suche = self.query_one("#adr-suche", Input).value
        filter_wert = str(self.query_one("#adr-filter", Select).value)
        table.clear()
        self._zeilen.clear()
        for adresse in self._alle:
            if filter_wert != ALLE and adresse.kategorie != filter_wert:
                continue
            kat = kategorie_text(adresse.kategorie)
            if not passt(adresse, suche, kat):
                continue
            key = str(adresse.id) if not adresse.ist_wohnung else KATEGORIE_WOHNUNG
            self._zeilen[key] = adresse
            km = "" if adresse.ist_wohnung or adresse.km <= 0 else f"{adresse.km:g}".replace(".", ",")
            table.add_row(
                Text(kat, style="dim"),
                Text(adresse.name, style="bold"),
                Text(adresse.anschrift or "-", style="" if adresse.anschrift else "dim"),
                Text(km, justify="right"),
                Text(str(adresse.fahrten) if adresse.fahrten else "", justify="right", style="dim"),
                key=key,
            )

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "adr-suche":
            self._zeige()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "adr-suche":
            self.query_one("#adr-tabelle", DataTable).focus()

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "adr-filter":
            self._zeige()

    def action_focus_search(self) -> None:
        self.query_one("#adr-suche", Input).focus()

    def on_key(self, event: Any) -> None:
        # Esc im Suchfeld gibt den Fokus an die Tabelle zurueck
        if event.key == "escape" and self.query_one("#adr-suche", Input).has_focus:
            self.query_one("#adr-tabelle", DataTable).focus()
            event.stop()

    def ausgewaehlt(self) -> Adresse | None:
        """Die Adresse unter dem Cursor."""
        table = self.query_one("#adr-tabelle", DataTable)
        if table.row_count == 0:
            return None
        try:
            key = table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value
        except Exception:
            return None
        return self._zeilen.get(str(key))

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        adresse = self._zeilen.get(str(event.row_key.value) if event.row_key else "")
        if adresse is not None:
            self.bearbeiten(adresse)

    def bearbeiten(self, adresse: Adresse | None) -> None:
        """Meldet den Wunsch, eine Adresse zu bearbeiten oder neu anzulegen."""
        self.post_message(self.EditRequested(adresse))

    def loeschen(self) -> None:
        """Meldet die markierte Adresse zum Loeschen. Die Wohnung laesst sich nicht loeschen."""
        adresse = self.ausgewaehlt()
        if adresse is None or adresse.ist_wohnung:
            self.notify(t("addresses.nothing_to_delete"), severity="warning")
            return
        self.post_message(self.DeleteRequested(adresse))

    def neu_laden(self) -> None:
        """Liest das Adressbuch nach einer Aenderung neu."""
        if self._database is not None:
            self.load_data(self._database)
