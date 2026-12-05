"""Die Adressbuecher im Web: Pflege in den Einstellungen und Auswahl im Fahrtdialog.

Dieselben Adressen wie in der TUI (Tabelle addresses), dieselben Kategorien. Eine Adresse
traegt die einfache Entfernung ab der Wohnung, der Fahrtdialog verdoppelt sie bei Hin- und
Rueckfahrt - wie die TUI.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fasthtml.common import Div, Input, Label, Option, Select, Span

from christo.services.database import Database
from christo.web.context import Context

FT = Any

# Schluessel in der Datenbank, Ueberschrift. Reihenfolge wie die Reiter der TUI.
KATEGORIEN = (
    ("customer", "Kunden"),
    ("gas_station", "Tankstellen"),
    ("shopping", "Einkaufen"),
    ("steuerberaterin", "Steuerberater"),
    ("restaurant", "Restaurants"),
    ("other", "Sonstige"),
)

# Welche Fahrtkategorie eine Adresse vorschlaegt, und welcher Reisezweck, wenn noch keiner steht.
# Tankstellen setzen nichts: ob privat oder geschaeftlich getankt wird, weiss nur der Anwender.
VORSCHLAG = {
    "customer": ("business", "Abstimmung Projekt"),
    "steuerberaterin": ("business", "Steuerberaterin"),
    "restaurant": ("business", "Geschäftsessen"),
    "shopping": ("private", "Einkaufen"),
}

# Markiert, dass das Formular die Adressen mitgeschickt hat - ohne sie bleibt der Bestand
# unangetastet.
MARKER = "adressen_im_formular"


def _km_text(km: float) -> str:
    return f"{km:g}".replace(".", ",") if km else ""


def _zahl(text: str) -> float:
    try:
        return max(0.0, float(text.strip().replace(".", "").replace(",", "."))) if text.strip() else 0.0
    except ValueError:
        return 0.0


def _zeile(prefix: str, name: str, adresse: str, km: str, loeschbar: bool) -> FT:
    return Div(
        Input(name=f"{prefix}_name", value=name, placeholder="Name", cls="form-control", aria_label="Name"),
        Input(name=f"{prefix}_adresse", value=adresse, placeholder="Adresse", cls="form-control", aria_label="Adresse"),
        Input(
            name=f"{prefix}_km",
            value=km,
            placeholder="km",
            inputmode="decimal",
            cls="form-control",
            aria_label="Entfernung in km (einfach)",
            title="Entfernung ab der Wohnung, eine Richtung",
        ),
        Label(
            Input(type="checkbox", name=f"{prefix}_loeschen", value="1", cls="form-check-input"),
            Span("löschen", cls="form-check-label"),
            cls="form-check",
        )
        if loeschbar
        else Span(),
        cls="adresszeile",
    )


def seite(ctx: Context) -> FT:
    """Der Reiter "Adressen" in den Einstellungen: je Kategorie die Eintraege und eine leere Zeile."""
    alle = ctx.db().get_addresses()
    abschnitte = []
    for kategorie, titel in KATEGORIEN:
        eintraege = [a for a in alle if a.get("category") == kategorie]
        abschnitte.append(
            Div(
                Div(f"{titel} ({len(eintraege)})", cls="adress-titel"),
                *[
                    _zeile(
                        f"adr_{a['id']}",
                        str(a.get("name") or ""),
                        str(a.get("address") or ""),
                        _km_text(float(a.get("km") or 0)),
                        loeschbar=True,
                    )
                    for a in eintraege
                ],
                _zeile(f"neu_{kategorie}", "", "", "", loeschbar=False),
                cls="adressabschnitt",
            )
        )
    return Div(
        Input(type="hidden", name=MARKER, value="1"),
        Div(
            "Entfernung in km ab der Wohnung, eine Richtung. Die leere Zeile legt einen neuen Eintrag an.",
            cls="gedaempft mb-2",
        ),
        *abschnitte,
    )


def speichern(db: Database, rohdaten: Mapping[str, str]) -> None:
    """Uebernimmt Aenderungen, Loeschungen und neue Eintraege. Unveraenderte bleiben unberuehrt."""
    if MARKER not in rohdaten:
        return
    for adresse in db.get_addresses():
        aid = int(adresse["id"])
        prefix = f"adr_{aid}"
        if f"{prefix}_name" not in rohdaten:
            continue
        if rohdaten.get(f"{prefix}_loeschen"):
            db.delete_address(aid)
            continue
        name = rohdaten.get(f"{prefix}_name", "").strip()
        text = rohdaten.get(f"{prefix}_adresse", "").strip()
        km = _zahl(rohdaten.get(f"{prefix}_km", ""))
        if (name, text, km) != (
            str(adresse.get("name") or ""),
            str(adresse.get("address") or ""),
            float(adresse.get("km") or 0),
        ):
            db.update_address(aid, name, text, km)
    for kategorie, _ in KATEGORIEN:
        prefix = f"neu_{kategorie}"
        name = rohdaten.get(f"{prefix}_name", "").strip()
        text = rohdaten.get(f"{prefix}_adresse", "").strip()
        if name or text:
            db.add_address(kategorie, name, text, _zahl(rohdaten.get(f"{prefix}_km", "")))


def auswahl(ctx: Context) -> FT:
    """Auswahl im Fahrtdialog. Das Skript fuellt daraus Ziel, Kategorie, Zweck und km."""
    titel = dict(KATEGORIEN)
    optionen = [Option("Aus dem Adressbuch wählen", value="")]
    heim = ctx.db().get_setting("home_address", "").strip()
    if heim:
        optionen.append(Option(f"Zuhause - {heim}", value="heim", data_ziel=f"Zuhause\n{heim}", data_km="0"))
    eintraege = sorted(
        ctx.db().get_addresses(),
        key=lambda a: (titel.get(str(a.get("category")), "~"), str(a.get("name") or "").casefold()),
    )
    for a in eintraege:
        kategorie = str(a.get("category") or "")
        fahrt_kategorie, zweck = VORSCHLAG.get(kategorie, ("", ""))
        km = float(a.get("km") or 0)
        optionen.append(
            Option(
                f"{titel.get(kategorie, kategorie)}: {a.get('name') or ''} ({_km_text(km) or '?'} km)",
                value=str(a["id"]),
                data_ziel=f"{a.get('name') or ''}\n{a.get('address') or ''}".strip(),
                data_km=f"{km:g}",
                data_kategorie=fahrt_kategorie,
                data_zweck=zweck,
            )
        )
    return Div(
        Select(*optionen, id="f-adressbuch", cls="form-select", aria_label="Ziel aus dem Adressbuch"),
        cls="mb-2",
    )
