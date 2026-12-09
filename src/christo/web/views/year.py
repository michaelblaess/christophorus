"""Die Jahresuebersicht: zwoelf Monatskacheln mit Leasing-Fortschritt.

Gleiche Aussage wie die Kacheln der TUI - wie voll ist der Monat gegenueber den
Inklusivkilometern, wie hoch ist der geschaeftliche Anteil, gibt es Befunde.
"""

from __future__ import annotations

import calendar
from datetime import date
from typing import Any

from fasthtml.common import A, Div, Span

from christo.i18n import month_name
from christo.models.trip import MonthData, Trip
from christo.services.formatting import format_fuel, format_km
from christo.web.context import Context, Monat
from christo.web.views.trips import WOCHENTAGE

FT = Any


def _stufe(prozent: float) -> str:
    """Die Farbrolle des Balkens: gruen im Rahmen, warnend knapp darueber, rot deutlich."""
    if prozent <= 100:
        return "gut"
    return "warnung" if prozent <= 110 else "schlecht"


def _tageskm(daten: MonthData | None) -> dict[int, int]:
    """km je Tag des Monats."""
    km: dict[int, int] = {}
    for trip in daten.trips if daten else []:
        try:
            tag = date.fromisoformat(trip.date).day
        except ValueError:
            continue
        km[tag] = km.get(tag, 0) + trip.km_total
    return km


def _tooltip(tag: date, fahrten: list[Trip]) -> str:
    """Tooltip einer Saeule: Datum mit Summe, darunter jede Fahrt mit Zeit, Ziel, Zweck und km."""
    kopf = f"{WOCHENTAGE[tag.weekday()]} {tag:%d.%m.%Y}"
    if not fahrten:
        return f"{kopf}: keine Fahrt"
    summe = sum(f.km_total for f in fahrten)
    zeilen = [f"{kopf}: {format_km(summe)} km, {len(fahrten)} {'Fahrt' if len(fahrten) == 1 else 'Fahrten'}"]
    for f in sorted(fahrten, key=lambda f: f.time_from):
        ziel = f.destination.split("\n")[0].strip()
        zweck = f.purpose.strip()
        art = "geschäftlich" if f.is_business_km else "privat"
        teile = [
            f"{f.time_from}-{f.time_to}",
            ziel,
            zweck if zweck and zweck != ziel else "",
            f"{format_km(f.km_total)} km {art}",
        ]
        if f.fuel_liters > 0:
            teile.append(f"{format_fuel(f.fuel_liters, 2)} getankt")
        zeilen.append("· " + " · ".join(t for t in teile if t))
    return "\n".join(zeilen)


def _tagesleiste(jahr: int, monat: int, daten: MonthData | None, hoechster: int) -> FT:
    """Ein Saeulchen je Tag: Hoehe = km des Tages, gemessen am staerksten Tag des Jahres.

    Ein gemeinsamer Massstab, sonst sieht ein Tankstopp mit 2 km in einem ruhigen Monat aus
    wie ein voller Fahrtag.
    """
    tage = calendar.monthrange(jahr, monat)[1]
    fahrten_je_tag: dict[int, list[Trip]] = {}
    for trip in daten.trips if daten else []:
        try:
            fahrten_je_tag.setdefault(date.fromisoformat(trip.date).day, []).append(trip)
        except ValueError:
            continue
    privat = [0] * (tage + 1)
    geschaeftlich = [0] * (tage + 1)
    for trip in daten.trips if daten else []:
        try:
            tag = date.fromisoformat(trip.date).day
        except ValueError:
            continue
        anteil = trip.km_business if trip.is_business_km else 0
        geschaeftlich[tag] += anteil
        privat[tag] += trip.km_total - anteil
    hoechster = hoechster or 1
    saeulen = []
    for t in range(1, tage + 1):
        wochenende = date(jahr, monat, t).weekday() >= 5
        saeulen.append(
            Div(
                Div(cls="tag-geschaeftlich", style=f"height: {geschaeftlich[t] / hoechster * 100:.0f}%")
                if geschaeftlich[t]
                else None,
                Div(cls="tag-privat", style=f"height: {privat[t] / hoechster * 100:.0f}%") if privat[t] else None,
                cls="tl-tag" + (" wochenende" if wochenende else ""),
                title=_tooltip(date(jahr, monat, t), fahrten_je_tag.get(t, [])),
            )
        )
    return Div(*saeulen, cls="tagesleiste")


