"""Ablage hochgeladener Belege und die Zuordnung in der Datenbank."""

from __future__ import annotations

from pathlib import Path

import pytest

from christo.models.vehicle import Vehicle
from christo.services import document_store
from christo.services.database import Database
from christo.services.fahrtenbuch import Fahrtenbuch
from tests.conftest import make_trip

# --- Datum im Dateinamen -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "datum", "zeit"),
    [
        ("2025-01-11 1708 tanken HEM Altlandsberg.jpg", "2025-01-11", "17:08"),
        ("2024-12-27 1438 tanken Sprint Bernsee.jpg", "2024-12-27", "14:38"),
        ("IMG_20250311_093012.jpg", "2025-03-11", "09:30"),
        ("Auto-Aufbereitung am 2025-02-03.pdf", "2025-02-03", ""),
        ("20250405.pdf", "2025-04-05", ""),
    ],
)
def test_date_hint_reads_date_and_time(name: str, datum: str, zeit: str) -> None:
    hinweis = document_store.date_hint(name)
    assert hinweis is not None
    assert (hinweis.date, hinweis.time) == (datum, zeit)


@pytest.mark.parametrize("name", ["Rechnung.pdf", "dropoff-protocol.pdf", "2025-13-01 Quittung.jpg", "12345.jpg"])
def test_date_hint_finds_nothing_without_a_valid_date(name: str) -> None:
    assert document_store.date_hint(name) is None


# --- Ablage ------------------------------------------------------------------------------


def test_store_puts_the_file_below_belege_and_returns_a_relative_path(tmp_path: Path) -> None:
    pfad = document_store.store(tmp_path, "2025-01-11 tanken.jpg", b"jpeg", "tanken")
    assert Path(pfad) == Path("belege") / "tanken" / "2025-01-11 tanken.jpg"
    assert (tmp_path / pfad).read_bytes() == b"jpeg"


def test_store_never_overwrites_an_existing_file(tmp_path: Path) -> None:
    erster = document_store.store(tmp_path, "quittung.pdf", b"eins")
    zweiter = document_store.store(tmp_path, "quittung.pdf", b"zwei")
    assert erster != zweiter
    assert Path(zweiter).name == "quittung (2).pdf"
    assert (tmp_path / erster).read_bytes() == b"eins"


def test_store_strips_path_parts_from_the_browser(tmp_path: Path) -> None:
    pfad = document_store.store(tmp_path, r"C:\fakepath\..\..\boese.jpg", b"x")
    # Kein Ausbruch aus dem Ordner, nur der letzte Namensteil bleibt
    assert (tmp_path / pfad).resolve().is_relative_to((tmp_path / "belege").resolve())
    assert Path(pfad).name == "boese.jpg"


@pytest.mark.parametrize(
    ("name", "inhalt", "teil"),
    [
        ("programm.exe", b"MZ", "nur Fotos und PDF"),
        ("leer.pdf", b"", "leer"),
    ],
)
def test_store_rejects_wrong_files(tmp_path: Path, name: str, inhalt: bytes, teil: str) -> None:
    with pytest.raises(document_store.DocumentRejectedError, match=teil):
        document_store.store(tmp_path, name, inhalt)
    assert not (tmp_path / "belege").exists() or not any((tmp_path / "belege").rglob("*.*"))


def test_store_rejects_files_above_the_limit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(document_store, "MAX_SIZE_BYTES", 10)
    with pytest.raises(document_store.DocumentRejectedError, match="größer"):
        document_store.store(tmp_path, "gross.jpg", b"x" * 11)


def test_unknown_subfolder_falls_back_to_sonstiges(tmp_path: Path) -> None:
    pfad = document_store.store(tmp_path, "a.jpg", b"x", "../../windows")
    assert Path(pfad).parts[:2] == ("belege", "sonstiges")


def test_subfolder_follows_the_category() -> None:
    assert document_store.subfolder_for_category("fuel") == "tanken"
    assert document_store.subfolder_for_category("fuel_private") == "tanken"
    assert document_store.subfolder_for_category("service") == "service"
    assert document_store.subfolder_for_category("business") == "sonstiges"


# --- Datenbank ---------------------------------------------------------------------------


@pytest.fixture
def db(tmp_path: Path, vehicle: Vehicle) -> Database:
    fb = Fahrtenbuch.create(tmp_path / "fb", vehicle)
    return fb.database


def test_unassigned_documents_form_the_inbox(db: Database) -> None:
    trip_id = db.add_trip(make_trip("2024-05-02", 50))
    offen = db.add_document("belege/tanken/a.jpg")
    db.add_document("belege/tanken/b.jpg", trip_id=trip_id)
    assert [d["id"] for d in db.get_unassigned_documents()] == [offen]


