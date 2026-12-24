"""Das Tagebuch: kurze Notizen je Tag als Gedaechtnisstuetze fuer spaetere Fahrten.

Eine Notiz aendert nichts am Fahrtenbuch - weder km-Kette noch Pruefung noch Export. Erst die
daraus angelegte Fahrt zaehlt, die Notiz bleibt mit ihr verknuepft und gilt dann als erledigt.
"""

from __future__ import annotations

from typing import Any

from fasthtml.common import Button, Div, Form, Input, Label, Span, Textarea

from christo.services.formatting import format_km, iso_to_de
from christo.web.context import Context
from christo.web.forms import DiaryForm
from christo.web.views.dialogkopf import titelzeile
from christo.web.views.trips import wochentag

FT = Any


def tabellenpanel() -> FT:
    """Der Platz fuer die Tabelle der Notizen."""
    return Div(Div(id="tabelle"), cls="panel tabellenpanel")


def zeilen(ctx: Context) -> list[dict[str, object]]:
    """Die Notizen als Tabellenzeilen, die neuesten Tage zuerst."""
    return [
        {
            "id": int(notiz["id"]),
            "datum": iso_to_de(str(notiz["date"])),
            "tag": wochentag(str(notiz["date"])),
            "text": str(notiz["text"]),
            "km": format_km(int(notiz["odometer"])) if notiz["odometer"] is not None else "",
            "fahrten": int(notiz["trip_count"]) or "",
            "status": "erledigt" if notiz["done"] else "offen",
        }
        for notiz in ctx.db().get_diary_entries()
    ]


def uebersicht(ctx: Context) -> FT:
    """Die Zusammenfassung unter der Tabelle."""
    notizen = ctx.db().get_diary_entries()
    offen = sum(1 for n in notizen if not n["done"])
    return Div(
        Div(
            Span(f"{len(notizen)} {'Notiz' if len(notizen) == 1 else 'Notizen'}"),
            Span("|", cls="trenner"),
            Span(f"{offen} offen", cls="schwere-warning" if offen else "gedaempft"),
            Span("|", cls="trenner"),
            Span("Notizen zählen nicht als Fahrt und stehen nicht im Export.", cls="gedaempft"),
            cls="panel summe",
        ),
        id="uebersicht",
    )


def hinweis(notiz: dict[str, Any]) -> FT:
    """Die Notiz als Merkzettel ueber dem Formular einer neuen Fahrt."""
    km = notiz["odometer"]
    return Div(
        Span(f"Notiz vom {iso_to_de(str(notiz['date']))}", cls="gedaempft"),
        Div(str(notiz["text"]), cls="notiz-text"),
        Div(f"Tacho: {format_km(int(km))} km", cls="gedaempft") if km is not None else None,
        cls="notiz-zettel",
    )


def _verknuepfte_fahrten(ctx: Context, notiz: dict[str, Any]) -> FT | None:
    fahrten = ctx.db().get_diary_trips(int(notiz["id"]))
    if not fahrten:
        return None
    return Div(
        Div("Fahrten zu dieser Notiz", cls="form-label"),
        *[
            Button(
                f"{iso_to_de(t.date)} {t.time_from} {t.purpose.strip() or ctx.kategoriename(t.category)}",
                type="button",
                cls="btn notiz-fahrt",
                hx_get=f"/fahrten/{t.id}/bearbeiten",
                hx_target="#dialog",
                hx_swap="outerHTML",
            )
            for t in fahrten
        ],
        cls="mb-2",
    )


