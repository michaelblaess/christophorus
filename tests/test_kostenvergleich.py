"""Kostenvergleich Fahrtenbuch gegen 1-%-Regelung, Reiter Auswertungen, Kosten am Beleg."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from christo.models.trip import Trip
from christo.models.vehicle import Vehicle
from christo.services.database import Database
from christo.services.fahrtenbuch import Fahrtenbuch
from christo.services.kostenvergleich import COST_LEASE, COST_NONE, berechne, effective_cost_type


def _fahrt(datum: str, geschaeftlich: int, privat: int) -> Trip:
    return Trip(
        date=datum,
        destination="Ziel",
        purpose="Zweck",
        category="business" if geschaeftlich else "private",
        km_start=0,
        km_end=0,
        km_business=geschaeftlich,
        km_private=privat,
    )


@pytest.fixture
def db(tmp_path: Path) -> Database:
    fb = Fahrtenbuch.create(
        tmp_path / "fb",
        Vehicle(name="Mazda", start_date="2024-12-18", end_date="2025-12-22", list_price=48122.50),
    )
    db = fb.database
    db.add_trip(_fahrt("2025-01-07", 800, 0))
    db.add_trip(_fahrt("2025-01-09", 0, 200))
    leasing = db.add_document("belege/sonstiges/2025-02-18 sonstiges FINN 667,00.pdf")
    db.set_document_cost(leasing, 667.0, COST_LEASE)
    tanken = db.add_document("belege/tanken/2025-01-11 1708 tanken HEM.jpg")
    db.set_document_receipt(tanken, 41.33, 1.699, 70.22)
    # Ohne Betrag: zaehlt nicht, wird gemeldet
    db.add_document("belege/service/2025-03-01 service Werkstatt.pdf")
    # Anderes Jahr und "keine Kfz-Kosten" zaehlen nicht
    alt = db.add_document("belege/sonstiges/2024-12-18 sonstiges FINN 1200,00.pdf")
    db.set_document_cost(alt, 1200.0, COST_LEASE)
    post = db.add_document("belege/sonstiges/2025-04-01 Post.pdf")
    db.set_document_cost(post, 5.0, COST_NONE)
    return db


def test_costs_come_from_the_receipts_of_the_year(db: Database) -> None:
    kv = berechne(db, 2025)
    assert kv.kosten == {"fuel": 70.22, "lease": 667.0}
    assert kv.kosten_gesamt == 737.22
    assert (kv.belege_mit_betrag, kv.belege_ohne_betrag) == (2, 1)


def test_both_methods_and_the_break_even(db: Database) -> None:
    kv = berechne(db, 2025)
    assert kv.privatanteil == 0.2
    assert kv.fahrtenbuch_entnahme == 147.44
    # 48.100 x 1 % x 12 Monate = 5.772, gedeckelt auf die Kosten
    assert kv.listenpreis_abgerundet == 48100
    assert kv.nutzungsmonate == 12
    assert kv.pauschal_ungedeckelt == 5772.0
    assert kv.gedeckelt and kv.pauschal_entnahme == 737.22
    assert kv.unterschied == 589.78
    assert kv.gleichstand_privatanteil == 1.0
    assert kv.ueber_haelfte_betrieblich
    assert kv.monate_mit_fahrten == (1,)


def test_a_contract_starting_in_december_counts_one_month(db: Database) -> None:
    assert berechne(db, 2024).nutzungsmonate == 1
    assert berechne(db, 2026).nutzungsmonate == 0


def test_folder_gives_the_default_cost_type() -> None:
    assert effective_cost_type({"path": r"belege\tanken\a.jpg"}) == "fuel"
    assert effective_cost_type({"path": "belege/service/a.pdf"}) == "service"
    assert effective_cost_type({"path": "belege/sonstiges/a.pdf"}) is None
    assert effective_cost_type({"path": "belege/sonstiges/a.pdf", "cost_type": "lease"}) == "lease"


def test_list_price_survives_a_reopen(tmp_path: Path) -> None:
    ordner = tmp_path / "fb"
    Fahrtenbuch.create(ordner, Vehicle(name="Puma", list_price=31990.0)).close()
    fb = Fahrtenbuch.open(ordner)
    assert fb.database.get_vehicle().list_price == 31990.0
    fb.close()


def test_the_tab_and_the_cost_form(tmp_path: Path) -> None:
    pytest.importorskip("fasthtml")
    from starlette.testclient import TestClient

    from christo.i18n import load_locale
    from christo.web.app import create_app
    from christo.web.workspace import direct

    load_locale("de")
    ordner = tmp_path / "fb"
    fb = Fahrtenbuch.create(ordner, Vehicle(name="Mazda", start_date="2025-01-01", end_date="2025-12-31"))
    fb.database.add_trip(_fahrt("2025-01-07", 800, 200))
    (ordner / "belege" / "sonstiges").mkdir(parents=True)
    (ordner / "belege" / "sonstiges" / "2025-02-18 sonstiges FINN 667,00.pdf").write_bytes(b"%PDF")
    doc = fb.database.add_document("belege/sonstiges/2025-02-18 sonstiges FINN 667,00.pdf")
    fb.close()
    hx = {"HX-Request": "true"}
    with TestClient(create_app(direct(ordner)), base_url="http://127.0.0.1:5056") as client:
        assert "Auswertungen</a>" in client.get("/belege").text
        vorher = client.get("/auswertungen?jahr=2025").text
        assert "Fahrtenbuch gegen 1-%-Regelung 2025" in vorher
        assert "Der Bruttolistenpreis fehlt" in vorher
        antwort = client.post(f"/belege/{doc}/kosten", data={"betrag": "1.667,00", "kostenart": "lease"}, headers=hx)
        assert 'value="1.667,00"' in antwort.text
        falsch = client.post(f"/belege/{doc}/kosten", data={"betrag": "abc", "kostenart": "lease"}, headers=hx)
        assert "Bitte einen Betrag" in falsch.text
        nachher = client.get("/auswertungen?jahr=2025").text
        assert "1.667,00 €" in nachher and "Leasing und Abo" in nachher
        # 20 % privat von 1.667,00
        assert "333,40 €" in nachher
        belege = json.loads(client.get("/api/belege").text)
        assert belege[0]["datei"].endswith(".pdf")
