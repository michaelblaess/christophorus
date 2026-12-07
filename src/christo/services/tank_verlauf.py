"""Tankverlauf ueber das ganze Fahrtenbuch: Fuellstand je Tag und Pruefung je Tankabschnitt.

Nach einer Volltankung ist der Tank voll, danach wird jede Fahrt mit dem Sollverbrauch aus den
Fahrzeugdaten abgezogen. Die naechste Volltankung zeigt, ob die Strecke dazwischen zur getankten
Menge passt. Dieselbe Rechnung wie check_fuel_consumption_range, nur je Tag aufgeloest, damit der
Kalender den Abschnitt markieren kann.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import date

from christo.models.trip import CATEGORY_RETURN, Trip
from christo.services.plausibility import (
    FUEL_MIN_INTERVAL_KM,
    FUEL_TOLERANCE,
    FUEL_WINTER_EXTRA,
    FUEL_WINTER_MONTHS,
)
from christo.services.verbrauch import soll_liter

FUEL_CATEGORIES = ("fuel", "fuel_private")

STATUS_OK = "ok"
STATUS_ZU_WENIG_KM = "zu_wenig_km"
STATUS_ZU_VIELE_KM = "zu_viele_km"


@dataclass(frozen=True)
class TankAbschnitt:
    """
    Strecke zwischen zwei Volltankungen mit Soll- und Istmenge.
    """

    von: date
    bis: date
    km: int
    liter_ist: float
    liter_soll: float
    status: str

    @property
    def verbrauch(self) -> float:
        """
        Tatsaechlicher Verbrauch in l/100 km.
        """
        return self.liter_ist * 100.0 / self.km if self.km > 0 else 0.0

    def km_differenz(self, sollverbrauch: float) -> int:
        """
        Kilometer, die zur getankten Menge fehlen (positiv) oder zu viel sind (negativ).
        """
        return round((self.liter_ist - self.liter_soll) * 100.0 / sollverbrauch) if sollverbrauch > 0 else 0


@dataclass
class TankVerlauf:
    """
    Fuellstand am Ende jedes Fahrtags und alle geprueftenn Tankabschnitte.
    """

    tankinhalt: float
    sollverbrauch: float
    stand: dict[date, float] = field(default_factory=dict)
    abschnitte: list[TankAbschnitt] = field(default_factory=list)
    rueckgabe: date | None = None

    def stand_am(self, tag: date) -> float | None:
        """
        Fuellstand am Ende des Tages, an Tagen ohne Fahrt der des letzten Fahrtags davor.

        Nach der Rueckgabe des Fahrzeugs gibt es keinen Stand mehr.
        """
        if self.rueckgabe is not None and tag > self.rueckgabe:
            return None
        tage = sorted(self.stand)
        index = bisect_right(tage, tag)
        return self.stand[tage[index - 1]] if index > 0 else None

    def abschnitt_fuer(self, tag: date) -> TankAbschnitt | None:
        """
        Abschnitt, in dem der Tag liegt. Der Tag der ersten Tankung gehoert noch zum Abschnitt davor.
        """
        for abschnitt in self.abschnitte:
            if abschnitt.von < tag <= abschnitt.bis:
                return abschnitt
        return None

    def abschnitt_endet_am(self, tag: date) -> TankAbschnitt | None:
        """
        Abschnitt, dessen abschliessende Volltankung auf diesen Tag faellt.

        Enden mehrere Abschnitte am selben Tag (zwei Volltankungen), werden sie zusammengefasst.
        Sonst stuende nur der erste in der Kachel, und der auffaelligere zweite fehlte.
        """
        enden = [a for a in self.abschnitte if a.bis == tag]
        if len(enden) <= 1:
            return enden[0] if enden else None
        stati = {a.status for a in enden}
        status = next((s for s in (STATUS_ZU_WENIG_KM, STATUS_ZU_VIELE_KM) if s in stati), STATUS_OK)
        return TankAbschnitt(
            von=min(a.von for a in enden),
            bis=tag,
            km=sum(a.km for a in enden),
            liter_ist=sum(a.liter_ist for a in enden),
            liter_soll=sum(a.liter_soll for a in enden),
            status=status,
        )


def berechne_tankverlauf(
    trips: list[Trip],
    tankinhalt: float,
    sollverbrauch: float,
    winterzuschlag: bool = True,
    anhaengerverbrauch: float = 0.0,
) -> TankVerlauf:
    """
    Rechnet den Fuellstand je Tag und prueft jeden Abschnitt zwischen zwei Volltankungen.

    Vor der ersten Volltankung ist der Stand unbekannt, diese Tage fehlen in ``stand``.

    Args:
        trips: Alle Fahrten des Fahrtenbuchs, nach Datum und Zeit sortiert.
        tankinhalt: Nenninhalt des Tanks in Litern.
        sollverbrauch: Durchschnittsverbrauch laut Fahrzeugdaten in l/100 km.
        winterzuschlag: Ob in Wintermonaten die hoehere Toleranz gilt.
        anhaengerverbrauch: Sollverbrauch fuer Fahrten mit Anhaenger, 0 heisst wie ohne.

    Returns:
        Fuellstand je Tag und gepruefte Abschnitte.
    """
    verlauf = TankVerlauf(tankinhalt=tankinhalt, sollverbrauch=sollverbrauch)
    if tankinhalt <= 0 or sollverbrauch <= 0:
        return verlauf

    fuellstand: float | None = None
    letzte_volltankung: Trip | None = None
    nachgetankt = 0.0
    soll_seit_volltankung = 0.0

    for trip in trips:
        if trip.category == CATEGORY_RETURN:
            verlauf.rueckgabe = date.fromisoformat(trip.date)
        if trip.is_informational:
            continue
        tag = date.fromisoformat(trip.date)
        verbraucht = soll_liter(trip, sollverbrauch, anhaengerverbrauch)
        soll_seit_volltankung += verbraucht
        if fuellstand is not None:
            fuellstand -= verbraucht

        ist_tankung = trip.category in FUEL_CATEGORIES and trip.fuel_liters > 0
        if ist_tankung and trip.fuel_full_tank:
            if letzte_volltankung is not None:
                km = trip.km_end - letzte_volltankung.km_end
                if km >= FUEL_MIN_INTERVAL_KM:
                    verlauf.abschnitte.append(
                        _pruefe(
                            letzte_volltankung,
                            trip,
                            km,
                            trip.fuel_liters + nachgetankt,
                            soll_seit_volltankung,
                            winterzuschlag,
                        )
                    )
            fuellstand = tankinhalt
            letzte_volltankung = trip
            nachgetankt = 0.0
            soll_seit_volltankung = 0.0
        elif ist_tankung:
            nachgetankt += trip.fuel_liters
            if fuellstand is not None:
                fuellstand = min(tankinhalt, fuellstand + trip.fuel_liters)

        if fuellstand is not None:
            verlauf.stand[tag] = fuellstand

    return verlauf


def _pruefe(
    vorher: Trip,
    tankung: Trip,
    km: int,
    liter_ist: float,
    liter_soll: float,
    winterzuschlag: bool,
) -> TankAbschnitt:
    """
    Vergleicht die getankte Menge mit dem Sollverbrauch auf der Strecke.
    """
    bis = date.fromisoformat(tankung.date)
    toleranz = FUEL_TOLERANCE + (FUEL_WINTER_EXTRA if winterzuschlag and bis.month in FUEL_WINTER_MONTHS else 0.0)
    # Verglichen wird die Menge, nicht der Schnitt: so zaehlen Anhaengerfahrten mit ihrem eigenen Satz
    if liter_ist > liter_soll * (1 + toleranz):
        status = STATUS_ZU_WENIG_KM
    elif liter_ist < liter_soll * (1 - toleranz):
        status = STATUS_ZU_VIELE_KM
    else:
        status = STATUS_OK
    return TankAbschnitt(
        von=date.fromisoformat(vorher.date),
        bis=bis,
        km=km,
        liter_ist=liter_ist,
        liter_soll=liter_soll,
        status=status,
    )
