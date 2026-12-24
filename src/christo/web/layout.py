"""Das Seitengeruest: Kopf, Fahrzeugpanel, Reiter, Werkzeugleiste.

Jeder Reiter ist eine eigene Adresse, damit ein Link teilbar bleibt und der Zurueck-Knopf
des Browsers funktioniert. Die Reiterzeile weiss, welche Werkzeuge zu welcher Ansicht
gehoeren - die Ansichten selbst kuemmern sich nur um ihren Inhalt.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fasthtml.common import H1, A, Button, Div, Form, Input, Link, Nav, Option, Script, Select, Span, Title
from fasthtml.svg import Circle, Svg
from fasthtml.svg import Path as SvgPath

from christo.services.formatting import format_km, iso_to_de
from christo.services.period import current_month
from christo.web.context import Context, Monat
from christo.web.views.addresses import KATEGORIEN as ADRESSKATEGORIEN
from christo.web.views.info import GITHUB_URL as INFO_GITHUB
from christo.web.views.info import IMPRESSUM_URL as INFO_IMPRESSUM

FT = Any
STANDARD_THEME = "christophorus"

_STATIC = Path(__file__).parent / "static"


def _mit_version(name: str) -> str:
    """Adresse einer eigenen statischen Datei mit ihrem Aenderungsstempel.

    Ohne den Stempel liefert der Browser nach einer Aenderung weiter die alte Fassung aus dem
    Cache, die Seite zeigt dann neues HTML mit altem Skript.
    """
    try:
        stempel = int((_STATIC / name).stat().st_mtime)
    except OSError:
        return f"/static/{name}"
    return f"/static/{name}?v={stempel}"


HEADERS = (
    Link(rel="icon", href="/static/christophorus.png"),
    Link(rel="stylesheet", href="/static/vendor/tabler/tabler.min.css"),
    Link(rel="stylesheet", href="/static/vendor/tabulator/tabulator_bootstrap5.min.css"),
    Link(rel="stylesheet", href="/static/vendor/web-themes/web-themes.css"),
    Link(rel="stylesheet", href="/static/vendor/web-themes/web-themes-tabulator.css"),
    Link(rel="stylesheet", href=_mit_version("christo-web.css")),
    Script(src="/static/vendor/web-themes/web-themes.js"),
    Script(
        "(function(){var n='';try{n=localStorage.getItem('christo-theme')||''}catch(e){}"
        f"try{{WebThemes.apply(n||'{STANDARD_THEME}')}}catch(e){{WebThemes.apply('{STANDARD_THEME}')}}}})();"
    ),
    Script(src="/static/vendor/htmx/htmx.min.js"),
)


@dataclass(frozen=True)
class Ansicht:
    """Ein Reiter der Oberflaeche.

    Attributes:
        schluessel: Kurzname, steht als `data-ansicht` in der Seite und steuert das Skript.
        titel: Beschriftung im Reiter.
        basis: Adresse ohne Abfrageteil.
        zeitraum: "monat", "jahr" oder "" - bestimmt die Pfeilnavigation und die Adresse.
    """

    schluessel: str
    titel: str
    basis: str
    zeitraum: str

    def pfad(self, monat: Monat) -> str:
        # Jede Ansicht traegt Jahr UND Monat weiter, auch die Jahres- und die zeitlosen
        # Ansichten. Sonst faellt der naechste Reiter auf den Standardmonat zurueck: aus
        # Januar 2026 wurde ueber "Jahr" ein Dezember 2026, ueber "Adressen" ein Dezember 2025.
        return f"{self.basis}?jahr={monat.jahr}&monat={monat.monat}"


ANSICHTEN = (
    Ansicht("liste", "Liste (Monat)", "/fahrten", "monat"),
    Ansicht("jahresliste", "Liste (Jahr)", "/fahrten/jahr", "jahr"),
    Ansicht("kalender", "Kalender", "/kalender", "monat"),
    Ansicht("jahr", "Jahr", "/jahr", "jahr"),
    Ansicht("tagebuch", "Tagebuch", "/tagebuch", ""),
    Ansicht("blacklist", "Blacklist", "/blacklist", ""),
    Ansicht("belege", "Belege", "/belege", ""),
    Ansicht("adressen", "Adressen", "/adressen", ""),
    Ansicht("arbeitszeit", "Arbeitszeit", "/arbeitszeit", "jahr"),
    Ansicht("abgleich", "Abgleich", "/abgleich", "jahr"),
    Ansicht("auswertungen", "Auswertungen", "/auswertungen", "jahr"),
)
ANSICHT_NACH_SCHLUESSEL = {a.schluessel: a for a in ANSICHTEN}


def pfad(schluessel: str, monat: Monat) -> str:
    """Die Adresse einer Ansicht fuer den gegebenen Zeitraum."""
    return ANSICHT_NACH_SCHLUESSEL[schluessel].pfad(monat)


def _lupe() -> FT:
    return Svg(
        Circle(cx="11", cy="11", r="7"),
        SvgPath(d="m20 20-3.5-3.5"),
        viewBox="0 0 24 24",
        fill="none",
        stroke_width="2.2",
        stroke_linecap="round",
        aria_hidden="true",
    )


def _zahnrad() -> FT:
    return Svg(
        Circle(cx="12", cy="12", r="3"),
        SvgPath(
            d="M12 2.5l1.6 2.6 3-.6.4 3 2.7 1.4-1.7 2.5 1.7 2.5-2.7 1.4-.4 3-3-.6L12 21.5"
            "l-1.6-2.6-3 .6-.4-3-2.7-1.4L6 12.5 4.3 10 7 8.6l.4-3 3 .6z"
        ),
        viewBox="0 0 24 24",
        fill="none",
        stroke_width="1.8",
        stroke_linecap="round",
        stroke_linejoin="round",
        aria_hidden="true",
    )


def _strichicon(*teile: FT) -> FT:
    return Svg(
        *teile,
        viewBox="0 0 24 24",
        fill="none",
        stroke_width="1.8",
        stroke_linecap="round",
        stroke_linejoin="round",
        aria_hidden="true",
    )


def _icon_info() -> FT:
    return _strichicon(Circle(cx="12", cy="12", r="9"), SvgPath(d="M12 11v6"), SvgPath(d="M12 7.5h.01"))


def _icon_impressum() -> FT:
    # Paragraphenzeichen als Text in Icongroesse - das versteht jeder als "Rechtliches"
    return Span("§", cls="icon-zeichen", aria_hidden="true")


def _icon_github() -> FT:
    # Das GitHub-Zeichen ist eine Flaeche, kein Strich - deshalb fill statt stroke
    return Svg(
        SvgPath(
            d="M12 2C6.48 2 2 6.58 2 12.25c0 4.53 2.87 8.37 6.84 9.73.5.1.68-.22.68-.49 0-.24-.01-.88-.01-1.73"
            "-2.78.62-3.37-1.37-3.37-1.37-.45-1.18-1.11-1.49-1.11-1.49-.91-.64.07-.62.07-.62 1 .07 1.53 1.06 1.53 1.06"
            ".9 1.57 2.35 1.12 2.92.85.09-.66.35-1.12.64-1.37-2.22-.26-4.56-1.14-4.56-5.07 0-1.12.39-2.03 1.03-2.75"
            "-.1-.26-.45-1.3.1-2.71 0 0 .84-.28 2.75 1.05A9.36 9.36 0 0 1 12 6.84c.85 0 1.71.12 2.51.34 1.91-1.33"
            " 2.75-1.05 2.75-1.05.55 1.41.2 2.45.1 2.71.64.72 1.03 1.63 1.03 2.75 0 3.94-2.34 4.81-4.57 5.06.36.32"
            ".68.94.68 1.9 0 1.37-.01 2.47-.01 2.81 0 .27.18.6.69.49A10.1 10.1 0 0 0 22 12.25C22 6.58 17.52 2 12 2z"
        ),
        viewBox="0 0 24 24",
        cls="voll",
        aria_hidden="true",
    )


def kopf(ctx: Context) -> FT:
    """Logo, Name des Fahrtenbuchs, Theme-Auswahl und Einstellungen."""
    return Div(
        Div(
            Div(
                Div(
                    H1("Christophorus"),
                    Span(
                        ctx.workspace.label,
                        Span("Arbeitskopie", cls="modus modus-kopie")
                        if ctx.workspace.is_copy
                        else Span("live", cls="modus", title="Gleiche Datenbank wie die TUI"),
                    ),
                    cls="titel",
                ),
                cls="marke",
            ),
            Div(
                Span("Theme", cls="gedaempft"),
                Select(id="theme", cls="form-select form-select-sm", aria_label="Theme wählen"),
                Div(
                    A(
                        _icon_info(),
                        href="/info",
                        hx_get="/info",
                        hx_target="#dialog",
                        hx_swap="outerHTML",
                        cls="werkzeug",
                        title="Info: Version, Lizenz und Haftungshinweis",
                        aria_label="Info",
                    ),
                    A(
                        _icon_github(),
                        href=INFO_GITHUB,
                        target="_blank",
                        rel="noopener",
                        cls="werkzeug",
                        title="Quelltext auf GitHub",
                        aria_label="GitHub",
                    ),
                    A(
                        _icon_impressum(),
                        href=INFO_IMPRESSUM,
                        target="_blank",
                        rel="noopener",
                        cls="werkzeug",
                        title="Impressum",
                        aria_label="Impressum",
                    ),
                    cls="kopflinks",
                ),
                A(
                    _zahnrad(),
                    href="/einstellungen",
                    hx_get="/einstellungen",
                    hx_target="#dialog",
                    hx_swap="outerHTML",
                    cls="werkzeug",
                    title="Einstellungen",
                    aria_label="Einstellungen",
                ),
                cls="themenwahl",
            ),
            cls="kopfzeile",
        ),
        cls="kopf",
    )


def fahrzeugpanel(ctx: Context, ansicht: Ansicht, monat: Monat) -> FT:
    """Die Fahrzeugdaten und die Navigation durch den Zeitraum."""
    vehicle = ctx.vehicle
    leasing = ""
    if vehicle.start_date and vehicle.end_date:
        leasing = f"{iso_to_de(vehicle.start_date)} - {iso_to_de(vehicle.end_date)}"
    felder = [
        ("Fahrzeug", f"{vehicle.name} ({vehicle.plate})" if vehicle.plate else vehicle.name),
        ("Vertrag", vehicle.contract_number),
        ("Leasing", leasing),
        ("km-Stand", f"{format_km(vehicle.start_km)} - {format_km(vehicle.end_km)} km"),
    ]
    inhalt = [
        Div(Span(f"{bezeichnung} ", cls="gedaempft"), wert or "-")
        for bezeichnung, wert in felder
        if wert or bezeichnung == "Fahrzeug"
    ]
    if ansicht.zeitraum:
        schritt = 1 if ansicht.zeitraum == "monat" else 12
        beschriftung = monat.titel if ansicht.zeitraum == "monat" else str(monat.jahr)
        inhalt.append(
            Div(
                A("‹", href=ansicht.pfad(monat.verschoben(-schritt)), aria_label="Zurück"),
                Span(beschriftung),
                A("›", href=ansicht.pfad(monat.verschoben(schritt)), aria_label="Weiter"),
                cls="zeitraum" + (" jahr" if ansicht.zeitraum == "jahr" else ""),
            )
        )
        jahr, monat_nr = current_month(vehicle.start_date, vehicle.end_date)
        heute = Monat(jahr=jahr, monat=monat_nr)
        inhalt.append(
            A(
                "Aktueller Monat" if ansicht.zeitraum == "monat" else "Aktuelles Jahr",
                href=ansicht.pfad(heute),
                cls="heute",
                title="Springt auf heute, außerhalb des Leasingvertrags auf dessen ersten oder letzten Monat",
            )
        )
    else:
        # Unsichtbarer Platzhalter: das Panel bricht auf jedem Reiter gleich um und huepft
        # beim Wechsel nicht
        inhalt.append(Div(Span("‹"), Span("-"), Span("›"), cls="zeitraum unsichtbar", aria_hidden="true"))
        inhalt.append(Span("Aktueller Monat", cls="heute unsichtbar", aria_hidden="true"))
    return Div(Span("Fahrzeug", cls="legende"), Div(*inhalt, cls="fahrzeug"), cls="panel")


def _suchfeld(platzhalter: str) -> FT:
    return Div(
        _lupe(),
        Input(
            type="search",
            id="suche",
            placeholder=platzhalter,
            aria_label=platzhalter,
            autocomplete="off",
        ),
        cls="suche",
    )


def _exportknopf(ansicht: Ansicht, monat: Monat) -> FT:
    """Formularknopf statt Link: der Browser laedt die Datei herunter, die Seite bleibt."""
    ziel = f"/export?jahr={monat.jahr}" + ("" if ansicht.zeitraum == "jahr" else f"&monat={monat.monat}")
    return Form(
        Select(
            Option("Excel", value="xlsx"),
            Option("PDF", value="pdf"),
            Option("JSON", value="json"),
            Option("Markdown", value="md"),
            name="format",
            cls="form-select form-select-sm",
            aria_label="Exportformat",
        ),
        Button("Export", type="submit", cls="btn"),
        action=ziel,
        method="get",
        cls="exportgruppe",
    )


def werkzeuge(ansicht: Ansicht, monat: Monat) -> FT:
    """Die Werkzeuge rechts neben den Reitern, passend zur Ansicht."""
    inhalt: list[FT] = []
    if ansicht.schluessel in ("liste", "jahresliste"):
        inhalt.append(_suchfeld("Fahrten durchsuchen"))
        inhalt.append(
            Button(
                "Neue Fahrt",
                cls="btn",
                hx_get=f"/fahrten/neu?jahr={monat.jahr}&monat={monat.monat}",
                hx_target="#dialog",
                hx_swap="outerHTML",
            )
        )
        inhalt.append(_exportknopf(ansicht, monat))
        inhalt.append(
            Button(
                "Prüfen",
                cls="btn btn-primary",
                hx_get=f"/uebersicht?jahr={monat.jahr}&monat={monat.monat}"
                + ("&art=jahr" if ansicht.zeitraum == "jahr" else ""),
                hx_target="#uebersicht",
                hx_swap="outerHTML",
            )
        )
    elif ansicht.schluessel == "kalender":
        inhalt.append(
            Button(
                "Neue Fahrt",
                cls="btn btn-primary",
                hx_get=f"/fahrten/neu?jahr={monat.jahr}&monat={monat.monat}",
                hx_target="#dialog",
                hx_swap="outerHTML",
            )
        )
    elif ansicht.schluessel == "tagebuch":
        inhalt.append(_suchfeld("Notizen durchsuchen"))
        inhalt.append(
            Button(
                "Neue Notiz",
                cls="btn btn-primary",
                hx_get="/tagebuch/neu",
                hx_target="#dialog",
                hx_swap="outerHTML",
            )
        )
    elif ansicht.schluessel == "blacklist":
        inhalt.append(_suchfeld("Einträge durchsuchen"))
        inhalt.append(
            Button(
                "Neuer Eintrag",
                cls="btn btn-primary",
                hx_get=f"/blacklist/neu?jahr={monat.jahr}&monat={monat.monat}",
                hx_target="#dialog",
                hx_swap="outerHTML",
            )
        )
    elif ansicht.schluessel == "belege":
        inhalt.append(_suchfeld("Belege durchsuchen"))
    elif ansicht.schluessel == "adressen":
        inhalt.append(_suchfeld("Adressen durchsuchen"))
        inhalt.append(
            Select(
                Option("Alle Kategorien", value=""),
                Option("Wohnung", value="Wohnung"),
                *[Option(titel, value=titel) for _, titel in ADRESSKATEGORIEN],
                id="kategoriefilter",
                aria_label="Nach Kategorie filtern",
                cls="form-select kategoriefilter",
            )
        )
        inhalt.append(
            Button(
                "Neue Adresse",
                cls="btn btn-primary",
                hx_get="/adressen/neu",
                hx_target="#dialog",
                hx_swap="outerHTML",
            )
        )
    return Div(*inhalt, cls="aktionen")


def reiterzeile(ansicht: Ansicht, monat: Monat, offene_belege: int = 0, offene_notizen: int = 0) -> FT:
    """Die Reiter und die Werkzeuge der aktiven Ansicht.

    Args:
        ansicht: Die aktive Ansicht.
        monat: Der angezeigte Zeitraum.
        offene_belege: Belege im Eingang, stehen als Zahl am Reiter "Belege".
        offene_notizen: Noch nicht erledigte Notizen, stehen als Zahl am Reiter "Tagebuch".
    """

    def beschriftung(a: Ansicht) -> FT:
        if a.schluessel == "belege" and offene_belege:
            return (a.titel, Span(str(offene_belege), cls="reiter-zahl", title="Belege im Eingang"))
        if a.schluessel == "tagebuch" and offene_notizen:
            return (a.titel, Span(str(offene_notizen), cls="reiter-zahl", title="Offene Notizen"))
        return a.titel

    reiter = [
        A(
            beschriftung(a),
            href=a.pfad(monat),
            cls="reiter aktiv" if a.schluessel == ansicht.schluessel else "reiter",
            aria_current="page" if a.schluessel == ansicht.schluessel else None,
        )
        for a in ANSICHTEN
    ]
    return Div(Nav(*reiter, cls="reiter-liste"), werkzeuge(ansicht, monat), cls="reiterzeile")


def seite(ctx: Context, schluessel: str, monat: Monat, *inhalt: FT, dialog: FT | None = None) -> tuple[FT, ...]:
    """Baut die vollstaendige Seite einer Ansicht.

    Args:
        ctx: Der Kontext der Arbeitskopie.
        schluessel: Kurzname der Ansicht, siehe `ANSICHTEN`.
        monat: Der angezeigte Zeitraum.
        inhalt: Die Bausteine der Ansicht, zwischen Reiterzeile und Dialog.
        dialog: Ein Dialog, der beim Laden schon offen steht. Ohne ihn ein leerer Platzhalter.
    """
    ansicht = ANSICHT_NACH_SCHLUESSEL[schluessel]
    zeitraum = monat.titel if ansicht.zeitraum == "monat" else str(monat.jahr)
    name = f"{ansicht.titel} {zeitraum}" if ansicht.zeitraum else ansicht.titel
    return (
        Title(f"{name} - Christophorus"),
        Div(
            kopf(ctx),
            fahrzeugpanel(ctx, ansicht, monat),
            reiterzeile(
                ansicht,
                monat,
                len(ctx.db().get_unassigned_documents()),
                ctx.db().count_open_diary_entries(),
            ),
            *inhalt,
            dialog if dialog is not None else Div(id="dialog"),
            cls="app",
            data_ansicht=ansicht.schluessel,
            data_jahr=str(monat.jahr),
            data_monat=str(monat.monat),
        ),
        Script(src="/static/vendor/tabulator/tabulator.min.js"),
        Script(src=_mit_version("christo-web.js")),
    )
