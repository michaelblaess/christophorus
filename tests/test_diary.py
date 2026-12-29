"""Das Tagebuch: Notizen je Tag, die spaeter zu Fahrten werden."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

pytest.importorskip("fasthtml")

from starlette.testclient import TestClient  # noqa: E402

from christo.models.vehicle import Vehicle  # noqa: E402
from christo.services.database import Database  # noqa: E402
from christo.services.fahrtenbuch import Fahrtenbuch  # noqa: E402
from christo.web.app import create_app  # noqa: E402
from christo.web.workspace import prepare  # noqa: E402
from tests.conftest import make_trip  # noqa: E402


@pytest.fixture
def client(tmp_path: Path, vehicle: Vehicle) -> Iterator[TestClient]:
    quelle = tmp_path / "Kompaktkombi"
    quelle.mkdir()
    fb = Fahrtenbuch.create(quelle, vehicle)
    fb.database.add_trip(make_trip("2024-05-02", 50, destination="Kunde Nord", purpose="Projektbesprechung"))
    fb.close()
    kopie = prepare(quelle)
    with TestClient(create_app(kopie), base_url="http://127.0.0.1:5056") as client:
        client.kopie = kopie.path  # type: ignore[attr-defined]
        yield client


def _notizen(client: TestClient) -> list[dict[str, object]]:
    daten = json.loads(client.get("/api/tagebuch").text)
    assert isinstance(daten, list)
    return daten


def _db(client: TestClient) -> Database:
    db = Database(client.kopie)  # type: ignore[attr-defined]
    db.open()
    return db


def _fahrt(notiz: object) -> dict[str, str]:
    return {
        "datum": "03.05.2024",
        "abfahrt": "09:00",
        "ankunft": "10:00",
        "ziel": "Baumarkt",
        "zweck": "Einkauf",
        "kategorie": "private",
        "km_privat": "12",
        "notiz": str(notiz),
    }


# --- Datenbank -------------------------------------------------------------------------


def test_note_does_not_touch_the_logbook(database: Database) -> None:
    database.add_trip(make_trip("2024-05-02", 50))
    vorher = database.get_all_trips_ordered()
    database.add_diary_entry("2024-05-03", "Beim Kunden", odometer=99999)
    assert database.get_all_trips_ordered() == vorher


def test_deleting_the_last_trip_reopens_the_note(database: Database) -> None:
    notiz = database.add_diary_entry("2024-05-03", "Zwei Wege")
    erste = database.add_trip(make_trip("2024-05-03", 10))
    zweite = database.add_trip(make_trip("2024-05-03", 20))
    database.link_diary_trip(notiz, erste)
    database.link_diary_trip(notiz, zweite)
    assert database.count_open_diary_entries() == 0

    database.delete_trip(erste)
    assert database.count_open_diary_entries() == 0
    assert [t.id for t in database.get_diary_trips(notiz)] == [zweite]

    database.delete_trip(zweite)
    assert database.count_open_diary_entries() == 1


def test_deleting_an_unrelated_trip_leaves_finished_notes_alone(database: Database) -> None:
    database.add_diary_entry("2024-05-03", "Zu Hause geblieben", done=True)
    fahrt = database.add_trip(make_trip("2024-05-03", 10))
    database.delete_trip(fahrt)
    assert database.count_open_diary_entries() == 0


def test_deleting_a_note_keeps_its_trips(database: Database) -> None:
    notiz = database.add_diary_entry("2024-05-03", "Einkauf")
    fahrt = database.add_trip(make_trip("2024-05-03", 10))
    database.link_diary_trip(notiz, fahrt)
    database.delete_diary_entry(notiz)
    assert database.get_diary_entries() == []
    assert database.get_trip_by_id(fahrt) is not None


def test_links_survive_reopening(tmp_path: Path) -> None:
    db = Database(tmp_path)
    db.open()
    notiz = db.add_diary_entry("2024-05-03", "Einkauf")
    db.link_diary_trip(notiz, db.add_trip(make_trip("2024-05-03", 10)))
    db.close()
    db.open()
    assert len(db.get_diary_trips(notiz)) == 1
    db.close()


# --- Weboberflaeche --------------------------------------------------------------------


def test_note_can_be_created_changed_and_deleted(client: TestClient) -> None:
    angelegt = client.post("/tagebuch/neu", data={"datum": "03.05.2024", "text": "Baumarkt", "km_stand": "1.250"})
    assert angelegt.headers.get("HX-Trigger") == "datenGeaendert"
    (zeile,) = _notizen(client)
    assert (zeile["datum"], zeile["text"], zeile["km"], zeile["status"]) == ("03.05.2024", "Baumarkt", "1.250", "offen")

    adresse = f"/tagebuch/{zeile['id']}"
    assert "Baumarkt" in client.get(f"{adresse}/bearbeiten").text
    client.post(adresse, data={"datum": "04.05.2024", "text": "Gartenmarkt", "erledigt": "1"})
    (zeile,) = _notizen(client)
    assert (zeile["datum"], zeile["text"], zeile["km"], zeile["status"]) == (
        "04.05.2024",
        "Gartenmarkt",
        "",
        "erledigt",
    )

    client.post(f"{adresse}/loeschen")
    assert _notizen(client) == []


@pytest.mark.parametrize(
    ("daten", "meldung"),
    [
        ({"datum": "2024-05-03", "text": "x"}, "Datum bitte als"),
        ({"datum": "03.05.2024", "text": " "}, "Bitte eine Notiz oder einen Tachostand"),
        ({"datum": "03.05.2024", "text": "x", "km_stand": "viel"}, "nur Ziffern"),
        ({"datum": "03.05.2024", "text": "x", "km_stand": "0"}, "ganzen Tachostand"),
    ],
)
def test_invalid_note_is_rejected(client: TestClient, daten: dict[str, str], meldung: str) -> None:
    antwort = client.post("/tagebuch/neu", data=daten)
    assert "HX-Trigger" not in antwort.headers
    assert meldung in antwort.text
    assert _notizen(client) == []


def test_note_becomes_a_trip(client: TestClient) -> None:
    dialog = client.post("/tagebuch/neu", data={"datum": "03.05.2024", "text": "Dübel geholt", "weiter": "fahrt"})
    assert dialog.headers.get("HX-Trigger") == "notizGeaendert"
    assert "Dübel geholt" in dialog.text
    assert 'value="03.05.2024"' in dialog.text
    treffer = re.search(r'name="notiz"[^>]*value="(\d+)"|value="(\d+)"[^>]*name="notiz"', dialog.text)
    assert treffer is not None
    notiz = treffer.group(1) or treffer.group(2)

    # Ein Fehler im Fahrtformular darf die Verknuepfung nicht verlieren
    fehler = client.post("/fahrten/neu", data={**_fahrt(notiz), "datum": "kaputt"})
    assert "Dübel geholt" in fehler.text
    assert _notizen(client)[0]["status"] == "offen"

    gespeichert = client.post("/fahrten/neu", data=_fahrt(notiz))
    assert gespeichert.headers.get("HX-Trigger") == "datenGeaendert"
    (zeile,) = _notizen(client)
    assert (zeile["status"], zeile["fahrten"]) == ("erledigt", 1)
    assert "Einkauf" in client.get(f"/tagebuch/{notiz}/bearbeiten").text


def test_calendar_and_tab_show_open_notes(client: TestClient) -> None:
    adresse = "/kalender?jahr=2024&monat=5"
    assert "kalendertag-notiz" not in client.get(adresse).text
    client.post("/tagebuch/neu", data={"datum": "03.05.2024", "text": "Baumarkt"})
    html = client.get(adresse).text
    assert "Notiz: Baumarkt" in html
    assert "Offene Notizen" in html
    assert "kalendertag-notiz" not in client.get("/kalender?jahr=2024&monat=6").text


def test_note_text_is_escaped(client: TestClient) -> None:
    client.post("/tagebuch/neu", data={"datum": "03.05.2024", "text": '"><script>alert(1)</script>'})
    notiz = _notizen(client)[0]["id"]
    for adresse in ("/kalender?jahr=2024&monat=5", f"/tagebuch/{notiz}/bearbeiten"):
        assert "<script>alert(1)" not in client.get(adresse).text


@pytest.mark.parametrize("fmt", ["json", "md"])
def test_notes_stay_out_of_the_export(client: TestClient, fmt: str) -> None:
    client.post("/tagebuch/neu", data={"datum": "03.05.2024", "text": "Geheimnotiz"})
    export = client.get(f"/export?jahr=2024&monat=5&format={fmt}")
    assert "Projektbesprechung" in export.text
    assert "Geheimnotiz" not in export.text
