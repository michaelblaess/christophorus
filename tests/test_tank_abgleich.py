"""Abgleich der Tankzahlungen (tr-monitor, nur lesend) mit den Tankfahrten."""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from christo.models.trip import Trip
from christo.models.vehicle import Vehicle
from christo.services import tank_abgleich
from christo.services.tank_abgleich import Zahlung, abgleichen, ist_tankstelle, tankstelle_zum_haendler

# Spalten wie in tr-monitor, nur die, die der Abgleich liest, plus zwei zur Tarnung
TR_SCHEMA = (
    "CREATE TABLE tr_export (transaction_id TEXT, datetime_utc TEXT, date TEXT, type TEXT,"
    " name TEXT, amount TEXT, description TEXT)"
)


def _tr_db(pfad: Path, zeilen: list[tuple[str, str, str, str, str]]) -> Path:
    """Legt eine kleine tr_export-Tabelle an: (Kennung, Tag, Typ, Name, Betrag)."""
    verbindung = sqlite3.connect(pfad)
    verbindung.execute(TR_SCHEMA)
    verbindung.executemany(
        "INSERT INTO tr_export (transaction_id, datetime_utc, date, type, name, amount) VALUES (?, ?, ?, ?, ?, ?)",
        [(k, f"{t}T09:00:00Z", t, typ, name, betrag) for k, t, typ, name, betrag in zeilen],
    )
    verbindung.commit()
    verbindung.close()
    return pfad


def _fahrt(fid: int, tag: str, kategorie: str = "fuel_private", zeit: str = "17:00") -> Trip:
    return Trip(id=fid, date=tag, time_from=zeit, category=kategorie, destination="HEM Altlandsberg")


def _zahlung(kennung: str, tag: str, haendler: str = "HEM Tankstelle", betrag: str = "77.70") -> Zahlung:
    return Zahlung(kennung, date.fromisoformat(tag), haendler, Decimal(betrag))


# --- Haendler ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("haendler", "erwartet"),
    [
        ("HEM Tankstelle", True),
        ("TANKSTELLE MUSTERSTATION", True),
        ("ARAL Station Berlin", True),
        ("TOTAL SERVICE STATION", True),
        ("STAR Vogelsdorf", True),
        ("SPRINT TANKSTELLE 7125", True),
        ("PAYPAL *PLAYSTATION", False),
        ("REWE Markt", False),
        ("Starbucks", False),
    ],
)
def test_station_names_are_recognised(haendler: str, erwartet: bool) -> None:
    assert ist_tankstelle(haendler) is erwartet


def test_the_station_from_the_address_book_must_be_unique() -> None:
    stationen = [
        {"name": "HEM Altlandsberg", "address": "Radebrück 31"},
        {"name": "star Vogelsdorf", "address": "Frankfurter Chaussee 85"},
        {"name": "star Zehlendorf", "address": "Lindenthaler Allee 42"},
        {"name": "Sprint Berlin", "address": "Gosener Damm 13"},
        {"name": "Sprint Tankstelle D.Bernsee", "address": "Fürstenwalder Damm 445"},
    ]
    assert tankstelle_zum_haendler("HEM Tankstelle", stationen) == stationen[0]
    assert tankstelle_zum_haendler("STAR Vogelsdorf", stationen) == stationen[1]
    # zwei Sprint-Stationen, keine ist besser - lieber kein Vorschlag als ein falscher
    assert tankstelle_zum_haendler("SPRINT TANKSTELLE 7125", stationen) is None
    assert tankstelle_zum_haendler("TOTAL SERVICE STATION", stationen) is None


# --- Lesen aus tr-monitor ---------------------------------------------------------------


