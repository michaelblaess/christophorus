"""Kostenvergleich: Fahrtenbuchmethode gegen 1-%-Regelung, je Kalenderjahr.

Rechnet nur nach, was im Fahrtenbuch steht, und ist ausdruecklich keine Steuerberatung:
Ob die 1-%-Regelung ueberhaupt in Frage kommt (mehr als 50 % betriebliche Nutzung), welche
Kosten zaehlen und was am Ende an Steuer gespart wird, entscheidet die Steuerberatung. Der
Grenzsteuersatz steht deshalb bewusst nicht hier.

- Kosten: die Betraege der Belege des Jahres, nach Kostenart. Ohne gesetzte Kostenart zaehlt
  ein Beleg im Ordner tanken als Kraftstoff und im Ordner service als Werkstatt, alles andere
  nur mit ausdruecklicher Kostenart.
- Fahrtenbuchmethode: privater Anteil der gefahrenen km mal Kosten.
- 1-%-Regelung: 1 % des auf volle 100 EUR abgerundeten Bruttolistenpreises je Monat, in dem
  das Fahrzeug genutzt wurde (ein angefangener Monat zaehlt voll), hoechstens die Kosten
  (Kostendeckelung).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date

from christo.models.trip import get_informational_categories
from christo.models.vehicle import Vehicle
from christo.services import document_store
from christo.services.database import Database

COST_LEASE = "lease"
COST_FUEL = "fuel"
COST_SERVICE = "service"
COST_OTHER = "other"
COST_NONE = "none"

COST_TYPES: tuple[tuple[str, str], ...] = (
    (COST_LEASE, "Leasing und Abo"),
    (COST_FUEL, "Kraftstoff"),
    (COST_SERVICE, "Werkstatt und Pflege"),
    (COST_OTHER, "Sonstige Kfz-Kosten"),
    (COST_NONE, "Keine Kfz-Kosten"),
)
"""Kostenarten mit Beschriftung, in der Reihenfolge der Auswahl. COST_NONE zaehlt nie."""

_FOLDER_DEFAULTS = {"tanken": COST_FUEL, "service": COST_SERVICE}


def effective_cost_type(document: dict[str, object]) -> str | None:
    """Die Kostenart eines Belegs: gesetzt, sonst aus dem Ordner, sonst None."""
    gesetzt = str(document.get("cost_type") or "").strip()
    if gesetzt:
        return gesetzt
    teile = str(document.get("path", "")).replace("\\", "/").split("/")
    return _FOLDER_DEFAULTS.get(teile[1] if len(teile) > 2 else "")


@dataclass(frozen=True)
class Kostenvergleich:
    """Ergebnis fuer ein Jahr.

    Attributes:
        jahr: Das Kalenderjahr.
        kosten: Summe je Kostenart (nur Arten mit Betrag).
        belege_mit_betrag: Wie viele Belege in die Kosten eingingen.
        belege_ohne_betrag: Belege mit Kfz-Kostenart, aber ohne Betrag - fehlen in der Summe.
        km_geschaeftlich: Geschaeftliche km im Jahr.
        km_privat: Private km im Jahr.
        monate_mit_fahrten: Monate des Jahres, in denen mindestens eine Fahrt steht.
        nutzungsmonate: Monate, in denen das Fahrzeug laut Vertrag genutzt wurde.
        listenpreis: Bruttolistenpreis, 0 wenn nicht gepflegt.
    """

    jahr: int
    kosten: dict[str, float] = field(default_factory=dict)
    belege_mit_betrag: int = 0
    belege_ohne_betrag: int = 0
    km_geschaeftlich: int = 0
    km_privat: int = 0
    monate_mit_fahrten: tuple[int, ...] = ()
    nutzungsmonate: int = 0
    listenpreis: float = 0.0

    @property
    def kosten_gesamt(self) -> float:
        return round(sum(self.kosten.values()), 2)

    @property
    def km_gesamt(self) -> int:
        return self.km_geschaeftlich + self.km_privat

    @property
    def privatanteil(self) -> float:
        """Privater Anteil an den gefahrenen km, 0..1."""
        return self.km_privat / self.km_gesamt if self.km_gesamt else 0.0

    @property
    def fahrtenbuch_entnahme(self) -> float:
        return round(self.kosten_gesamt * self.privatanteil, 2)

    @property
    def listenpreis_abgerundet(self) -> float:
        return math.floor(self.listenpreis / 100) * 100

    @property
    def pauschal_ungedeckelt(self) -> float:
        return round(self.listenpreis_abgerundet * 0.01 * self.nutzungsmonate, 2)

    @property
    def pauschal_entnahme(self) -> float:
        """1-%-Wert, hoechstens die Kosten (Kostendeckelung)."""
        return min(self.pauschal_ungedeckelt, self.kosten_gesamt)

    @property
    def gedeckelt(self) -> bool:
        return self.pauschal_ungedeckelt > self.kosten_gesamt

    @property
    def unterschied(self) -> float:
        """Um so viel ist die Entnahme nach Fahrtenbuch kleiner als pauschal (negativ: groesser)."""
        return round(self.pauschal_entnahme - self.fahrtenbuch_entnahme, 2)

    @property
    def gleichstand_privatanteil(self) -> float | None:
        """Privatanteil, bei dem beide Methoden gleich viel ergeben, None ohne Kosten."""
        return self.pauschal_entnahme / self.kosten_gesamt if self.kosten_gesamt else None

    @property
    def ueber_haelfte_betrieblich(self) -> bool:
        return self.km_gesamt > 0 and self.km_geschaeftlich / self.km_gesamt > 0.5


def _beleg_datum(document: dict[str, object], database: Database) -> date | None:
    hinweis = document_store.date_hint(str(document.get("path", "")).replace("\\", "/").rsplit("/", 1)[-1])
    if hinweis is not None:
        return date.fromisoformat(hinweis.date)
    trip_id = document.get("trip_id")
    if trip_id:
        fahrt = database.get_trip_by_id(int(str(trip_id)))
        if fahrt is not None and fahrt.date:
            try:
                return date.fromisoformat(fahrt.date)
            except ValueError:
                return None
    return None


def _nutzungsmonate(vehicle: Vehicle, jahr: int) -> int:
    """Kalendermonate des Jahres, die der Vertragszeitraum beruehrt. Ohne Zeitraum: 12."""
    try:
        beginn = date.fromisoformat(vehicle.start_date) if vehicle.start_date else date(jahr, 1, 1)
        ende = date.fromisoformat(vehicle.end_date) if vehicle.end_date else date(jahr, 12, 31)
    except ValueError:
        return 12
    von = max(beginn, date(jahr, 1, 1))
    bis = min(ende, date(jahr, 12, 31))
    if bis < von:
        return 0
    return (bis.year - von.year) * 12 + bis.month - von.month + 1


def berechne(database: Database, jahr: int) -> Kostenvergleich:
    """Stellt den Vergleich fuer ein Kalenderjahr zusammen.

    Args:
        database: Das geoeffnete Fahrtenbuch.
        jahr: Das Kalenderjahr.

    Returns:
        Kosten, km und die Werte beider Methoden.
    """
    kosten: dict[str, float] = {}
    mit_betrag = ohne_betrag = 0
    for beleg in database.get_all_documents():
        art = effective_cost_type(beleg)
        if art is None or art == COST_NONE:
            continue
        tag = _beleg_datum(beleg, database)
        if tag is None or tag.year != jahr:
            continue
        betrag = beleg.get("amount")
        if betrag is None:
            ohne_betrag += 1
            continue
        kosten[art] = round(kosten.get(art, 0.0) + float(str(betrag)), 2)
        mit_betrag += 1

    informativ = get_informational_categories()
    geschaeftlich = privat = 0
    monate: set[int] = set()
    for fahrt in database.get_trips_for_year(jahr):
        if fahrt.category in informativ:
            continue
        geschaeftlich += fahrt.km_business
        privat += fahrt.km_private
        if fahrt.km_business or fahrt.km_private:
            monate.add(int(fahrt.date[5:7]))

    vehicle = database.get_vehicle()
    return Kostenvergleich(
        jahr=jahr,
        kosten=kosten,
        belege_mit_betrag=mit_betrag,
        belege_ohne_betrag=ohne_betrag,
        km_geschaeftlich=geschaeftlich,
        km_privat=privat,
        monate_mit_fahrten=tuple(sorted(monate)),
        nutzungsmonate=_nutzungsmonate(vehicle, jahr),
        listenpreis=vehicle.list_price,
    )
