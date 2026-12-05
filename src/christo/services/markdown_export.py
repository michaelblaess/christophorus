"""Markdown-Export fuer Fahrtenbuch-Listen (Monat / Jahr).

Folgt dem Excel-Export Zeile fuer Zeile: dieselben Spalten, dieselbe
km-Kette, dieselben Zwischensummen. Wo Excel eine Formel schreibt, steht hier
der Wert, den die Formel ergeben wuerde - die Kette beginnt beim km-Stand der
ersten realen Fahrt und laeuft ueber geschaeftliche plus private km weiter.
"""

from pathlib import Path

from christo.models.export_job import ExportJob
from christo.services.export_rows import ROW_INFO, ROW_SUM, build_table_rows
from christo.services.formatting import format_km

_HEADER = "| Datum | Fahrzeit | Ziel | Reisezweck | km Anfang | km Ende | km gesch. | km privat |"
_SEPARATOR = "| --- | --- | --- | --- | ---: | ---: | ---: | ---: |"


def export_markdown(job: ExportJob, out_path: Path) -> None:
    """Schreibt den Auftrag als Markdown-Datei (UTF-8, LF).

    Args:
        job: Was exportiert werden soll.
        out_path: Zielpfad der .md-Datei.
    """
    out_path.write_text(render_markdown(job), encoding="utf-8", newline="\n")


def render_markdown(job: ExportJob) -> str:
    """Baut den Markdown-Text.

    Args:
        job: Was exportiert werden soll.

    Returns:
        Der vollstaendige Text mit abschliessendem Zeilenumbruch.
    """
    lines = [f"# {_cell(job.title)}", ""]
    if job.subtitle:
        lines += [_cell(job.subtitle), ""]
    lines += [_HEADER, _SEPARATOR]
    for row in build_table_rows(job):
        if row.kind == ROW_SUM:
            lines.append(_sum_row(row.purpose, row.km_end, row.km_business, row.km_private))
        elif row.kind == ROW_INFO:
            lines.append(f"| {_cell(row.date)} |  | *{_cell(row.destination)}* |  |  |  |  |  |")
        else:
            cells = [
                _cell(row.date),
                _cell(row.time),
                _cell(row.destination),
                _cell(row.purpose),
                format_km(row.km_start) if row.km_start else "",
                format_km(row.km_end) if row.km_end is not None else "",
                format_km(row.km_business) if row.km_business else "",
                format_km(row.km_private) if row.km_private else "",
            ]
            lines.append(f"| {' | '.join(cells)} |")
    return "\n".join(lines) + "\n"


def _sum_row(label: str, km_end: int | None, business: int, private: int) -> str:
    """Baut eine fett gesetzte Summenzeile.

    Args:
        label: Beschriftung in der Spalte Reisezweck.
        km_end: km-Stand am Ende des Abschnitts, None wenn es keine reale Fahrt gab.
        business: Summe der geschaeftlichen km.
        private: Summe der privaten km.

    Returns:
        Die Tabellenzeile.
    """
    end_text = f"**{format_km(km_end)}**" if km_end is not None else ""
    return f"|  |  |  | **{label}** |  | {end_text} | **{format_km(business)}** | **{format_km(private)}** |"


def _cell(text: str) -> str:
    """Macht einen Text tabellentauglich.

    Ein senkrechter Strich wuerde die Zelle beenden, ein Zeilenumbruch die
    Tabelle.

    Args:
        text: Der Rohtext.

    Returns:
        Der maskierte, einzeilige Text.
    """
    return " ".join(text.split()).replace("|", "\\|")
