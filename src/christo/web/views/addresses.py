"""Das Adressbuch im Web: eigener Reiter mit Tabelle und Dialog, dazu die Auswahl im Fahrtdialog.

Dieselben Adressen wie in der TUI (Tabelle addresses), dieselben Kategorien. Eine Adresse
traegt die einfache Entfernung ab der Wohnung, der Fahrtdialog verdoppelt sie bei Hin- und
Rueckfahrt - wie die TUI.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fasthtml.common import Button, Div, Form, Input, Label, Option, Select, Span

from christo.services.adressbuch import KATEGORIE_WOHNUNG, Adresse, adressliste
from christo.web.context import Context
from christo.web.views.dialogkopf import titelzeile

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

WOHNUNG = "wohnung"


def _km_text(km: float) -> str:
    return f"{km:g}".replace(".", ",") if km else ""


def zahl(text: str) -> float | None:
    """Liest eine Entfernung mit deutschem Komma. Leer ist 0, Unlesbares oder Negatives None."""
    roh = text.strip().replace(".", "").replace(",", ".")
    if not roh:
        return 0.0
    try:
        wert = float(roh)
    except ValueError:
        return None
    return wert if wert >= 0 else None


def tabellenpanel() -> FT:
    """Der Platz fuer die Tabelle des Adressbuchs."""
    return Div(Div(id="tabelle"), cls="panel tabellenpanel")


def _kategorie_titel(kategorie: str) -> str:
    return "Wohnung" if kategorie == KATEGORIE_WOHNUNG else dict(KATEGORIEN).get(kategorie, kategorie)


def zeilen(ctx: Context) -> list[dict[str, object]]:
    """Alle Adressen als Tabellenzeilen, die Wohnung zuerst."""
    adressen = adressliste(ctx.db())
    meiste = max((a.fahrten for a in adressen), default=0)
    return [
        {
            "id": WOHNUNG if a.ist_wohnung else a.id,
            # Der Schluessel waehlt die Farbe des Etiketts, der Titel steht drauf
            "art": a.kategorie,
            "meiste": meiste,
            "kategorie": _kategorie_titel(a.kategorie),
            "name": a.name,
            "adresse": a.anschrift,
            "km": "" if a.ist_wohnung else _km_text(a.km),
            "fahrten": a.fahrten or "",
        }
        for a in adressen
    ]


def uebersicht(ctx: Context) -> FT:
    """Die Zusammenfassung unter der Tabelle."""
    alle = [a for a in adressliste(ctx.db()) if not a.ist_wohnung]
    genutzt = sum(1 for a in alle if a.fahrten)
    return Div(
        Div(
            Span(f"{len(alle)} Adressen"),
            Span("|", cls="trenner"),
            Span(f"{genutzt} davon als Ziel in Fahrten", cls="gedaempft"),
            cls="panel summe",
        ),
        id="uebersicht",
    )


def finde(ctx: Context, adresse_id: int) -> Adresse | None:
    """Die Adresse mit dieser Kennung, 0 ist die Wohnung."""
    return next(
        (a for a in adressliste(ctx.db()) if (a.ist_wohnung if adresse_id == 0 else a.id == adresse_id)),
        None,
    )


def _eingabe(name: str, titel: str, wert: str, fehler: dict[str, str], **extra: Any) -> FT:
    return Div(
        Label(titel, fr=f"f-{name}", cls="form-label"),
        Input(
            id=f"f-{name}",
            name=name,
            value=wert,
            cls="form-control is-invalid" if fehler.get(name) else "form-control",
            **extra,
        ),
        Div(fehler[name], cls="invalid-feedback") if fehler.get(name) else None,
        cls="mb-2",
    )


def dialog(adresse: Adresse | None, werte: Mapping[str, str] | None = None, fehler: dict[str, str] | None = None) -> FT:
    """Der Dialog zum Anlegen oder Bearbeiten einer Adresse, bei der Wohnung nur die Anschrift."""
    fehler = fehler or {}
    neu = adresse is None
    wohnung = adresse is not None and adresse.ist_wohnung
    if werte is None:
        werte = {
            "kategorie": adresse.kategorie if adresse else "other",
            "name": adresse.name if adresse else "",
            "adresse": adresse.anschrift if adresse else "",
            "km": _km_text(adresse.km) if adresse else "",
        }
    if wohnung:
        ziel, titel = f"/adressen/{WOHNUNG}", "Wohnung bearbeiten"
    elif adresse is None:
        ziel, titel = "/adressen/neu", "Neue Adresse"
    else:
        ziel, titel = f"/adressen/{adresse.id}", "Adresse bearbeiten"
    felder: list[FT] = []
    if not wohnung:
        felder.append(
            Div(
                Label("Kategorie", fr="f-kategorie", cls="form-label"),
                Select(
                    *[Option(t, value=k, selected=(k == werte.get("kategorie"))) for k, t in KATEGORIEN],
                    id="f-kategorie",
                    name="kategorie",
                    cls="form-select",
                ),
                cls="mb-2",
            )
        )
        felder.append(_eingabe("name", "Name", werte.get("name", ""), fehler))
    felder.append(_eingabe("adresse", "Adresse", werte.get("adresse", ""), fehler))
    if not wohnung:
        felder.append(
            _eingabe(
                "km",
                "Entfernung in km (ab der Wohnung, eine Richtung)",
                werte.get("km", ""),
                fehler,
                inputmode="decimal",
            )
        )
        if adresse is not None and adresse.fahrten:
            felder.append(
                Div(
                    f"Als Ziel in {adresse.fahrten} Fahrten. Ein neuer Name zählt diese Fahrten nicht mehr mit.",
                    cls="gedaempft mb-2",
                )
            )
    return Div(
        Div(
            Form(
                Div(
                    titelzeile(titel),
                    *felder,
                    Div(
                        None
                        if neu or wohnung or adresse is None
                        else Button(
                            "Löschen",
                            type="button",
                            cls="btn btn-loeschen",
                            hx_post=f"/adressen/{adresse.id}/loeschen",
                            hx_confirm=f"{adresse.name} wirklich löschen? Die Fahrten bleiben unverändert.",
                            hx_target="#dialog",
                            hx_swap="outerHTML",
                        ),
                        Span(cls="fuellung"),
                        Button("Speichern (Strg+S)", type="submit", cls="btn btn-primary"),
                        Button("Abbrechen (Esc)", type="button", cls="btn", onclick="schliesseDialog()"),
                        cls="dialog-fuss",
                    ),
                    cls="panel dialog-inhalt",
                ),
                hx_post=ziel,
                hx_target="#dialog",
                hx_swap="outerHTML",
            ),
            cls="dialog-rahmen dialog-schmal",
        ),
        id="dialog",
        cls="dialog-hintergrund",
    )


def pruefe(werte: Mapping[str, str], wohnung: bool) -> dict[str, str]:
    """Feldfehler im Dialog, leer heisst speicherbar."""
    if wohnung:
        return {}
    fehler: dict[str, str] = {}
    if not werte.get("name", "").strip():
        fehler["name"] = "Bitte einen Namen eintragen."
    if zahl(werte.get("km", "")) is None:
        fehler["km"] = "Die Entfernung ist keine gültige Zahl."
    if werte.get("kategorie") not in dict(KATEGORIEN):
        fehler["kategorie"] = "Unbekannte Kategorie."
    return fehler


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
