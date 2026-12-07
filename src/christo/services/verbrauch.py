"""Sollverbrauch je Fahrt: Fahrten mit Anhaenger rechnen mit dem eigenen Anhaengerverbrauch."""

from christo.models.trip import Trip


def soll_liter(trip: Trip, verbrauch: float, anhaengerverbrauch: float) -> float:
    """Liter, die die Fahrt nach den Fahrzeugdaten verbraucht haben sollte.

    Ohne gepflegten Anhaengerverbrauch zaehlt auch eine Anhaengerfahrt mit dem normalen Wert,
    sonst wuerde ein leeres Feld die Fahrt aus der Rechnung nehmen.
    """
    satz = anhaengerverbrauch if trip.trailer and anhaengerverbrauch > 0 else verbrauch
    return max(0, trip.km_end - trip.km_start) * satz / 100.0
