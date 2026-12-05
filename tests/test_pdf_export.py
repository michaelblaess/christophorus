"""Der PDF-Export: gueltige Datei, Seitenumbruch, Rueckfall ohne Unicode-Schrift."""

from __future__ import annotations

import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

from christo.models.export_format import PDF
from christo.models.export_job import ExportJob
from christo.models.trip import Trip
from christo.services import pdf_export
from christo.services.exporters import write_export
from tests.test_export_formats import beispiel_jahr, beispiel_monat

STEMPEL = datetime(2026, 10, 24, 21, 30)


def _seiten(inhalt: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page[^s]", inhalt))


def _text(pfad: Path) -> str | None:
    """Text per pdftotext, None wenn das Werkzeug fehlt."""
    werkzeug = shutil.which("pdftotext")
    if werkzeug is None:
        return None
    return subprocess.run(
        [werkzeug, "-enc", "UTF-8", "-layout", str(pfad), "-"], capture_output=True, check=True
    ).stdout.decode("utf-8")


def test_a_month_becomes_a_one_page_pdf(tmp_path: Path) -> None:
    ziel = tmp_path / "monat.pdf"
    write_export(PDF, beispiel_monat(), ziel)
    inhalt = ziel.read_bytes()
    assert inhalt.startswith(b"%PDF-")
    assert _seiten(inhalt) == 1
    text = _text(ziel)
    if text is not None:
        assert "Gesamt" in text
        assert "km gesch." in text


def test_umlauts_survive_with_a_unicode_font(tmp_path: Path) -> None:
    if not any(r.is_file() and f.is_file() for r, f in pdf_export.FONT_CANDIDATES):
        pytest.skip("keine Unicode-Schrift auf diesem Rechner")
    job = ExportJob(
        trips=[
            Trip(
                date="2025-07-31",
                time_from="14:00",
                time_to="15:00",
                destination="Bäckerei Müller, Straße 1",
                purpose="Besprechung für Kunden, Parken 5 €",
                category="business",
                km_start=1000,
                km_end=1020,
                km_business=20,
            )
        ],
        title="Fahrtenbuch Größentest",
        subtitle="Juli 2025",
        year=2025,
        month=7,
    )
    ziel = tmp_path / "umlaute.pdf"
    pdf_export.export_pdf(job, ziel, STEMPEL)
    text = _text(ziel)
    if text is None:
        pytest.skip("pdftotext fehlt")
    assert "Bäckerei Müller, Straße 1" in text
    assert "Parken 5 €" in text
    assert "Fahrtenbuch Größentest" in text
    assert "Erstellt am 24.10.2026 21:30" in text


def test_without_a_unicode_font_the_export_still_works(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pdf_export, "FONT_CANDIDATES", ())
    job = beispiel_monat()
    job = ExportJob(**{**job.__dict__, "title": "Fahrtenbuch Ärger € ✓"})
    ziel = tmp_path / "helvetica.pdf"
    pdf_export.export_pdf(job, ziel, STEMPEL)
    assert ziel.read_bytes().startswith(b"%PDF-")


def test_a_long_year_breaks_onto_more_pages_and_repeats_the_heading(tmp_path: Path) -> None:
    basis = beispiel_jahr()
    fahrten = [
        Trip(
            date=f"2025-{monat:02d}-{tag:02d}",
            time_from="08:00",
            time_to="09:00",
            destination=f"Kunde {monat}-{tag}\nMusterstraße {tag}, 12345 Berlin",
            purpose="Termin",
            category="business",
            km_start=0,
            km_end=0,
            km_business=30,
        )
        for monat in range(1, 13)
        for tag in range(1, 11)
    ]
    job = ExportJob(**{**basis.__dict__, "trips": fahrten, "group_by_month": True})
    ziel = tmp_path / "jahr.pdf"
    pdf_export.export_pdf(job, ziel, STEMPEL)
    seiten = _seiten(ziel.read_bytes())
    assert seiten > 3
    text = _text(ziel)
    if text is not None:
        assert text.count("Reisezweck") == seiten
        assert f"Seite {seiten} von {seiten}" in text
        assert "Summe Dezember 2025" in text
        assert "3.600" in text
