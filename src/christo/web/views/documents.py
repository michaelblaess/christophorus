"""Die Belege: Tankquittungen, Werkstattrechnungen, Nachweise zu Sperrtagen.

Die Dateien selbst liegen beim Original-Fahrtenbuch unter `belege/`, auch wenn die Web-Version
auf einer Arbeitskopie arbeitet. Der Browser bekommt sie ueber `/belege/<id>/datei`, und nur die
Pfade, die in der Datenbank stehen.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fasthtml.common import A, Div, Span

from christo.services import document_store
from christo.services.formatting import format_receipt, iso_to_de
from christo.web.context import Context

FT = Any


TEILE = ("offen", "zugeordnet")


def unterreiterleiste(ctx: Context, teil: str) -> FT:
    """Die zwei Unterreiter der Belege: offene (noch ohne Fahrt) und zugeordnete."""
    db = ctx.db()
    offen = len(db.get_unassigned_documents())
    zugeordnet = len(db.get_all_documents()) - offen
    beschriftung = {"offen": f"Offen ({offen})", "zugeordnet": f"Zugeordnet ({zugeordnet})"}
    titel = {
        "offen": "Belege, die noch keiner Fahrt und keinem Sperrtag gehören",
        "zugeordnet": "Belege, die an einer Fahrt oder einem Sperrtag hängen",
    }
    return Div(
        *[
            A(
                beschriftung[name],
                href=f"/belege?teil={name}",
                cls="unterreiter aktiv" if name == teil else "unterreiter",
                data_teil=name,
                title=titel[name],
            )
            for name in TEILE
        ],
        cls="unterreiterleiste",
        id="unterreiter",
        hx_get="/belege/unterreiter",
        hx_trigger="belegeGeaendert from:body",
        hx_vals='js:{teil: document.querySelector(".unterreiter.aktiv")?.dataset.teil || "offen"}',
        hx_swap="outerHTML",
    )


def unterreiter(ctx: Context, eingang: FT, teil: str) -> tuple[FT, ...]:
    """Leiste plus beide Teile. Der nicht gewaehlte Teil ist nur versteckt, das Umschalten
    braucht deshalb keinen Server."""
    teil = teil if teil in TEILE else "offen"
    return (
        unterreiterleiste(ctx, teil),
        Div(eingang, id="teil-offen", hidden=teil != "offen", cls="belegteil"),
        Div(tabellenpanel(), uebersicht(ctx), id="teil-zugeordnet", hidden=teil != "zugeordnet", cls="belegteil"),
    )


def tabellenpanel() -> FT:
    """Der Platz fuer die Belegtabelle."""
    return Div(Div(id="tabelle"), cls="panel tabellenpanel")


def datei_pfad(ctx: Context, doc_id: int) -> Path | None:
    """Die Datei zu einem Beleg, oder None wenn es sie nicht (mehr) gibt.

    Relative Pfade zaehlen ab dem Original-Fahrtenbuch.
    """
    beleg = ctx.db().get_document(doc_id)
    if beleg is None:
        return None
    roh = str(beleg.get("path", ""))
    if not roh:
        return None
    pfad = document_store.resolve(ctx.workspace.source, roh)
    return pfad if pfad.is_file() else None


def zeilen(ctx: Context) -> list[dict[str, object]]:
    """Die Belege als Tabellenzeilen, aeltester zuerst."""
    ergebnis: list[dict[str, object]] = []
    for beleg in ctx.db().get_all_documents():
        fahrt_datum = str(beleg.get("trip_date") or "")
        sperr_datum = str(beleg.get("bl_date") or "")
        if beleg.get("trip_id"):
            art, bezug = "Fahrt", str(beleg.get("trip_purpose") or "")
            bemerkung = ""
            liter = beleg.get("trip_fuel_liters")
            if str(beleg.get("trip_category") or "") in ("fuel", "fuel_private") and liter:
                bemerkung = f"{float(str(liter)):.2f} L".replace(".", ",")
        elif beleg.get("blacklist_id"):
            art, bezug, bemerkung = "Sperrtag", str(beleg.get("bl_reason") or ""), ""
        roh = str(beleg.get("path", ""))
        zeit = str(beleg.get("trip_time_from") or "")[:5]
        if beleg.get("vehicle") and not beleg.get("trip_id") and not beleg.get("blacklist_id"):
            # Vertrag, Monatsrechnung: gehoert zum Fahrzeug, nicht zu einer Fahrt
            info = document_store.inbox_info(roh)
            art, bezug, bemerkung = "Fahrzeug", info.label or "Fahrzeugbeleg", ""
            fahrt_datum, zeit = info.date, info.time
        elif not beleg.get("trip_id") and not beleg.get("blacklist_id"):
            # Ohne Fahrt sagt der Dateiname, worum es geht
            info = document_store.inbox_info(roh)
            art, bezug, bemerkung = "offen", info.label or "noch keiner Fahrt zugeordnet", ""
            fahrt_datum, zeit = info.date, info.time
        beleg_text = format_receipt(beleg.get("fuel_liters"), beleg.get("price_per_liter"), beleg.get("amount"))
        if beleg_text:
            bemerkung = beleg_text.replace(" EUR", " €")
        doc_id = int(str(beleg.get("id", 0)) or 0)
        ergebnis.append(
            {
                "id": doc_id,
                "sortierung": fahrt_datum or sperr_datum,
                "art": art,
                "datum": iso_to_de(fahrt_datum or sperr_datum),
                "zeit": zeit,
                "bezug": bezug,
                "bemerkung": bemerkung,
                "datei": Path(roh.replace("\\", "/")).name or roh,
                "fahrt": beleg.get("trip_id") or 0,
                "vorhanden": datei_pfad(ctx, doc_id) is not None,
            }
        )
    return sorted(ergebnis, key=lambda z: str(z["sortierung"]))


def _fehlmeldung(anzahl: int) -> str:
    if not anzahl:
        return "alle Dateien vorhanden"
    return "1 Datei fehlt" if anzahl == 1 else f"{anzahl} Dateien fehlen"


def uebersicht(ctx: Context) -> FT:
    """Zusammenfassung: wie viele Belege, wie viele Dateien fehlen."""
    alle = zeilen(ctx)
    fehlend = [z for z in alle if not z["vorhanden"]]
    return Div(
        Div(
            Span(f"{len(alle)} Belege"),
            Span("|", cls="trenner"),
            Span(f"zu Fahrten: {sum(1 for z in alle if z['art'] == 'Fahrt')}"),
            Span("|", cls="trenner"),
            Span(f"zu Sperrtagen: {sum(1 for z in alle if z['art'] == 'Sperrtag')}"),
            Span("|", cls="trenner"),
            Span(
                f"offen: {sum(1 for z in alle if z['art'] == 'offen')}",
                cls="schwere-warning" if any(z["art"] == "offen" for z in alle) else "",
            ),
            Span("|", cls="trenner"),
            Span(
                _fehlmeldung(len(fehlend)),
                cls="schwere-warning" if fehlend else "gruen",
            ),
            cls="panel summe",
        ),
        Div(
            Span("Hinweis", cls="legende"),
            Div(
                f"Die Dateien liegen unter {ctx.workspace.source / 'belege'}.",
                cls="gedaempft",
            ),
            cls="panel protokoll",
        ),
        id="uebersicht",
    )