def test_only_station_card_payments_are_read(tmp_path: Path) -> None:
    pfad = _tr_db(
        tmp_path / "portfolio.db",
        [
            ("a", "2025-01-13", "CARD_TRANSACTION", "HEM Tankstelle", "-77.700000"),
            ("b", "2025-01-14", "CARD_TRANSACTION", "REWE Markt", "-12.00"),
            ("c", "2025-01-15", "CARD_TRANSACTION", "PAYPAL *PLAYSTATION", "-9.99"),
            ("d", "2025-01-16", "CARD_TRANSACTION", "HEM Tankstelle", "5.00"),  # Erstattung
            ("e", "2025-01-17", "TRANSFER_OUTBOUND", "Tankstelle Meier", "-100.00"),
            ("f", "2025-02-02", "CARD_TRANSACTION_INTERNATIONAL", "ESSO Station", "-60.10"),
            ("g", "2025-03-01", "CARD_TRANSACTION", "HEM Tankstelle", "-50.00"),  # ausserhalb
        ],
    )
    zahlungen = tank_abgleich.tankzahlungen(pfad, date(2025, 1, 1), date(2025, 2, 28))
    assert [(z.kennung, z.betrag) for z in zahlungen] == [("a", Decimal("77.70")), ("f", Decimal("60.10"))]
    assert zahlungen[0].betrag_text == "77,70 EUR"


def test_the_tr_database_is_opened_read_only(tmp_path: Path) -> None:
    pfad = _tr_db(tmp_path / "portfolio.db", [("a", "2025-01-13", "CARD_TRANSACTION", "HEM Tankstelle", "-1")])
    vorher = pfad.stat().st_mtime_ns, pfad.read_bytes()
    tank_abgleich.tankzahlungen(pfad, date(2025, 1, 1), date(2025, 12, 31))
    assert (pfad.stat().st_mtime_ns, pfad.read_bytes()) == vorher
    assert not (tmp_path / "portfolio.db-journal").exists()


def test_a_missing_database_says_so(tmp_path: Path) -> None:
    with pytest.raises(tank_abgleich.TrDatenbankFehltError):
        tank_abgleich.tankzahlungen(tmp_path / "fehlt.db", date(2025, 1, 1), date(2025, 12, 31))


def test_the_path_can_be_set_by_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(tank_abgleich.TR_DB_UMGEBUNG, str(tmp_path / "x.db"))
    assert tank_abgleich.tr_pfad() == tmp_path / "x.db"
    monkeypatch.delenv(tank_abgleich.TR_DB_UMGEBUNG)
    assert tank_abgleich.tr_pfad() == tank_abgleich.STANDARD_TR_DB


# --- Zuordnen ---------------------------------------------------------------------------


def test_a_payment_belongs_to_a_fuel_trip_up_to_three_days_before() -> None:
    # Getankt am Samstag, gebucht am Montag - so steht es im Bankexport
    zeilen = abgleichen([_zahlung("a", "2025-01-13")], [_fahrt(1, "2025-01-11")], {1: 1})
    assert [(z.status, z.fahrt.id if z.fahrt else None, z.belege) for z in zeilen] == [("zugeordnet", 1, 1)]


def test_a_weekend_can_put_four_days_between_fuelling_and_booking() -> None:
    # Echter Fall: Freitag 21.11.2025 getankt, Dienstag 25.11.2025 gebucht (laut DATEV-Scan)
    zeilen = abgleichen([_zahlung("a", "2025-11-25", "TANKSTELLE MUSTERSTATION")], [_fahrt(1, "2025-11-21")])
    assert [z.status for z in zeilen] == ["zugeordnet"]


def test_a_trip_five_days_before_or_after_the_booking_does_not_match() -> None:
    zeilen = abgleichen(
        [_zahlung("a", "2025-01-16")],
        [_fahrt(1, "2025-01-11"), _fahrt(2, "2025-01-17")],
    )
    assert sorted(z.status for z in zeilen) == ["ohne_fahrt", "ohne_zahlung", "ohne_zahlung"]


def test_each_trip_is_used_once_and_the_closest_wins() -> None:
    zeilen = abgleichen(
        [_zahlung("a", "2025-01-13"), _zahlung("b", "2025-01-14")],
        [_fahrt(1, "2025-01-11"), _fahrt(2, "2025-01-13")],
    )
    zuordnung = {z.zahlung.kennung: z.fahrt.id for z in zeilen if z.zahlung and z.fahrt}
    assert zuordnung == {"a": 2, "b": 1}


def test_one_payment_two_receipts_takes_the_recent_one() -> None:
    # Echter Fall Mazda: HEM-Belege vom 05.02. und 12.02.2025, nur eine HEM-Zahlung am 14.02.
    eingang = [
        (1, date(2025, 2, 5), "2025-02-05 2013 tanken HEM Altlandsberg.pdf"),
        (2, date(2025, 2, 12), "2025-02-12 1948 tanken HEM Altlandsberg.pdf"),
    ]
    zeilen = abgleichen([_zahlung("h", "2025-02-14", "HEM Tankstelle", "57.13")], [], eingang=eingang)
    assert zeilen[0].beleg_id == 2