def test_assign_and_release_a_document(db: Database) -> None:
    trip_id = db.add_trip(make_trip("2024-05-02", 50))
    doc = db.add_document("belege/tanken/a.jpg")

    db.assign_document(doc, trip_id=trip_id)
    beleg = db.get_document(doc)
    assert beleg is not None
    assert beleg["trip_id"] == trip_id
    assert beleg["changed_at"]
    assert db.get_unassigned_documents() == []

    db.assign_document(doc)
    assert [d["id"] for d in db.get_unassigned_documents()] == [doc]


def test_a_document_cannot_belong_to_trip_and_blocked_day(db: Database) -> None:
    trip_id = db.add_trip(make_trip("2024-05-02", 50))
    sperr_id = db.add_blacklist_entry("2024-05-20", "Urlaub")
    doc = db.add_document("belege/a.jpg")
    with pytest.raises(ValueError):
        db.assign_document(doc, trip_id=trip_id, blacklist_id=sperr_id)


def test_data_version_counts_only_foreign_writes(db: Database) -> None:
    andere = Database(db.path)
    andere.open()
    try:
        vorher = db.data_version()
        # Eigenes Schreiben zaehlt nicht - sonst laedt die TUI nach jedem Speichern doppelt
        db.add_trip(make_trip("2024-05-02", 50))
        assert db.data_version() == vorher
        andere.add_trip(make_trip("2024-05-03", 20))
        assert db.data_version() != vorher
    finally:
        andere.close()


@pytest.mark.parametrize(
    ("name", "ordner"),
    [
        ("2025-01-11 1708 tanken HEM Altlandsberg.jpg", "tanken"),
        ("2025-03-02 Werkstatt Inspektion.pdf", "service"),
        ("2025-03-04 REWE Strausberg.jpg", "einkauf"),
        ("2025-03-05 Bewirtung Kunde.pdf", "restaurant"),
        ("IMG_20250311_093012.jpg", "sonstiges"),
        # Ganze Woerter: "Sprinter" ist keine Tankstelle "Sprint"
        ("2025-03-06 Sprinter Miete.pdf", "sonstiges"),
    ],
)
def test_subfolder_for_name_uses_keywords(name: str, ordner: str) -> None:
    assert document_store.subfolder_for_name(name) == ordner


def test_auto_subfolder_sorts_by_name(tmp_path: Path) -> None:
    pfad = document_store.store(tmp_path, "2025-01-11 tanken HEM.jpg", b"x", document_store.AUTO_SUBFOLDER)
    assert Path(pfad).parts[:2] == ("belege", "tanken")


def test_unregistered_finds_files_nobody_entered(tmp_path: Path) -> None:
    (tmp_path / "belege" / "tanken").mkdir(parents=True)
    (tmp_path / "belege" / "tanken" / "bekannt.jpg").write_bytes(b"x")
    (tmp_path / "belege" / "tanken" / "neu.JPG").write_bytes(b"x")
    (tmp_path / "belege" / "liesmich.txt").write_bytes(b"x")
    # Bekannt mit Windows-Trennern, wie die TUI sie speichert - zaehlt trotzdem als bekannt
    neu = document_store.unregistered(tmp_path, [r"belege\tanken\bekannt.jpg"])
    assert [Path(p).name for p in neu] == ["neu.JPG"]


def test_unregistered_without_folder_is_empty(tmp_path: Path) -> None:
    assert document_store.unregistered(tmp_path, []) == []


@pytest.mark.parametrize(
    ("pfad", "erwartet"),
    [
        (
            r"belege\tanken\2025-07-31 1413 tanken Musterstation Beispielort.pdf",
            ("2025-07-31", "14:13", "Tanken: Musterstation Beispielort"),
        ),
        (
            "belege/restaurant/2025-05-03 1846 restaurant Restaurant Athos Strausberg.pdf",
            ("2025-05-03", "18:46", "Restaurant: Athos Strausberg"),
        ),
        ("belege/sonstiges/2025-02-18 sonstiges FINN 667,00.pdf", ("2025-02-18", "", "Sonstiges: FINN 667,00")),
        (r"belege\kilometer\2024-12-28 15.29.54.jpg", ("2024-12-28", "15:29", "Kilometerstand")),
        ("belege/sonstiges/Konfiguration und Gesamtpreis.pdf", ("", "", "Sonstiges: Konfiguration und Gesamtpreis")),
        ("irgendwo/2025-01-11 1708 HEM.jpg", ("2025-01-11", "17:08", "HEM")),
    ],
)
def test_the_file_name_tells_date_time_and_subject(pfad: str, erwartet: tuple[str, str, str]) -> None:
    info = document_store.inbox_info(pfad)
    assert (info.date, info.time, info.label) == erwartet
