"""Web-Oberflaeche direkt auf dem Fahrtenbuch: Belege hochladen, zuordnen, Abgleich mit der TUI."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

pytest.importorskip("fasthtml")

from starlette.testclient import TestClient  # noqa: E402

from christo.models.vehicle import Vehicle  # noqa: E402
from christo.services.database import Database  # noqa: E402
from christo.services.fahrtenbuch import Fahrtenbuch  # noqa: E402
from christo.web.app import create_app  # noqa: E402
from christo.web.workspace import direct, workspace_root  # noqa: E402
from tests.conftest import make_trip  # noqa: E402

GEAENDERT = "datenGeaendert"
BELEGE_GEAENDERT = "belegeGeaendert"


@pytest.fixture
def quelle(tmp_path: Path, vehicle: Vehicle) -> Path:
    pfad = tmp_path / "Kompaktkombi"
    pfad.mkdir()
    fb = Fahrtenbuch.create(pfad, vehicle)
    fb.database.add_trip(make_trip("2025-01-11", 36, business=False, destination="Tankstelle", purpose="Tanken"))
    fb.database.add_trip(make_trip("2025-01-18", 50, destination="Kunde Nord", purpose="Projektbesprechung"))
    fb.close()
    return pfad


@pytest.fixture
def client(quelle: Path) -> Iterator[TestClient]:
    with TestClient(create_app(direct(quelle)), base_url="http://127.0.0.1:5056") as client:
        yield client


def _db(quelle: Path) -> Database:
    db = Database(quelle)
    db.open()
    return db


def _hochladen(client: TestClient, *dateien: tuple[str, bytes], ordner: str = "tanken") -> str:
    antwort = client.post(
        "/belege/hochladen",
        data={"ordner": ordner},
        files=[("dateien", (name, inhalt, "application/octet-stream")) for name, inhalt in dateien],
    )
    assert antwort.status_code == 200
    assert BELEGE_GEAENDERT in antwort.headers.get("HX-Trigger", "")
    return antwort.text


# --- Direktzugriff -----------------------------------------------------------------------


def test_direct_mode_writes_into_the_logbook_itself(client: TestClient, quelle: Path) -> None:
    db = _db(quelle)
    try:
        trip_id = db.get_trips_for_month(2025, 1)[1].id
    finally:
        db.close()
    antwort = client.post(
        f"/fahrten/{trip_id}",
        data={
            "datum": "18.01.2025",
            "kategorie": "business",
            "km_anfang": "10.036",
            "km_geschaeftlich": "50",
            "zweck": "Abnahme",
        },
    )
    assert GEAENDERT in antwort.headers.get("HX-Trigger", "")
    db = _db(quelle)
    try:
        assert db.get_trip_by_id(trip_id).purpose == "Abnahme"  # type: ignore[union-attr]
    finally:
        db.close()
    # Gegenprobe: es entsteht keine Arbeitskopie
    assert not (workspace_root() / quelle.name).exists()


def test_header_says_live_instead_of_copy(client: TestClient) -> None:
    seite = client.get("/fahrten?jahr=2025&monat=1").text
    assert ">live<" in seite
    assert "Kopie vom" not in seite


def test_info_names_the_logbook(client: TestClient, quelle: Path) -> None:
    daten = json.loads(client.get("/api/info").text)
    assert Path(daten["quelle"]) == quelle.resolve()
    assert daten["kopie"] is False


def test_status_changes_when_another_connection_writes(client: TestClient, quelle: Path) -> None:
    vorher = json.loads(client.get("/api/stand").text)["stand"]
    assert json.loads(client.get("/api/stand").text)["stand"] == vorher
    tui = _db(quelle)
    try:
        tui.add_trip(make_trip("2025-01-25", 20))
    finally:
        tui.close()
    assert json.loads(client.get("/api/stand").text)["stand"] != vorher


# --- Hochladen ---------------------------------------------------------------------------


def test_upload_lands_in_the_inbox_and_on_disk(client: TestClient, quelle: Path) -> None:
    html = _hochladen(client, ("2025-01-11 1708 tanken HEM.jpg", b"jpeg"), ("2025-02-03 Werkstatt.pdf", b"%PDF"))
    assert "2 Belege abgelegt" in html
    assert "Belegeingang (2)" in html
    assert (quelle / "belege" / "tanken" / "2025-01-11 1708 tanken HEM.jpg").read_bytes() == b"jpeg"
    zeilen = json.loads(client.get("/api/belege").text)
    assert {z["art"] for z in zeilen} == {"offen"}


def test_upload_rejects_other_files_and_keeps_the_rest(client: TestClient, quelle: Path) -> None:
    html = _hochladen(client, ("virus.exe", b"MZ"), ("quittung.jpg", b"jpeg"))
    assert "1 Beleg abgelegt" in html
    assert "virus.exe" in html
    assert not list(quelle.rglob("virus.exe"))


def test_receipts_page_shows_the_inbox(client: TestClient) -> None:
    _hochladen(client, ("2025-01-11 tanken.jpg", b"jpeg"))
    seite = client.get("/belege").text
    assert 'id="eingang"' in seite
    assert "2025-01-11 tanken.jpg" in seite


def test_receipt_file_can_be_viewed_inline(client: TestClient) -> None:
    _hochladen(client, ("bild.jpg", b"jpeg"))
    doc_id = json.loads(client.get("/api/belege").text)[0]["id"]
    assert client.get(f"/belege/{doc_id}/datei?ansehen=1").headers["content-disposition"].startswith("inline")
    assert client.get(f"/belege/{doc_id}/datei").headers["content-disposition"].startswith("attachment")


# --- Zuordnen ----------------------------------------------------------------------------


def _offene_id(client: TestClient) -> int:
    return int(next(z["id"] for z in json.loads(client.get("/api/belege").text) if z["art"] == "offen"))


def test_assign_dialog_offers_trips_of_the_receipt_day_first(client: TestClient) -> None:
    _hochladen(client, ("2025-01-11 1708 tanken.jpg", b"jpeg"))
    html = client.get(f"/belege/{_offene_id(client)}/zuordnen").text
    assert "Am 11.01.2025" in html
    assert html.index("Tanken") < html.index("Projektbesprechung")


def test_assigning_moves_the_receipt_to_the_trip(client: TestClient, quelle: Path) -> None:
    _hochladen(client, ("2025-01-11 1708 tanken.jpg", b"jpeg"))
    doc_id = _offene_id(client)
    db = _db(quelle)
    try:
        trip_id = db.get_trips_for_month(2025, 1)[0].id
    finally:
        db.close()
    antwort = client.post(f"/belege/{doc_id}/zuordnen?fahrt={trip_id}")
    # Nur dieses Ereignis laedt auch die Zaehler "Offen" und "Zugeordnet" neu
    assert antwort.headers.get("HX-Trigger") == "belegeGeaendert"
    assert "Belegeingang (" not in client.get("/belege/eingang").text
    assert "2025-01-11 1708 tanken.jpg" in client.get(f"/fahrten/{trip_id}/bearbeiten").text


def test_new_trip_from_receipt_is_prefilled_and_takes_the_receipt(client: TestClient, quelle: Path) -> None:
    _hochladen(client, ("2025-01-25 1637 tanken HEM.jpg", b"jpeg"), ordner="tanken")
    doc_id = _offene_id(client)
    dialog = client.get(f"/fahrten/neu?beleg={doc_id}").text
    assert 'value="25.01.2025"' in dialog
    assert 'value="16:37"' in dialog
    assert 'value="fuel" selected' in dialog
    assert f'name="beleg" value="{doc_id}"' in dialog

    antwort = client.post(
        "/fahrten/neu?jahr=2025&monat=1",
        data={
            "datum": "25.01.2025",
            "abfahrt": "16:37",
            "kategorie": "fuel",
            "km_anfang": "10.086",
            "km_geschaeftlich": "12",
            "beleg": str(doc_id),
        },
    )
    assert GEAENDERT in antwort.headers.get("HX-Trigger", ""), antwort.text
    db = _db(quelle)
    try:
        beleg = db.get_document(doc_id)
        assert beleg is not None and beleg["trip_id"]
        assert db.get_trip_by_id(int(beleg["trip_id"])).date == "2025-01-25"  # type: ignore[union-attr]
    finally:
        db.close()


def test_release_from_trip_puts_the_receipt_back(client: TestClient, quelle: Path) -> None:
    db = _db(quelle)
    try:
        trip_id = db.get_trips_for_month(2025, 1)[0].id
    finally:
        db.close()
    antwort = client.post(
        f"/fahrten/{trip_id}/belege",
        files=[("dateien", ("2025-01-11 quittung.jpg", b"jpeg", "image/jpeg"))],
    )
    assert "1 Beleg abgelegt" in antwort.text
    # Die Fahrt ist "Tanken", der Beleg landet darum im Ordner der Kategorie
    assert list((quelle / "belege").rglob("2025-01-11 quittung.jpg"))
    doc_id = int(json.loads(client.get("/api/belege").text)[0]["id"])
    client.post(f"/belege/{doc_id}/loesen?fahrt={trip_id}")
    assert _offene_id(client) == doc_id


def test_removing_from_the_inbox_keeps_the_file(client: TestClient, quelle: Path) -> None:
    _hochladen(client, ("weg.jpg", b"jpeg"))
    doc_id = _offene_id(client)
    client.post(f"/belege/{doc_id}/entfernen")
    assert json.loads(client.get("/api/belege").text) == []
    # Dateien in der Dropbox werden nie geloescht, nur die Verknuepfung
    assert (quelle / "belege" / "tanken" / "weg.jpg").exists()


def test_assigned_receipts_cannot_be_removed_from_the_inbox_route(client: TestClient, quelle: Path) -> None:
    _hochladen(client, ("fest.jpg", b"jpeg"))
    doc_id = _offene_id(client)
    db = _db(quelle)
    try:
        db.assign_document(doc_id, trip_id=db.get_trips_for_month(2025, 1)[0].id)
    finally:
        db.close()
    client.post(f"/belege/{doc_id}/entfernen")
    assert len(json.loads(client.get("/api/belege").text)) == 1


def test_files_copied_by_hand_can_be_pulled_into_the_inbox(client: TestClient, quelle: Path) -> None:
    ordner = quelle / "belege" / "einkauf"
    ordner.mkdir(parents=True)
    (ordner / "2025-01-04 REWE.jpg").write_bytes(b"jpeg")
    seite = client.get("/belege").text
    assert "liegt eine Datei, die noch nicht erfasst ist" in seite
    html = client.post("/belege/einlesen").text
    assert "1 Beleg abgelegt" in html
    assert "2025-01-04 REWE.jpg" in html
    # Ein zweites Einlesen legt nichts doppelt an
    client.post("/belege/einlesen")
    assert len(json.loads(client.get("/api/belege").text)) == 1


def test_tab_shows_the_inbox_count(client: TestClient) -> None:
    assert 'class="reiter-zahl"' not in client.get("/fahrten?jahr=2025&monat=1").text
    _hochladen(client, ("a.jpg", b"jpeg"), ("b.jpg", b"jpeg"))
    assert (
        '<span class="reiter-zahl" title="Belege im Eingang">2</span>' in client.get("/fahrten?jahr=2025&monat=1").text
    )


def test_the_inbox_is_a_list_with_a_preview_of_the_chosen_receipt(client: TestClient) -> None:
    _hochladen(
        client,
        ("2025-01-11 1708 tanken HEM.jpg", b"jpeg"),
        ("2025-01-12 0900 einkauf REWE.pdf", b"%PDF"),
        ordner="auto",
    )
    seite = client.get("/belege").text
    assert 'class="eingang-geteilt"' in seite
    assert seite.count('class="eingang-zeile') == 2
    assert seite.count('class="eingang-zeile aktiv"') == 1
    assert 'data-filter="tanken"' in seite and 'data-filter="einkauf"' in seite
    assert 'id="beleg-detail"' in seite
    zeilen = json.loads(client.get("/api/belege").text)
    pdf = next(z for z in zeilen if str(z["datei"]).endswith(".pdf"))
    detail = client.get(f"/belege/{pdf['id']}/detail", headers={"HX-Request": "true"}).text
    assert detail.startswith('<div id="beleg-detail" class="eingang-detail">')
    assert "<embed" in detail and "application/pdf" in detail
    assert f"/belege/{pdf['id']}/zuordnen" in detail


def test_fahrzeugbeleg_verlaesst_den_eingang_und_steht_bei_zugeordnet(client: TestClient, quelle: Path) -> None:
    _hochladen(client, ("2025-02-18 sonstiges FINN 667,00.pdf", b"pdf"), ordner="sonstiges")
    doc_id = _offene_id(client)
    antwort = client.post(f"/belege/{doc_id}/fahrzeug")
    assert BELEGE_GEAENDERT in antwort.headers.get("HX-Trigger", "")

    db = _db(quelle)
    try:
        assert db.get_unassigned_documents() == []
    finally:
        db.close()
    zugeordnet = json.loads(client.get("/api/belege?teil=zugeordnet").text)
    assert [(z["art"], z["datum"]) for z in zugeordnet] == [("Fahrzeug", "18.02.2025")]
    assert "Zugeordnet (1)" in client.get("/belege").text


def test_zuordnen_an_eine_fahrt_hebt_die_fahrzeugzuordnung_auf(client: TestClient, quelle: Path) -> None:
    _hochladen(client, ("2025-01-11 1708 tanken.jpg", b"jpeg"))
    doc_id = _offene_id(client)
    db = _db(quelle)
    try:
        db.assign_document_to_vehicle(doc_id)
        trip_id = db.get_trips_for_month(2025, 1)[0].id
        db.assign_document(doc_id, trip_id=trip_id)
        beleg = next(d for d in db.get_all_documents() if d["id"] == doc_id)
    finally:
        db.close()
    assert beleg["vehicle"] == 0
    assert beleg["trip_id"] == trip_id
