"""Liter, Literpreis und Betrag am Tankbeleg, mit Gegenkontrolle."""

from __future__ import annotations

from pathlib import Path

import pytest

from christo.i18n import load_locale
from christo.models.trip import Trip
from christo.models.vehicle import Vehicle
from christo.services.database import Database
from christo.services.fahrtenbuch import Fahrtenbuch
from christo.services.formatting import format_receipt
from christo.services.plausibility import CAT_RECEIPT_FUEL, check_receipt_fuel


@pytest.fixture
def db(tmp_path: Path) -> Database:
    load_locale("de")
    fb = Fahrtenbuch.create(tmp_path / "fb", Vehicle(name="Test", start_km=1000, end_km=5000))
    return fb.database


def _tankfahrt(db: Database, liter: float) -> int:
    return db.add_trip(
        Trip(
            date="2025-07-31",
            time_from="14:00",
            time_to="14:30",
            destination="Tankstelle M. Musterstation",
            purpose="Tanken",
            category="fuel_private",
            km_start=1000,
            km_end=1010,
            km_private=10,
            fuel_liters=liter,
        )
    )


def test_a_receipt_keeps_liters_price_and_amount(db: Database) -> None:
    doc = db.add_document("belege/tanken/2025-07-31 1413 tanken Musterstation.pdf")
    db.set_document_receipt(doc, 41.33, 1.699, 70.22)
    gespeichert = db.get_document(doc)
    assert gespeichert is not None
    assert (gespeichert["fuel_liters"], gespeichert["price_per_liter"], gespeichert["amount"]) == (41.33, 1.699, 70.22)
    assert gespeichert["changed_at"]
    with pytest.raises(ValueError):
        db.set_document_receipt(9999, 1.0, 1.0, 1.0)


def test_an_old_database_gets_the_new_columns(tmp_path: Path) -> None:
    import sqlite3

    ordner = tmp_path / "alt"
    Fahrtenbuch.create(ordner, Vehicle(name="Alt")).close()
    verbindung = sqlite3.connect(ordner / "christo.db")
    spalten = {r[1] for r in verbindung.execute("PRAGMA table_info(documents)")}
    verbindung.close()
    assert {"fuel_liters", "price_per_liter", "amount"} <= spalten


def test_matching_trip_and_receipt_give_no_warning(db: Database) -> None:
    fahrt = _tankfahrt(db, 41.33)
    doc = db.add_document("belege/tanken/a.pdf", trip_id=fahrt)
    db.set_document_receipt(doc, 41.33, 1.699, 70.22)
    assert check_receipt_fuel(db) == []


def test_different_liters_on_trip_and_receipt_are_reported(db: Database) -> None:
    fahrt = _tankfahrt(db, 40.0)
    doc = db.add_document("belege/tanken/a.pdf", trip_id=fahrt)
    db.set_document_receipt(doc, 41.33, 1.699, 70.22)
    befunde = check_receipt_fuel(db)
    assert [b.category for b in befunde] == [CAT_RECEIPT_FUEL]
    assert "40,00 l" in befunde[0].message and "41,33 l" in befunde[0].message
    assert befunde[0].trip_id == fahrt


def test_a_receipt_that_does_not_add_up_is_reported(db: Database) -> None:
    # 41,38 statt 41,33 abgelesen: 41,38 x 1,699 = 70,30, auf dem Bon 70,22
    doc = db.add_document("belege/tanken/a.pdf")
    db.set_document_receipt(doc, 41.38, 1.699, 70.22)
    befunde = check_receipt_fuel(db)
    assert len(befunde) == 1 and "70,30" in befunde[0].message


def test_one_cent_rounding_is_fine(db: Database) -> None:
    # 42,01 x 1,679 = 70,5348, der Bon sagt 70,53
    doc = db.add_document("belege/tanken/a.pdf")
    db.set_document_receipt(doc, 42.01, 1.679, 70.53)
    assert check_receipt_fuel(db) == []


def test_the_short_form_of_a_receipt() -> None:
    assert format_receipt(41.33, 1.699, 70.22) == "41,33 l x 1,699 EUR = 70,22 EUR"
    assert format_receipt(41.91, None, 71.21) == "41,91 l = 71,21 EUR"
    assert format_receipt(None, 1.699, 70.22) == ""


def test_a_new_trip_from_a_receipt_takes_its_liters(tmp_path: Path) -> None:
    pytest.importorskip("fasthtml")
    from starlette.testclient import TestClient

    from christo.web.app import create_app
    from christo.web.workspace import direct

    load_locale("de")
    ordner = tmp_path / "fb"
    fb = Fahrtenbuch.create(ordner, Vehicle(name="Test", start_km=1000, end_km=5000))
    (ordner / "belege" / "tanken").mkdir(parents=True)
    (ordner / "belege" / "tanken" / "2025-07-31 1413 tanken Musterstation.pdf").write_bytes(b"%PDF")
    doc = fb.database.add_document("belege/tanken/2025-07-31 1413 tanken Musterstation.pdf")
    fb.database.set_document_receipt(doc, 41.33, 1.699, 70.22)
    fb.close()
    with TestClient(create_app(direct(ordner)), base_url="http://127.0.0.1:5056") as client:
        html = client.get(f"/fahrten/neu?beleg={doc}", headers={"HX-Request": "true"}).text
        belege = client.get("/api/belege").json()
    assert 'value="41,33"' in html
    assert 'value="31.07.2025"' in html
    assert belege[0]["bemerkung"] == "41,33 l x 1,699 € = 70,22 €"