def test_only_fuel_trips_count() -> None:
    zeilen = abgleichen([_zahlung("a", "2025-01-13")], [_fahrt(1, "2025-01-12", kategorie="private")])
    assert [z.status for z in zeilen] == ["ohne_fahrt"]


def test_a_payment_without_trip_gets_a_receipt_from_the_inbox() -> None:
    zeilen = abgleichen(
        [_zahlung("a", "2025-01-13")], [], eingang=[(7, date(2025, 1, 11), "x.jpg"), (8, date(2025, 1, 1), "y.jpg")]
    )
    assert zeilen[0].beleg_id == 7


def test_a_discarded_payment_is_marked_and_takes_no_trip() -> None:
    zeilen = abgleichen([_zahlung("a", "2025-01-13")], [_fahrt(1, "2025-01-12")], ausgeblendet=["a"])
    stand = {(z.zahlung.kennung if z.zahlung else None, z.ausgeblendet, z.status) for z in zeilen}
    assert stand == {("a", True, "ohne_fahrt"), (None, False, "ohne_zahlung")}


def test_the_station_name_wins_over_the_closer_day() -> None:
    # Echter Fall Dezember 2025: Tankstelle Muster am 22.12., HEM am 23.12., gebucht am 23. und 25.12.
    eingang = [
        (8, date(2025, 12, 22), "2025-12-22 1736 tanken Musterstation Beispielort.jpg"),
        (9, date(2025, 12, 23), "2025-12-23 1030 tanken HEM Altlandsberg.jpg"),
    ]
    zeilen = abgleichen(
        [
            _zahlung("g", "2025-12-23", "TANKSTELLE MUSTERSTATION", "50.74"),
            _zahlung("h", "2025-12-25", "HEM Tankstelle", "55.90"),
        ],
        [],
        eingang=eingang,
    )
    assert {z.zahlung.kennung: z.beleg_id for z in zeilen if z.zahlung} == {"g": 8, "h": 9}


def test_a_word_start_is_enough_for_the_station() -> None:
    # Bank: "TOTAL SERVICE STATION", Beleg: "TotalEnergies" - am selben Tag ein HEM-Beleg
    eingang = [
        (1, date(2025, 3, 14), "2025-03-14 1300 tanken HEM Altlandsberg.pdf"),
        (2, date(2025, 3, 14), "2025-03-14 1516 tanken TotalEnergies Berlin.pdf"),
    ]
    zeilen = abgleichen([_zahlung("t", "2025-03-15", "TOTAL SERVICE STATION")], [], eingang=eingang)
    assert zeilen[0].beleg_id == 2


def test_the_station_name_also_decides_between_trips() -> None:
    Musterstation = Trip(id=1, date="2025-12-22", category="fuel_private", destination="Tankstelle Muster\nBeispielort")
    hem = Trip(id=2, date="2025-12-23", category="fuel_private", destination="HEM Altlandsberg\nRadebrück 31")
    zeilen = abgleichen([_zahlung("g", "2025-12-23", "TANKSTELLE MUSTERSTATION")], [Musterstation, hem])
    assert [z.fahrt.id for z in zeilen if z.zahlung] == [1]


# --- Weboberflaeche ---------------------------------------------------------------------


