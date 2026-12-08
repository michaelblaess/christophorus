"""Adressbuch: Liste mit Wohnung, Nutzung je Adresse, Speichern und der eigene Reiter in der TUI."""

from __future__ import annotations

import asyncio
from dataclasses import replace

from textual.app import App, ComposeResult
from textual.widgets import DataTable, Input, Select

from christo.i18n import load_locale
from christo.services.adressbuch import (
    HOME_SETTING,
    KATEGORIE_WOHNUNG,
    adressliste,
    passt,
    speichere,
)
from christo.services.database import Database
from christo.widgets.address_view import AddressView
from tests.conftest import make_trip


def _fuellen(database: Database) -> None:
    database.set_setting(HOME_SETTING, "Musterweg 1, Beispielort")
    database.add_address("shopping", "Markt Musterstadt", "Hauptstr. 2", 2.0)
    database.add_address("customer", "Kunde Beispiel", "Am Hafen 5", 36.0)
    database.add_trip(replace(make_trip("2025-03-03", 72), destination="Markt Musterstadt\nHauptstr. 2"))
    database.add_trip(replace(make_trip("2025-03-04", 72), destination="markt musterstadt"))
    database.add_trip(replace(make_trip("2025-03-05", 72), destination="Woanders"))


def test_wohnung_steht_vorn_und_die_nutzung_wird_gezaehlt(database: Database) -> None:
    _fuellen(database)
    zeilen = adressliste(database)
    assert zeilen[0].kategorie == KATEGORIE_WOHNUNG
    assert zeilen[0].anschrift == "Musterweg 1, Beispielort"
    nach_name = {z.name: z for z in zeilen}
    assert nach_name["Markt Musterstadt"].fahrten == 2
    assert nach_name["Kunde Beispiel"].fahrten == 0
    # Kunden stehen vor Einkaufen, wie in der Auswahl
    assert [z.kategorie for z in zeilen[1:]] == ["customer", "shopping"]


def test_suche_verlangt_jedes_wort(database: Database) -> None:
    _fuellen(database)
    markt = next(z for z in adressliste(database) if z.name == "Markt Musterstadt")
    assert passt(markt, "markt haupt")
    assert passt(markt, "einkauf", "Einkaufen")
    assert not passt(markt, "markt hafen")


def test_speichern_aendert_auch_die_kategorie(database: Database) -> None:
    _fuellen(database)
    markt = next(z for z in adressliste(database) if z.name == "Markt Musterstadt")
    speichere(database, markt.id, "other", "Markt Musterstadt", "Hauptstr. 4", 2.5)
    neu = next(z for z in adressliste(database) if z.id == markt.id)
    assert (neu.kategorie, neu.anschrift, neu.km) == ("other", "Hauptstr. 4", 2.5)


def test_wohnung_landet_in_der_einstellung(database: Database) -> None:
    speichere(database, 0, KATEGORIE_WOHNUNG, "", " Neuer Weg 3 ", 0.0)
    assert database.get_setting(HOME_SETTING, "") == "Neuer Weg 3"
    assert database.get_addresses() == []


class _NurAdressen(App[None]):
    def compose(self) -> ComposeResult:
        yield AddressView(id="adr")


def test_reiter_filtert_nach_suche_und_kategorie(database: Database) -> None:
    _fuellen(database)
    load_locale("de")

    async def lauf() -> tuple[int, int, int]:
        app = _NurAdressen()
        async with app.run_test(size=(140, 30)) as pilot:
            view = app.query_one(AddressView)
            view.load_data(database)
            await pilot.pause()
            tabelle = view.query_one(DataTable)
            alle = tabelle.row_count
            view.query_one("#adr-suche", Input).value = "markt"
            await pilot.pause()
            gesucht = tabelle.row_count
            view.query_one("#adr-suche", Input).value = ""
            view.query_one("#adr-filter", Select).value = "customer"
            await pilot.pause()
            return alle, gesucht, tabelle.row_count

    assert asyncio.run(lauf()) == (3, 1, 1)
