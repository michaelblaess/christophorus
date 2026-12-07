"""Fahrten mit Anhaenger: Speichern, Formulare und eigener Sollverbrauch in der Tankpruefung."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from christo.models.trip import Trip
from christo.services.database import Database
from christo.services.plausibility import check_fuel_consumption_range
from christo.services.tank_verlauf import STATUS_OK, STATUS_ZU_WENIG_KM, berechne_tankverlauf
from christo.services.trip_rules import normalize_trip
from christo.web.forms import form_from_trip, read_form, read_vehicle_form, trip_from_form
from tests.conftest import make_trip
from tests.test_fuel import fuel_trip, set_fuel_vehicle

VERBRAUCH = 7.2
ANHAENGER = 12.5


def _mit_anhaenger(database: Database) -> None:
    set_fuel_vehicle(database, tank_capacity_l=56.0, consumption_l_100km=VERBRAUCH)
    database.save_vehicle(replace(database.get_vehicle(), consumption_trailer_l_100km=ANHAENGER))


def _umzug(database: Database, anhaenger: bool) -> None:
    # 300 km mit Anhaenger: 37,5 L Soll statt 21,6 L
    database.add_trip(fuel_trip("2025-10-29", 40.0))
    database.add_trip(replace(make_trip("2025-10-31", 300), trailer=anhaenger, category="private"))
    database.add_trip(fuel_trip("2025-10-31", 37.5, private=True))


def test_anhaenger_und_anhaengerverbrauch_werden_gespeichert(database: Database) -> None:
    _mit_anhaenger(database)
    tid = database.add_trip(replace(make_trip("2025-10-31", 100), trailer=True))
    trip = database.get_trip_by_id(tid)
    assert trip is not None and trip.trailer
    database.update_trip(tid, replace(trip, trailer=False))
    assert database.get_trip_by_id(tid).trailer is False  # type: ignore[union-attr]
    assert database.get_vehicle().consumption_trailer_l_100km == ANHAENGER


def test_ohne_haken_ist_der_umzug_zu_viel_getankt(database: Database) -> None:
    _mit_anhaenger(database)
    _umzug(database, anhaenger=False)
    assert len(check_fuel_consumption_range(database)) == 1


def test_mit_haken_rechnet_die_pruefung_den_anhaengerverbrauch(database: Database) -> None:
    _mit_anhaenger(database)
    _umzug(database, anhaenger=True)
    assert check_fuel_consumption_range(database) == []


def test_tankverlauf_rechnet_den_anhaengerverbrauch() -> None:
    trips = [
        Trip(id=1, date="2025-10-29", category="fuel_private", fuel_liters=40.0, fuel_full_tank=True),
        Trip(id=2, date="2025-10-31", category="private", km_start=0, km_end=300, km_private=300, trailer=True),
        Trip(
            id=3,
            date="2025-10-31",
            category="fuel_private",
            km_start=300,
            km_end=300,
            fuel_liters=37.5,
            fuel_full_tank=True,
        ),
    ]
    ohne = berechne_tankverlauf(trips, 56.0, VERBRAUCH, winterzuschlag=False)
    mit = berechne_tankverlauf(trips, 56.0, VERBRAUCH, winterzuschlag=False, anhaengerverbrauch=ANHAENGER)
    assert ohne.abschnitte[0].status == STATUS_ZU_WENIG_KM
    assert mit.abschnitte[0].status == STATUS_OK
    assert mit.abschnitte[0].liter_soll == 37.5
    assert mit.stand_am(date(2025, 10, 31)) == 56.0


def test_ohne_anhaengerverbrauch_zaehlt_der_normale_wert() -> None:
    trips = [
        Trip(id=1, date="2025-10-29", category="fuel_private", fuel_liters=40.0, fuel_full_tank=True),
        Trip(id=2, date="2025-10-31", category="private", km_start=0, km_end=300, km_private=300, trailer=True),
        Trip(
            id=3,
            date="2025-10-31",
            category="fuel_private",
            km_start=300,
            km_end=300,
            fuel_liters=21.6,
            fuel_full_tank=True,
        ),
    ]
    assert berechne_tankverlauf(trips, 56.0, VERBRAUCH, winterzuschlag=False).abschnitte[0].status == STATUS_OK


def test_webformular_traegt_den_anhaenger_hin_und_zurueck() -> None:
    trip = Trip(id=5, date="2025-10-31", category="private", km_start=10, km_end=180, km_private=170, trailer=True)
    werte = form_from_trip(trip).values
    assert werte["anhaenger"] == "1"
    zurueck = trip_from_form(read_form(werte, {"private"}), 5)
    assert zurueck.trailer
    ohne = trip_from_form(read_form({**werte, "anhaenger": ""}, {"private"}), 5)
    assert not ohne.trailer


def test_webformular_fahrzeug_liest_den_anhaengerverbrauch() -> None:
    form = read_vehicle_form({"consumption_l_100km": "7,2", "consumption_trailer_l_100km": "12,5"})
    assert form.vehicle.consumption_trailer_l_100km == ANHAENGER


def test_info_fahrt_hat_keinen_anhaenger() -> None:
    rueckgabe = normalize_trip(Trip(date="2025-12-22", category="return", trailer=True))
    assert not rueckgabe.trailer
