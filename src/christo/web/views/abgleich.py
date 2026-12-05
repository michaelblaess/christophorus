"""Der Abgleich: Tankzahlungen vom Bankkonto neben Tankfahrten und Tankbelegen.

Die Zahlungen kommen nur lesend aus der Datenbank von tr-monitor. Angelegt wird hier nichts
von selbst: Jede Aktion oeffnet den gewohnten Fahrtdialog, vorbelegt mit Tag, Tankstelle und
Kategorie. Kilometer, Liter und Reisezweck traegt der Benutzer ein - eine Zahlung belegt nur
Tag, Ort und Betrag.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any
from urllib.parse import urlencode

from fasthtml.common import Button, Details, Div, Span, Summary, Table, Tbody, Td, Th, Thead, Tr

from christo.services import tank_abgleich
from christo.services.formatting import de_to_iso, iso_to_de
from christo.web.context import Context, Monat
from christo.web.views import receipts

FT = Any

# Kennungen der Zahlungen, die der Benutzer als "kein Tanken" verworfen hat (JSON-Liste)
AUSGEBLENDET_SCHLUESSEL = "tankabgleich_ausgeblendet"


def ausgeblendet(ctx: Context) -> list[str]:
    """Die verworfenen Zahlungen. Ein kaputter Eintrag gilt als leer."""
    try:
        werte = json.loads(ctx.db().get_setting(AUSGEBLENDET_SCHLUESSEL, "[]") or "[]")
    except ValueError:
        return []
    return [str(w) for w in werte] if isinstance(werte, list) else []


def setze_ausgeblendet(ctx: Context, kennung: str, an: bool) -> None:
    """Verwirft eine Zahlung oder holt sie zurueck."""
    menge = set(ausgeblendet(ctx))
    if an:
        menge.add(kennung)
    else:
        menge.discard(kennung)
    ctx.db().set_setting(AUSGEBLENDET_SCHLUESSEL, json.dumps(sorted(menge)))


def _zeitraum(ctx: Context, jahr: int) -> tuple[date, date]:
    """Das Jahr, begrenzt auf den Leasingvertrag - Zahlungen davor und danach gehoeren zu
    einem anderen Auto."""
    von, bis = date(jahr, 1, 1), date(jahr, 12, 31)
    fahrzeug = ctx.vehicle
    # Die TUI speichert das Vertragsdatum deutsch ("22.12.2025"), die Weboberflaeche als ISO
    try:
        if fahrzeug.start_date:
            von = max(von, date.fromisoformat(de_to_iso(fahrzeug.start_date)))
        if fahrzeug.end_date:
            bis = min(bis, date.fromisoformat(de_to_iso(fahrzeug.end_date)))
    except ValueError:
        pass
    return von, bis


def zeilen(ctx: Context, jahr: int) -> list[tank_abgleich.Zeile]:
    """Der Abgleich fuer ein Jahr.

    Raises:
        tank_abgleich.TrDatenbankFehltError: Die tr-monitor-Datenbank fehlt.
    """
    von, bis = _zeitraum(ctx, jahr)
    if bis < von:
        return []
    db = ctx.db()
    # Gebucht wird bis zu vier Tage nach dem Tanken, die Zahlungen reichen deshalb ueber das
    # Ende des Zeitraums hinaus
    zahlungen = tank_abgleich.tankzahlungen(
        tank_abgleich.tr_pfad(), von, bis + timedelta(days=tank_abgleich.BUCHUNGSVERZUG_TAGE)
    )
    # Vorlauf: Fahrten und Belege der Tage vor dem Zeitraum nehmen am Zuordnen teil, damit eine
    # Anfang Januar gebuchte Zahlung ihre Dezember-Fahrt findet und nicht hier "ohne Fahrt"
    # steht. Diese Zeilen gehoeren zum Vorjahr und fallen unten wieder heraus.
    vorlauf = von - timedelta(days=tank_abgleich.BUCHUNGSVERZUG_TAGE)
    fahrten = [
        f
        for f in [*db.get_trips_for_year(jahr - 1), *db.get_trips_for_year(jahr)]
        if f.date and vorlauf.isoformat() <= f.date <= bis.isoformat()
    ]
    belege_je_fahrt: dict[int, int] = {}
    for beleg in db.get_all_documents():
        fahrt_id = beleg.get("trip_id")
        if fahrt_id is not None:
            belege_je_fahrt[int(fahrt_id)] = belege_je_fahrt.get(int(fahrt_id), 0) + 1
    eingang = []
    for beleg in db.get_unassigned_documents():
        hinweis = receipts.datumshinweis(beleg)
        if hinweis is None or receipts.ordner(beleg) not in ("tanken", ""):
            continue
        tag = date.fromisoformat(hinweis.date)
        if vorlauf <= tag <= bis + timedelta(days=tank_abgleich.BUCHUNGSVERZUG_TAGE):
            eingang.append((int(beleg["id"]), tag, receipts.dateiname(beleg)))
    ergebnis = tank_abgleich.abgleichen(zahlungen, fahrten, belege_je_fahrt, eingang, ausgeblendet(ctx))
    # Zahlungen nach dem Zeitraum gehoeren nur dazu, wenn sie eine Fahrt oder einen Beleg darin
    # gefunden haben - am letzten Vertragstag getankt heisst bis zu vier Tage danach gebucht
    belegtag = {beleg_id: tag for beleg_id, tag, _ in eingang}

    def im_zeitraum(z: tank_abgleich.Zeile) -> bool:
        # Massgeblich ist der Tag des Tankens: Fahrt, sonst Beleg, sonst der Buchungstag
        if z.fahrt is not None:
            tag = date.fromisoformat(z.fahrt.date)
        elif z.beleg_id is not None:
            tag = belegtag[z.beleg_id]
        else:
            tag = z.datum
        return von <= tag <= bis or (z.fahrt is None and z.beleg_id is None and von <= z.datum <= bis)

    return [z for z in ergebnis if im_zeitraum(z)]


def _neue_fahrt_url(ctx: Context, zeile: tank_abgleich.Zeile) -> str:
    assert zeile.zahlung is not None
    if zeile.beleg_id is not None:
        return f"/fahrten/neu?beleg={zeile.beleg_id}"
    parameter = {
        "datum": zeile.zahlung.gebucht.isoformat(),
        "kategorie": "fuel_private",
        "zweck": "Tanken",
    }
    station = tank_abgleich.tankstelle_zum_haendler(zeile.zahlung.haendler, ctx.db().get_addresses("gas_station"))
    if station is not None:
        adresse = str(station.get("address", "") or "")
        parameter["ziel"] = f"{station.get('name', '')}\n{adresse}".strip()
    return "/fahrten/neu?" + urlencode(parameter)


def _dialogknopf(text: str, url: str, primaer: bool = False) -> FT:
    return Button(
        text,
        type="button",
        hx_get=url,
        hx_target="#dialog",
        hx_swap="outerHTML",
        cls="btn btn-sm btn-primary" if primaer else "btn btn-sm",
    )


def _ausblendknopf(jahr: int, kennung: str, an: bool) -> FT:
    ziel = "ausblenden" if an else "einblenden"
    return Button(
        "Kein Tanken" if an else "Wieder einblenden",
        type="button",
        hx_post=f"/abgleich/{ziel}?{urlencode({'jahr': jahr, 'kennung': kennung})}",
        hx_target="#abgleich",
        hx_swap="outerHTML",
        title="Zahlung an einer Tankstelle, aber kein Tanken (Shop, Waschanlage)" if an else None,
        cls="btn btn-sm btn-leise",
    )


def _fahrt_text(fahrt: Any) -> FT:
    ziel = (fahrt.destination or "").split("\n")[0]
    liter = f"{fahrt.fuel_liters:.1f} l".replace(".", ",") if fahrt.fuel_liters else "ohne Liter"
    return Span(
        Span(f"{iso_to_de(fahrt.date)} {fahrt.time_from}".strip(), cls="ab-datum"),
        Span(ziel or "ohne Ziel", cls="ab-ziel"),
        Span(liter, cls="gedaempft"),
        cls="ab-fahrt",
    )


STATUS_TEXT = {
    "zugeordnet": ("passt", "gruen"),
    "ohne_fahrt": ("Fahrt fehlt", "ab-fehlt"),
    "ohne_zahlung": ("keine Kartenzahlung", "gedaempft"),
}


def _zeile(ctx: Context, jahr: int, zeile: tank_abgleich.Zeile) -> FT:
    zahlung = zeile.zahlung
    status, klasse = STATUS_TEXT[zeile.status]
    aktionen: list[FT] = []
    if zeile.fahrt is not None:
        aktionen.append(_dialogknopf("Fahrt öffnen", f"/fahrten/{zeile.fahrt.id}/bearbeiten"))
    elif zahlung is not None and not zeile.ausgeblendet:
        aktionen.append(
            _dialogknopf(
                "Fahrt aus Beleg anlegen" if zeile.beleg_id is not None else "Tankfahrt anlegen",
                _neue_fahrt_url(ctx, zeile),
                primaer=True,
            )
        )
    if zahlung is not None and zeile.fahrt is None:
        aktionen.append(_ausblendknopf(jahr, zahlung.kennung, not zeile.ausgeblendet))
    if zeile.fahrt is not None:
        beleg_text = (
            Span(f"{zeile.belege} Beleg" + ("" if zeile.belege == 1 else "e"), cls="gruen")
            if zeile.belege
            else Span("kein Beleg", cls="ab-fehlt")
        )
    elif zeile.beleg_id is not None:
        beleg_text = Span("im Eingang", cls="gruen")
    else:
        beleg_text = Span("-", cls="gedaempft")
    return Tr(
        Td(_fahrt_text(zeile.fahrt) if zeile.fahrt is not None else Span("-", cls="gedaempft")),
        Td(zahlung.gebucht.strftime("%d.%m.%Y") if zahlung else "-", cls="ab-mono"),
        Td(zahlung.haendler if zahlung else "", cls="ab-haendler"),
        Td(zahlung.betrag_text if zahlung else "", cls="ab-mono ab-rechts"),
        Td(beleg_text),
        Td(Span(status, cls=klasse)),
        Td(Div(*aktionen, cls="ab-aktionen")),
        cls=f"ab-{zeile.status}" + (" ab-aus" if zeile.ausgeblendet else ""),
    )


def _tabelle(ctx: Context, jahr: int, eintraege: list[tank_abgleich.Zeile]) -> FT:
    return Table(
        Thead(
            Tr(
                Th("Tankfahrt"),
                Th("Gebucht"),
                Th("Händler"),
                Th("Betrag", cls="ab-rechts"),
                Th("Belege"),
                Th("Stand"),
                Th(""),
            )
        ),
        Tbody(*[_zeile(ctx, jahr, z) for z in eintraege]),
        cls="ab-tabelle",
    )


def ansicht(ctx: Context, monat: Monat) -> FT:
    """Der Reiter Abgleich fuer das Jahr des Zeitraums."""
    jahr = monat.jahr
    try:
        alle = zeilen(ctx, jahr)
    except tank_abgleich.TrDatenbankFehltError as fehler:
        return Div(
            Div(
                Span("Abgleich", cls="legende"),
                Div(f"Die Datenbank von tr-monitor fehlt: {fehler}", cls="speicherfehler"),
                Div(
                    "Der Abgleich liest die Kartenzahlungen nur lesend aus tr-monitor. Ein anderer Ort "
                    f"lässt sich über die Umgebungsvariable {tank_abgleich.TR_DB_UMGEBUNG} einstellen.",
                    cls="gedaempft",
                ),
                cls="panel",
            ),
            id="abgleich",
        )
    sichtbar = [z for z in alle if not z.ausgeblendet]
    verworfen = [z for z in alle if z.ausgeblendet]
    zaehler = {s: sum(1 for z in sichtbar if z.status == s) for s in STATUS_TEXT}
    ohne_beleg = sum(1 for z in sichtbar if z.fahrt is not None and not z.belege)
    von, bis = _zeitraum(ctx, jahr)
    return Div(
        Div(
            Span(f"Tanken {jahr}: Konto, Fahrten, Belege", cls="legende"),
            Div(
                Span(f"{zaehler['zugeordnet']} passen", cls="gruen"),
                Span(
                    f"{zaehler['ohne_fahrt']} Zahlungen ohne Tankfahrt", cls="ab-fehlt" if zaehler["ohne_fahrt"] else ""
                ),
                Span(f"{zaehler['ohne_zahlung']} Tankfahrten ohne Kartenzahlung"),
                Span(f"{ohne_beleg} Tankfahrten ohne Beleg", cls="ab-fehlt" if ohne_beleg else ""),
                cls="ab-zahlen",
            ),
            Div(
                f"Kartenzahlungen an Tankstellen vom {von:%d.%m.%Y} bis {bis:%d.%m.%Y} (Leasingvertrag), "
                "nur lesend aus tr-monitor. Gebucht wird ein bis vier Tage nach dem Tanken. Eine Zahlung "
                "passt deshalb zur jüngsten offenen Tankfahrt aus den vier Tagen davor. Eine neue Tankfahrt steht "
                "zunächst auf dem Buchungstag - bitte Tag, Uhrzeit, km und Liter vom Beleg übernehmen.",
                cls="gedaempft ab-hinweis",
            ),
            _tabelle(ctx, jahr, sichtbar)
            if sichtbar
            else Div("Keine Tankzahlungen und keine Tankfahrten in diesem Jahr.", cls="gedaempft"),
            Details(
                Summary(f"Als kein Tanken verworfen ({len(verworfen)})"),
                _tabelle(ctx, jahr, verworfen),
                cls="ab-verworfen",
            )
            if verworfen
            else None,
            cls="panel",
        ),
        id="abgleich",
    )