@pytest.fixture
def web(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[object]:
    pytest.importorskip("fasthtml")
    from starlette.testclient import TestClient

    from christo.services.fahrtenbuch import Fahrtenbuch
    from christo.web.app import create_app
    from christo.web.workspace import direct

    quelle = tmp_path / "Testwagen"
    quelle.mkdir()
    fb = Fahrtenbuch.create(
        quelle,
        # Vertragsende deutsch wie aus der TUI - so steht es in der echten Datenbank
        Vehicle(name="Testwagen", start_km=1000, end_km=5000, start_date="2025-01-01", end_date="22.12.2025"),
    )
    fb.database.add_address("gas_station", "HEM Altlandsberg", "Radebrück 31, 15345 Altlandsberg", 18)
    fb.database.add_trip(
        Trip(
            date="2025-01-11",
            time_from="17:00",
            time_to="17:30",
            destination="HEM Altlandsberg",
            purpose="Tanken",
            category="fuel_private",
            km_start=1000,
            km_end=1010,
            km_private=10,
            fuel_liters=44.68,
        )
    )
    fb.close()
    tr = _tr_db(
        tmp_path / "portfolio.db",
        [
            ("z1", "2025-01-13", "CARD_TRANSACTION", "HEM Tankstelle", "-77.70"),
            ("z2", "2025-01-27", "CARD_TRANSACTION", "HEM Tankstelle", "-79.89"),
            ("z3", "2025-02-05", "CARD_TRANSACTION", "TANKSTELLE MUSTERSTATION", "-3.50"),
            ("z4", "2025-12-28", "CARD_TRANSACTION", "HEM Tankstelle", "-70.00"),  # nach der Rueckgabe
        ],
    )
    monkeypatch.setenv(tank_abgleich.TR_DB_UMGEBUNG, str(tr))
    with TestClient(create_app(direct(quelle)), base_url="http://127.0.0.1:5056") as client:
        client.quelle = quelle  # type: ignore[attr-defined]
        client.tr = tr  # type: ignore[attr-defined]
        yield client


def test_the_tab_lists_payments_trips_and_actions(web: object) -> None:
    html = web.get("/abgleich?jahr=2025").text  # type: ignore[attr-defined]
    assert ">Abgleich<" in html
    assert "1 passen" in html
    assert "2 Zahlungen ohne Tankfahrt" in html
    assert "1 Tankfahrten ohne Beleg" in html
    assert "77,70 EUR" in html and "79,89 EUR" in html
    assert "70,00 EUR" not in html  # nach dem Vertragsende, gehoert zum naechsten Auto
    # Der Vorschlag oeffnet den Fahrtdialog mit Tag, Tankstelle und Kategorie
    assert "/fahrten/neu?datum=2025-01-27&amp;kategorie=fuel_private&amp;zweck=Tanken&amp;ziel=HEM+Altlandsberg" in html


def test_the_proposal_opens_a_prefilled_trip_dialog_and_writes_nothing(web: object) -> None:
    client = web
    html = client.get(  # type: ignore[attr-defined]
        "/fahrten/neu?datum=2025-01-27&kategorie=fuel_private&zweck=Tanken&ziel=HEM+Altlandsberg%0ARadebr%C3%BCck+31",
        headers={"HX-Request": "true"},
    ).text
    assert 'value="27.01.2025"' in html
    assert 'value="Tanken"' in html
    assert "HEM Altlandsberg\nRadebrück 31</textarea>" in html
    assert re.search(r'<option value="fuel_private" selected', html)
    assert "79,89 EUR" in client.get("/abgleich?jahr=2025").text  # type: ignore[attr-defined]
    assert "1 passen" in client.get("/abgleich?jahr=2025").text  # type: ignore[attr-defined]


def test_an_unknown_category_in_the_link_is_ignored(web: object) -> None:
    html = web.get("/fahrten/neu?datum=2025-01-27&kategorie=quatsch", headers={"HX-Request": "true"}).text  # type: ignore[attr-defined]
    assert re.search(r'<option value="business" selected', html)


def test_discarding_a_payment_moves_it_aside_and_back(web: object) -> None:
    client = web
    antwort = client.post("/abgleich/ausblenden?jahr=2025&kennung=z3", headers={"HX-Request": "true"})  # type: ignore[attr-defined]
    assert "1 Zahlungen ohne Tankfahrt" in antwort.text
    assert "Als kein Tanken verworfen (1)" in antwort.text
    antwort = client.post("/abgleich/einblenden?jahr=2025&kennung=z3", headers={"HX-Request": "true"})  # type: ignore[attr-defined]
    assert "2 Zahlungen ohne Tankfahrt" in antwort.text
    assert "verworfen" not in antwort.text


def test_a_receipt_on_the_last_contract_day_keeps_its_late_booking(web: object) -> None:
    client = web
    from christo.services.database import Database

    quelle = Path(client.quelle)  # type: ignore[attr-defined]
    ordner = quelle / "belege" / "tanken"
    ordner.mkdir(parents=True)
    (ordner / "2025-12-22 1736 tanken Musterstation Beispielort.jpg").write_bytes(b"x")
    (ordner / "2025-12-23 1030 tanken HEM.jpg").write_bytes(b"x")
    db = Database(quelle)
    db.open()
    db.add_document("belege/tanken/2025-12-22 1736 tanken Musterstation Beispielort.jpg")
    db.add_document("belege/tanken/2025-12-23 1030 tanken HEM.jpg")
    db.close()
    html = client.get("/abgleich?jahr=2025").text  # type: ignore[attr-defined]
    # z4 ist am 28.12. gebucht, sein Beleg vom 23.12. liegt nach dem Vertragsende
    assert "70,00 EUR" not in html
    tr = Path(client.tr)  # type: ignore[attr-defined]
    verbindung = sqlite3.connect(tr)
    verbindung.execute(
        "INSERT INTO tr_export (transaction_id, datetime_utc, date, type, name, amount)"
        " VALUES ('z5', '2025-12-23T09:00:00Z', '2025-12-23', 'CARD_TRANSACTION', 'TANKSTELLE MUSTERSTATION', '-61.20')"
    )
    verbindung.commit()
    verbindung.close()
    html = client.get("/abgleich?jahr=2025").text  # type: ignore[attr-defined]
    assert "61,20 EUR" in html  # gebucht nach dem Vertrag, getankt am letzten Tag


def test_an_early_january_booking_belongs_to_last_year(web: object) -> None:
    client = web
    from christo.services.database import Database

    quelle = Path(client.quelle)  # type: ignore[attr-defined]
    ordner = quelle / "belege" / "tanken"
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / "2025-12-20 1313 tanken Musterstation Beispielort.jpg").write_bytes(b"x")
    db = Database(quelle)
    db.open()
    db.add_document("belege/tanken/2025-12-20 1313 tanken Musterstation Beispielort.jpg")
    # Vertrag ueber den Jahreswechsel, sonst ist 2026 leer
    fahrzeug = db.get_vehicle()
    fahrzeug.end_date = "31.12.2026"
    db.save_vehicle(fahrzeug)
    db.add_trip(
        Trip(
            date="2025-12-31",
            time_from="10:00",
            time_to="10:30",
            destination="HEM Altlandsberg",
            purpose="Tanken",
            category="fuel_private",
            km_private=10,
            km_end=10,
        )
    )
    db.close()
    verbindung = sqlite3.connect(Path(client.tr))  # type: ignore[attr-defined]
    verbindung.executemany(
        "INSERT INTO tr_export (transaction_id, datetime_utc, date, type, name, amount) VALUES (?, ?, ?, ?, ?, ?)",
        [
            ("j1", "2025-12-22T09:00:00Z", "2025-12-22", "CARD_TRANSACTION", "TANKSTELLE MUSTERSTATION", "-57.59"),
            ("j2", "2026-01-02T09:00:00Z", "2026-01-02", "CARD_TRANSACTION", "ESSO Station", "-102.14"),
            ("j3", "2026-01-02T10:00:00Z", "2026-01-02", "CARD_TRANSACTION", "HEM Tankstelle", "-66.66"),
        ],
    )
    verbindung.commit()
    verbindung.close()
    vorjahr = client.get("/abgleich?jahr=2025").text  # type: ignore[attr-defined]
    assert "57,59 EUR" in vorjahr
    assert "66,66 EUR" in vorjahr  # Fahrt am 31.12., gebucht am 02.01.
    # Im Folgejahr darf der Dezember-Beleg nicht noch einmal an einer Januar-Zahlung haengen
    folgejahr = client.get("/abgleich?jahr=2026").text  # type: ignore[attr-defined]
    assert "102,14 EUR" in folgejahr
    assert "57,59 EUR" not in folgejahr
    assert "66,66 EUR" not in folgejahr
    assert "beleg=" not in folgejahr


def test_without_tr_database_the_tab_explains_itself(
    web: object, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(tank_abgleich.TR_DB_UMGEBUNG, str(tmp_path / "gibt-es-nicht.db"))
    html = web.get("/abgleich?jahr=2025").text  # type: ignore[attr-defined]
    assert "Die Datenbank von tr-monitor fehlt" in html
    assert tank_abgleich.TR_DB_UMGEBUNG in html