def dialog(ctx: Context, form: DiaryForm, notiz: dict[str, Any] | None = None) -> FT:
    """Der Dialog zum Anlegen oder Bearbeiten einer Notiz.

    Args:
        ctx: Der Kontext.
        form: Der Formularzustand, samt Fehlern.
        notiz: Die gespeicherte Notiz, oder None fuer eine neue.
    """
    fehler = form.errors

    def meldung(name: str) -> FT | None:
        return Div(fehler[name], cls="invalid-feedback") if fehler.get(name) else None

    def klasse(name: str) -> str:
        return "form-control is-invalid" if fehler.get(name) else "form-control"

    return Div(
        Div(
            Form(
                Div(
                    titelzeile("Neue Notiz" if notiz is None else "Notiz bearbeiten"),
                    Div(
                        Div(
                            Label("Datum", fr="f-datum", cls="form-label"),
                            Input(
                                id="f-datum",
                                name="datum",
                                value=form.datum,
                                inputmode="numeric",
                                placeholder="16.05.2026",
                                cls=klasse("datum"),
                            ),
                            meldung("datum"),
                            cls="mb-2",
                        ),
                        Div(
                            Label("Tacho (km)", fr="f-km_stand", cls="form-label"),
                            Input(
                                id="f-km_stand",
                                name="km_stand",
                                value=form.km_stand,
                                inputmode="numeric",
                                placeholder="freiwillig",
                                cls=klasse("km_stand"),
                            ),
                            meldung("km_stand"),
                            cls="mb-2",
                        ),
                        cls="raster-zwei",
                    ),
                    Div(
                        Label("Was war an dem Tag?", fr="f-text", cls="form-label"),
                        Textarea(
                            form.text,
                            id="f-text",
                            name="text",
                            rows="6",
                            cls=klasse("text"),
                            placeholder="Vormittags beim Kunden, danach getankt",
                        ),
                        meldung("text"),
                        cls="mb-2",
                    ),
                    Label(
                        Input(
                            type="checkbox", name="erledigt", value="1", checked=form.erledigt, cls="form-check-input"
                        ),
                        Span("Erledigt", cls="form-check-label"),
                        cls="form-check",
                        title="Wird gesetzt, sobald aus der Notiz eine Fahrt entsteht.",
                    ),
                    _verknuepfte_fahrten(ctx, notiz) if notiz is not None else None,
                    Div(_erfasst(notiz), cls="gedaempft") if notiz is not None else None,
                    Div(
                        None
                        if notiz is None
                        else Button(
                            "Löschen",
                            type="button",
                            cls="btn btn-loeschen",
                            hx_post=f"/tagebuch/{notiz['id']}/loeschen",
                            hx_target="#dialog",
                            hx_swap="outerHTML",
                            hx_confirm="Diese Notiz endgültig löschen? Angelegte Fahrten bleiben erhalten.",
                        ),
                        Span(cls="fuellung"),
                        # Speichern zuerst: die Eingabetaste nimmt den ersten Absendeknopf
                        Button("Speichern (Strg+S)", type="submit", cls="btn btn-primary"),
                        Button("Fahrt anlegen", type="submit", name="weiter", value="fahrt", cls="btn"),
                        Button("Abbrechen (Esc)", type="button", cls="btn", onclick="schliesseDialog()"),
                        cls="dialog-fuss",
                    ),
                    cls="panel dialog-inhalt",
                ),
                hx_post="/tagebuch/neu" if notiz is None else f"/tagebuch/{notiz['id']}",
                hx_target="#dialog",
                hx_swap="outerHTML",
            ),
            cls="dialog-rahmen dialog-notiz",
        ),
        id="dialog",
        cls="dialog-hintergrund",
    )


def _erfasst(notiz: dict[str, Any]) -> str:
    """Wann die Notiz entstand und zuletzt geaendert wurde."""

    def zeitpunkt(roh: object) -> str:
        text = str(roh or "")
        return f"{iso_to_de(text[:10])} {text[11:16]}" if len(text) >= 16 else ""

    erfasst, geaendert = zeitpunkt(notiz["created_at"]), zeitpunkt(notiz["changed_at"])
    return f"Erfasst am {erfasst}" + (f", geändert am {geaendert}" if geaendert else "")
