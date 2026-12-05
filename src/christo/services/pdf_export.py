"""PDF-Export fuer Fahrtenbuch-Listen (Monat / Jahr).

Dieselben Zeilen wie der Markdown-Export (`build_table_rows`), gesetzt als Tabelle auf A4
quer: Kopf mit Fahrzeug und Zeitraum, Fahrten mit km-Kette, Zwischen- und Gesamtsummen,
Seitenzahl im Fuss. Aufbau angelehnt an den PDF-Export von jira-timesheet (fpdf2).

Die Schrift muss Unicode koennen, sonst brechen Umlaute und das Euro-Zeichen. Gesucht wird
Arial (Windows, macOS) und DejaVu Sans (Linux). Fehlt beides, faellt der Export auf die
eingebaute Helvetica zurueck und ersetzt, was sie nicht darstellen kann.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from fpdf import FPDF
from fpdf.fonts import FontFace

from christo.models.export_job import ExportJob
from christo.services.export_rows import ROW_INFO, ROW_SUM, TableRow, build_table_rows
from christo.services.formatting import format_km

FONT_NAME = "Christo"

# Regulaer und fett, je Betriebssystem. Die erste vorhandene Familie gewinnt.
FONT_CANDIDATES: tuple[tuple[Path, Path], ...] = (
    (Path("C:/Windows/Fonts/arial.ttf"), Path("C:/Windows/Fonts/arialbd.ttf")),
    (
        Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    ),
    (
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ),
    (Path("/usr/share/fonts/TTF/DejaVuSans.ttf"), Path("/usr/share/fonts/TTF/DejaVuSans-Bold.ttf")),
)

HEADINGS = ("Datum", "Fahrzeit", "Ziel", "Reisezweck", "km Anfang", "km Ende", "km gesch.", "km privat")
# Millimeter, zusammen 277 = A4 quer (297) minus 2 x 10 Rand
COLUMN_WIDTHS = (22, 25, 88, 66, 20, 20, 18, 18)
RIGHT_ALIGNED = (False, False, False, False, True, True, True, True)


def export_pdf(job: ExportJob, out_path: Path, now: datetime | None = None) -> None:
    """Schreibt den Auftrag als PDF-Datei.

    Args:
        job: Was exportiert werden soll.
        out_path: Zielpfad der .pdf-Datei.
        now: Zeitpunkt fuer den Erstellungsvermerk im Fuss, None nimmt die aktuelle Zeit.
    """
    out_path.write_bytes(render_pdf(job, now))


def render_pdf(job: ExportJob, now: datetime | None = None) -> bytes:
    """Baut das PDF im Speicher.

    Args:
        job: Was exportiert werden soll.
        now: Zeitpunkt fuer den Erstellungsvermerk im Fuss, None nimmt die aktuelle Zeit.

    Returns:
        Der Inhalt der PDF-Datei.
    """
    stempel = now if now is not None else datetime.now()
    pdf = _Dokument(f"Erstellt am {stempel:%d.%m.%Y %H:%M} mit Christophorus")
    pdf.set_title(job.title)
    pdf.set_creator("Christophorus")
    pdf.set_creation_date(stempel)
    pdf.add_page()

    pdf.set_font(pdf.font_family_name, "B", 14)
    pdf.cell(0, 8, pdf.sauber(job.title), new_x="LMARGIN", new_y="NEXT")
    if job.subtitle:
        pdf.set_font(pdf.font_family_name, "", 10)
        pdf.cell(0, 6, pdf.sauber(job.subtitle), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    pdf.set_font(pdf.font_family_name, "", 8.5)
    pdf.set_draw_color(180, 180, 180)
    with pdf.table(
        col_widths=COLUMN_WIDTHS,
        width=sum(COLUMN_WIDTHS),
        text_align=tuple("RIGHT" if r else "LEFT" for r in RIGHT_ALIGNED),
        headings_style=FontFace(emphasis="BOLD", fill_color=(230, 230, 230)),
        line_height=4.2,
        padding=1,
        repeat_headings=1,
    ) as table:
        kopf = table.row()
        for titel in HEADINGS:
            kopf.cell(titel)
        for row in build_table_rows(job):
            zeile = table.row(style=_stil(row))
            for wert in _zellen(row):
                zeile.cell(pdf.sauber(wert))
    return bytes(pdf.output())


def _stil(row: TableRow) -> FontFace | None:
    if row.kind == ROW_SUM:
        return FontFace(emphasis="BOLD", fill_color=(242, 242, 242))
    if row.kind == ROW_INFO:
        return FontFace(emphasis="ITALICS")
    return None


def _zellen(row: TableRow) -> tuple[str, ...]:
    if row.kind == ROW_INFO:
        return (row.date, "", row.destination, "", "", "", "", "")
    return (
        row.date,
        row.time,
        row.destination.strip(),
        row.purpose,
        format_km(row.km_start) if row.km_start else "",
        format_km(row.km_end) if row.km_end is not None else "",
        format_km(row.km_business) if row.km_business or row.kind == ROW_SUM else "",
        format_km(row.km_private) if row.km_private or row.kind == ROW_SUM else "",
    )


class _Dokument(FPDF):
    """A4 quer mit Unicode-Schrift, Seitenzahl und Erstellungsvermerk im Fuss."""

    def __init__(self, vermerk: str) -> None:
        super().__init__(orientation="L", unit="mm", format="A4")
        self._vermerk = vermerk
        self.set_margins(10, 10, 10)
        self.set_auto_page_break(auto=True, margin=14)
        self.font_family_name = "Helvetica"
        self.unicode = False
        for regulaer, fett in FONT_CANDIDATES:
            if regulaer.is_file() and fett.is_file():
                self.add_font(FONT_NAME, "", str(regulaer))
                self.add_font(FONT_NAME, "B", str(fett))
                # Kursiv nur fuer informative Zeilen, die regulaere Datei reicht dafuer
                self.add_font(FONT_NAME, "I", str(regulaer))
                self.font_family_name = FONT_NAME
                self.unicode = True
                break

    def sauber(self, text: str) -> str:
        """Ersetzt, was die eingebaute Helvetica nicht kann. Mit Unicode-Schrift unveraendert."""
        if self.unicode:
            return text
        return text.encode("latin-1", "replace").decode("latin-1")

    def footer(self) -> None:
        self.set_y(-10)
        self.set_font(self.font_family_name, "", 7.5)
        self.set_text_color(120, 120, 120)
        self.cell(0, 5, self.sauber(self._vermerk), align="L")
        self.set_x(self.l_margin)
        self.cell(0, 5, f"Seite {self.page_no()} von {{nb}}", align="R")
        self.set_text_color(0, 0, 0)
