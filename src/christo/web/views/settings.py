"""Die Einstellungen als Dialog mit Reitern: Fahrzeug, Pruefung und Export, Kategorien.

Die TUI kann hier mehr - Adressbuecher, Tastaturbelegung, Journalmodus der Datenbank. Im
Web fehlen sie bewusst: Adressen gehoeren zum Erfassen in der TUI, die Tastaturbelegung hat
im Browser keine Entsprechung, und der Journalmodus einer Arbeitskopie ist bedeutungslos.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fasthtml.common import Button, Div, Form, Input, Label, Option, Select, Span

from christo.services.formatting import (
    FUEL_DECIMALS_SETTING,
    format_euro,
    format_fuel,
    format_km,
    fuel_decimals,
    iso_to_de,
)
from christo.services.plausibility import TANK_OVERFILL_SETTING, tank_overfill_percent
from christo.web.context import Context
from christo.web.views import addresses

FT = Any

BUNDESLAENDER = (
    ("BW", "Baden-Württemberg"),
    ("BY", "Bayern"),
    ("BE", "Berlin"),
    ("BB", "Brandenburg"),
    ("HB", "Bremen"),
    ("HH", "Hamburg"),
    ("HE", "Hessen"),
    ("MV", "Mecklenburg-Vorpommern"),
    ("NI", "Niedersachsen"),
    ("NW", "Nordrhein-Westfalen"),
    ("RP", "Rheinland-Pfalz"),
    ("SL", "Saarland"),
    ("SN", "Sachsen"),
    ("ST", "Sachsen-Anhalt"),
    ("SH", "Schleswig-Holstein"),
    ("TH", "Thüringen"),
)

# Name, Beschriftung, Erklaerung, Standard. Die Standardwerte muessen zu denen passen, mit
# denen die Pruefung selbst liest - sonst zeigt die Maske "aus", wo in Wahrheit "an" gilt.
SCHALTER = (
    ("check_ghost_trips", "Geisterfahrten prüfen", "Meldet Tage mit geschäftlichen Kilometern ohne Beleg.", "0"),
    (
        "fuel_winter_tolerance",
        "Winterverbrauch tolerieren",
        "Höherer Verbrauch zwischen November und März gilt als normal.",
        "1",
    ),
    (
        "export_include_prev_december",
        "Dezember des Vorjahrs mit exportieren",
        "Zeigt der Steuerberatung, woher der km-Stand am Jahresanfang kommt.",
        "0",
    ),
)


# Schluessel, Beschriftung. Die Reihenfolge ist die der Reiter im Dialog.
REITER = (
    ("fahrzeug", "Fahrzeug"),
    ("adressen", "Adressen"),
    ("pruefung", "Prüfung und Export"),
    ("kategorien", "Kategorien"),
)
STANDARDREITER = "fahrzeug"

# Welche Felder auf dem Reiter Fahrzeug stehen - ein Fehler markiert dann diesen Reiter.
FAHRZEUGFELDER = (
    "name",
    "start_date",
    "end_date",
    "lease_months",
    "lease_km_per_month",
    "start_km",
    "end_km",
    "tank_capacity_l",
    "consumption_l_100km",
    "consumption_trailer_l_100km",
    TANK_OVERFILL_SETTING,
    "list_price",
)


def _feld(name: str, beschriftung: str, wert: str, fehler: str = "", **kwargs: Any) -> FT:
    return Div(
        Label(beschriftung, fr=f"e-{name}", cls="form-label"),
        Input(
            id=f"e-{name}",
            name=name,
            value=wert,
            cls="form-control is-invalid" if fehler else "form-control",
            **kwargs,
        ),
        Div(fehler, cls="invalid-feedback") if fehler else None,
        cls="mb-2",
    )


def _schalter(name: str, beschriftung: str, erklaerung: str, an: bool) -> FT:
    return Div(
        Label(
            Input(type="checkbox", name=name, value="1", checked=an, cls="form-check-input"),
            Span(beschriftung, cls="form-check-label"),
            cls="form-check",
        ),
        Div(erklaerung, cls="gedaempft"),
        cls="mb-2",
    )


def _komma(wert: float) -> str:
    return f"{wert:.1f}".replace(".", ",") if wert else ""


def fahrzeugseite(ctx: Context, fehler: dict[str, str], werte: Mapping[str, str] | None) -> FT:
    """Die Stammdaten des Fahrzeugs. Nach einem Fehler stehen die eingegebenen Werte darin."""
    v = ctx.vehicle
    gespeichert = {
        "name": v.name,
        "plate": v.plate,
        "contract_number": v.contract_number,
        "start_date": iso_to_de(v.start_date),
        "end_date": iso_to_de(v.end_date),
        "lease_months": str(v.lease_months),
        "lease_km_per_month": format_km(v.lease_km_per_month),
        "start_km": format_km(v.start_km),
        "end_km": format_km(v.end_km),
        "tank_capacity_l": _komma(v.tank_capacity_l),
        "consumption_l_100km": _komma(v.consumption_l_100km),
        "consumption_trailer_l_100km": _komma(v.consumption_trailer_l_100km),
        TANK_OVERFILL_SETTING: f"{tank_overfill_percent(ctx.db()):g}".replace(".", ","),
        "list_price": format_euro(v.list_price) if v.list_price else "",
    }

    def feld(name: str, beschriftung: str, **kwargs: Any) -> FT:
        wert = werte.get(name, "") if werte is not None else gespeichert[name]
        return _feld(name, beschriftung, wert, fehler.get(name, ""), **kwargs)

    return (
        Div(
            feld("name", "Bezeichnung"),
            feld("plate", "Kennzeichen"),
            feld("contract_number", "Vertragsnummer"),
            cls="raster-drei",
        ),
        Div(
            feld("start_date", "Vertrag von", placeholder="01.01.2026", inputmode="numeric"),
            feld("end_date", "Vertrag bis", placeholder="31.12.2028", inputmode="numeric"),
            feld("lease_months", "Laufzeit (Monate)", inputmode="numeric"),
            cls="raster-drei",
        ),
        Div(
            feld("lease_km_per_month", "km je Monat", inputmode="numeric"),
            feld("start_km", "km bei Übernahme", inputmode="numeric"),
            feld("end_km", "km aktuell", inputmode="numeric"),
            cls="raster-drei",
        ),
        Div(
            feld("tank_capacity_l", "Tankinhalt (Liter)", inputmode="decimal"),
            feld("consumption_l_100km", "Verbrauch (l/100 km)", inputmode="decimal"),
            feld("consumption_trailer_l_100km", "Verbrauch mit Anhänger (l/100 km)", inputmode="decimal"),
            feld(TANK_OVERFILL_SETTING, "Spielraum über Tankinhalt (%)", inputmode="decimal"),
            cls="raster-drei",
        ),
        Div(
            "Ein Tank fasst mehr als sein Nenninhalt. Bis zu diesem Spielraum gilt eine Tankfüllung "
            "als in Ordnung, darüber gibt es eine Warnung, ab 20 % einen Fehler. Vorgabe 10.",
            cls="gedaempft mb-2",
        ),
        Div(
            feld("list_price", "Bruttolistenpreis (€)", inputmode="decimal", placeholder="48.122,50"),
            Div(),
            Div(),
            cls="raster-drei",
        ),
    )


def pruefseite(ctx: Context, werte: Mapping[str, str] | None) -> FT:
    """Bundesland, Heimatadresse, Prüfoptionen."""
    db = ctx.db()
    land = werte.get("federal_state", "BB") if werte is not None else db.get_setting("federal_state", "BB")
    adresse = werte.get("home_address", "") if werte is not None else db.get_setting("home_address", "")
    stellen = fuel_decimals(
        werte.get(FUEL_DECIMALS_SETTING, "") if werte is not None else db.get_setting(FUEL_DECIMALS_SETTING, "")
    )
    return (
        Div(
            Label("Bundesland (Feiertage)", fr="e-federal_state", cls="form-label"),
            Select(
                *[Option(name, value=code, selected=(code == land)) for code, name in BUNDESLAENDER],
                id="e-federal_state",
                name="federal_state",
                cls="form-select",
            ),
            cls="mb-2",
        ),
        _feld("home_address", "Heimatadresse", adresse),
        Div(
            Label("Nachkommastellen der Tankmenge", fr=f"e-{FUEL_DECIMALS_SETTING}", cls="form-label"),
            Select(
                *[Option(f"{n} ({format_fuel(44.7, n)})", value=str(n), selected=(n == stellen)) for n in range(4)],
                id=f"e-{FUEL_DECIMALS_SETTING}",
                name=FUEL_DECIMALS_SETTING,
                cls="form-select",
            ),
            Div("So viele Stellen wie auf der Tankquittung, meist zwei.", cls="gedaempft"),
            cls="mb-2",
        ),
        *[
            _schalter(
                name,
                titel,
                text,
                bool(werte.get(name)) if werte is not None else db.get_setting(name, standard) == "1",
            )
            for name, titel, text, standard in SCHALTER
        ],
    )


def kategorienliste(ctx: Context, werte: Mapping[str, str] | None = None, meldung: str = "") -> FT:
    """Beschriftung, Farbe und Einstufung der Kategorien.

    Der interne Name bleibt stehen, er steckt in jeder gespeicherten Fahrt. Löschen tauscht
    nur diese Liste aus, ungespeicherte Eingaben auf den anderen Reitern bleiben stehen.
    """
    db = ctx.db()
    fahrten_je_kategorie: dict[str, int] = {}
    for fahrt in db.get_all_trips_ordered():
        fahrten_je_kategorie[fahrt.category] = fahrten_je_kategorie.get(fahrt.category, 0) + 1
    zeilen = []
    for kategorie in db.get_categories():
        kid = int(str(kategorie.get("id", 0)) or 0)
        name = str(kategorie.get("name", ""))
        anzahl = fahrten_je_kategorie.get(name, 0)
        beschriftung = str(kategorie.get("display_name", "") or "")
        farbe = str(kategorie.get("color", "") or "#888888")
        geschaeftlich = bool(kategorie.get("counts_as_business"))
        if werte is not None:
            beschriftung = werte.get(f"beschriftung_{kid}", beschriftung)
            farbe = werte.get(f"farbe_{kid}", farbe)
            geschaeftlich = bool(werte.get(f"geschaeftlich_{kid}"))
        zeilen.append(
            Div(
                Span(name, cls="kat-name gedaempft"),
                Input(
                    name=f"beschriftung_{kid}",
                    value=beschriftung,
                    placeholder=name,
                    aria_label=f"Beschriftung für {name}",
                    cls="form-control form-control-sm",
                ),
                Input(
                    type="color",
                    name=f"farbe_{kid}",
                    value=farbe,
                    aria_label=f"Farbe für {name}",
                    cls="form-control form-control-color form-control-sm",
                ),
                Label(
                    Input(
                        type="checkbox",
                        name=f"geschaeftlich_{kid}",
                        value="1",
                        checked=geschaeftlich,
                        cls="form-check-input",
                    ),
                    Span("geschäftlich", cls="form-check-label"),
                    cls="form-check kat-schalter",
                ),
                Span("1 Fahrt" if anzahl == 1 else f"{anzahl} Fahrten", cls="gedaempft")
                if anzahl
                else Button(
                    "Löschen",
                    type="button",
                    hx_post=f"/einstellungen/kategorien/{kid}/loeschen",
                    hx_target="#kategorienliste",
                    hx_swap="outerHTML",
                    cls="btn btn-sm btn-loeschen",
                ),
                cls="kat-zeile",
            )
        )
    return Div(
        Div(
            "Der interne Name bleibt, wie er ist - er steht in jeder gespeicherten Fahrt. "
            "Löschen geht nur bei Kategorien, die keine Fahrt verwendet.",
            cls="gedaempft mb-2",
        ),
        *zeilen,
        Div(meldung, cls="gruen meldung") if meldung else None,
        id="kategorienliste",
    )


def _reiterknopf(schluessel: str, titel: str, aktiv: bool, fehlerhaft: bool) -> FT:
    klassen = ["dlg-reiter"]
    if aktiv:
        klassen.append("aktiv")
    if fehlerhaft:
        klassen.append("fehlerhaft")
    return Button(
        titel,
        type="button",
        role="tab",
        aria_selected="true" if aktiv else "false",
        data_reiter=schluessel,
        cls=" ".join(klassen),
    )


def dialog(
    ctx: Context,
    reiter: str = STANDARDREITER,
    fehler: dict[str, str] | None = None,
    werte: Mapping[str, str] | None = None,
) -> FT:
    """Die Einstellungen als Dialog mit Reitern, wie in der TUI.

    Args:
        ctx: Der Kontext des Fahrtenbuchs.
        reiter: Der Reiter, der offen steht.
        fehler: Feldfehler aus dem letzten Speichern, Feldname auf Meldung.
        werte: Die zuletzt abgeschickten Werte. Ohne sie zeigt der Dialog den gespeicherten Stand.
    """
    fehler = fehler or {}
    if reiter not in {schluessel for schluessel, _ in REITER}:
        reiter = STANDARDREITER
    fehlerhaft = {"fahrzeug"} if any(name in fehler for name in FAHRZEUGFELDER) else set()
    seiten = {
        "fahrzeug": fahrzeugseite(ctx, fehler, werte),
        "adressen": addresses.seite(ctx),
        "pruefung": pruefseite(ctx, werte),
        "kategorien": kategorienliste(ctx, werte),
    }
    hinweis = (
        f"Arbeitskopie von {ctx.workspace.source}. Änderungen wirken nur in der Kopie."
        if ctx.workspace.is_copy
        else f"Fahrtenbuch {ctx.workspace.source}. Änderungen gelten sofort, auch für eine gleichzeitig geöffnete TUI."
    )
    return Div(
        Div(
            Form(
                Div(
                    Div("Einstellungen", cls="dialog-titel"),
                    Div(
                        *[
                            _reiterknopf(schluessel, titel, schluessel == reiter, schluessel in fehlerhaft)
                            for schluessel, titel in REITER
                        ],
                        cls="dlg-reiterzeile",
                        role="tablist",
                    ),
                    *[
                        Div(
                            seiten[schluessel],
                            cls="dlg-seite",
                            role="tabpanel",
                            data_seite=schluessel,
                            hidden=schluessel != reiter,
                        )
                        for schluessel, _ in REITER
                    ],
                    Input(type="hidden", name="reiter", value=reiter),
                    Div(hinweis, cls="gedaempft dlg-hinweis"),
                    Div(
                        Span(cls="fuellung"),
                        Button("Speichern (Strg+S)", type="submit", cls="btn btn-primary"),
                        Button("Abbrechen (Esc)", type="button", cls="btn", onclick="schliesseDialog()"),
                        cls="dialog-fuss",
                    ),
                    cls="panel dialog-inhalt",
                ),
                hx_post="/einstellungen",
                hx_target="#dialog",
                hx_swap="outerHTML",
            ),
            cls="dialog-rahmen dialog-einstellungen",
        ),
        id="dialog",
        cls="dialog-hintergrund",
    )