def _kachel(jahr: int, monat: int, daten: MonthData | None, leasing_km: int, befunde: int, hoechster: int) -> FT:
    km = daten.km_total if daten else 0
    fahrten = len(daten.trips) if daten else 0
    prozent = min(km / leasing_km * 100, 150) if leasing_km > 0 else 0.0
    anteil = daten.business_percentage if daten and km else 0.0
    liter = sum(t.fuel_liters for t in daten.trips if t.category in ("fuel", "fuel_private")) if daten else 0.0
    return A(
        Div(
            Span(month_name(monat), cls="kachel-monat"),
            Span(
                f"▲ {befunde}",
                cls="kachel-befunde",
                title=f"{befunde} {'Befund' if befunde == 1 else 'Befunde'} der Prüfung",
            )
            if befunde
            else None,
            Span(f"{prozent:.0f} %" if km else "", cls=f"kachel-prozent stufe-{_stufe(prozent)}"),
            cls="kachel-kopf",
        ),
        Div(
            Div(cls=f"balken-fuellung stufe-{_stufe(prozent)}", style=f"width: {min(prozent, 100):.0f}%"),
            cls="balken",
        ),
        Div(
            Span(f"{format_km(km)} km", cls="kachel-km") if km else Span("keine Fahrten", cls="gedaempft"),
            Span(f"von {format_km(leasing_km)}", cls="gedaempft") if km else None,
            cls="kachel-zeile",
        ),
        Div(
            Span(
                f"geschäftlich {format_km(daten.km_business)} km ({anteil:.0f} %)",
                cls="gruen" if anteil else "gedaempft",
            )
            if daten and km
            else None,
            Span(f"{fahrten} Fahrten", cls="gedaempft") if km else None,
            cls="kachel-zeile",
        ),
        Div(
            Span(f"privat {format_km(daten.km_private)} km", cls="gedaempft") if daten and km else None,
            Span(f"getankt {format_fuel(liter, 2)}", cls="tankfarbe") if liter else None,
            cls="kachel-zeile",
        ),
        _tagesleiste(jahr, monat, daten, hoechster),
        href=f"/fahrten?jahr={jahr}&monat={monat}",
        cls="kachel",
    )


def ansicht(ctx: Context, monat: Monat) -> FT:
    """Die zwoelf Kacheln und die Jahressumme."""
    db = ctx.db()
    monatsdaten = db.get_all_month_data(monat.jahr)
    leasing_km = ctx.vehicle.lease_km_per_month or 1500
    befunde = ctx.befunde_je_monat(monat.jahr)
    km_gesamt = sum(md.km_total for md in monatsdaten.values())
    km_geschaeftlich = sum(md.km_business for md in monatsdaten.values())
    km_privat = sum(md.km_private for md in monatsdaten.values())
    jahresleasing = leasing_km * 12
    hoechster = max((km for md in monatsdaten.values() for km in _tageskm(md).values()), default=0)
    anteil = km_geschaeftlich / km_gesamt * 100 if km_gesamt else 0.0
    rest = jahresleasing - km_gesamt
    return Div(
        Div(
            Span(f"Jahr {monat.jahr}", cls="legende"),
            Div(
                *[
                    _kachel(monat.jahr, m, monatsdaten.get(m), leasing_km, befunde.get(m, 0), hoechster)
                    for m in range(1, 13)
                ],
                cls="kachelraster",
            ),
            cls="panel kachelpanel",
        ),
        Div(
            Span(f"km gesamt: {format_km(km_gesamt)}"),
            Span("|", cls="trenner"),
            Span(f"geschäftlich: {format_km(km_geschaeftlich)} ({anteil:.0f} %)", cls="gruen"),
            Span("|", cls="trenner"),
            Span(f"privat: {format_km(km_privat)}"),
            Span("|", cls="trenner"),
            Span(f"Leasing: {format_km(jahresleasing)} km"),
            Span("|", cls="trenner"),
            Span(
                f"{'noch' if rest >= 0 else 'darüber'}: {format_km(abs(rest))} km",
                cls="gruen" if rest >= 0 else "schwere-error",
            ),
            cls="panel summe",
        ),
        cls="jahresansicht",
    )
