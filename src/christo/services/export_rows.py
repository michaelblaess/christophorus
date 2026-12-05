"""Zellwerte einer Fahrt, geteilt von Excel- und Markdown-Export.

Die Regeln standen bisher nur im Excel-Export. Mit dem Markdown-Export waeren
sie ein zweites Mal entstanden und beim naechsten Wunsch auseinandergelaufen.
"""

from dataclasses import dataclass
from datetime import datetime

from christo.i18n import month_name
from christo.models.export_job import ExportJob
from christo.models.trip import Trip, get_informational_categories


def iso_to_date(iso: str) -> datetime | None:
    """Konvertiert YYYY-MM-DD zu datetime, None bei Fehler."""
    try:
        return datetime.strptime(iso, "%Y-%m-%d")
    except (ValueError, TypeError):
        return None


def format_time_range(time_from: str, time_to: str) -> str:
    """Formatiert Fahrzeit als 'HH:MM - HH:MM' oder einzeln."""
    if time_from and time_to:
        return f"{time_from} - {time_to}"
    if time_from:
        return time_from
    if time_to:
        return time_to
    return ""


def is_untimed_private(trip: Trip) -> bool:
    """Privater Sammeleintrag ohne Zeit UND ohne Ziel — Mehrtages-Aggregat.

    Wird im Export ohne Datum ausgegeben (Vorlage zeigt nur den Reisezweck
    plus km), weil das exakte Startdatum bei solchen Fahrten nicht sinnvoll
    ist. Privatfahrten mit konkretem Ziel (z.B. Supermarkt) behalten ihr
    Datum, auch wenn die Uhrzeit fehlt.
    """
    return trip.category == "private" and not trip.time_from.strip() and not trip.destination.strip()


def month_label(year: int, month: int) -> str:
    """Gibt 'Mai 2024' fuer (2024, 5) zurueck, auf Deutsch wie die Excel-Vorlage."""
    if 1 <= month <= 12:
        return f"{month_name(month, lang='de')} {year}"
    return f"{year}-{month:02d}"


ROW_TRIP = "trip"
ROW_INFO = "info"
ROW_SUM = "sum"


@dataclass(frozen=True)
class TableRow:
    """Eine Zeile der Fahrtentabelle, wie Markdown- und PDF-Export sie schreiben.

    Attributes:
        kind: ROW_TRIP (Fahrt), ROW_INFO (informative Kategorie, z.B. Urlaub) oder ROW_SUM.
        date: Datum als TT.MM.JJJJ, leer bei Summen und privaten Sammeleintraegen.
        time: Fahrzeit, z.B. "08:00 - 09:15".
        destination: Ziel, bei ROW_INFO der Anzeigename der Kategorie.
        purpose: Reisezweck, bei ROW_SUM die Beschriftung der Summe.
        km_start: km-Stand am Anfang, None wenn nicht anzuzeigen.
        km_end: km-Stand am Ende, None wenn nicht anzuzeigen.
        km_business: Geschaeftliche km.
        km_private: Private km.
    """

    kind: str
    date: str = ""
    time: str = ""
    destination: str = ""
    purpose: str = ""
    km_start: int | None = None
    km_end: int | None = None
    km_business: int = 0
    km_private: int = 0


def build_table_rows(job: ExportJob) -> list[TableRow]:
    """Baut die Zeilen der Fahrtentabelle samt km-Kette und Summen.

    Wie im Excel-Export: die erste reale Fahrt nimmt ihren km-Stand, jede weitere startet am
    Ende der vorherigen. Beim Jahresexport kommt nach jedem Monat eine Zwischensumme, am
    Schluss immer die Gesamtsumme.

    Args:
        job: Was exportiert werden soll.

    Returns:
        Die Zeilen in Ausgabereihenfolge.
    """
    rows: list[TableRow] = []
    informational = get_informational_categories()
    km_end: int | None = None
    total_business = total_private = 0
    month_business = month_private = 0
    current_month: tuple[int, int] | None = None
    month_has_trips = False

    for trip in job.trips:
        date_obj = iso_to_date(trip.date)
        trip_month = (date_obj.year, date_obj.month) if date_obj else (0, 0)

        if job.group_by_month and current_month is not None and trip_month != current_month:
            if month_has_trips:
                rows.append(_sum(f"Summe {month_label(*current_month)}", km_end, month_business, month_private))
            month_business = month_private = 0
            month_has_trips = False
        current_month = trip_month

        date_text = f"{date_obj:%d.%m.%Y}" if date_obj else trip.date

        if trip.category in informational:
            rows.append(
                TableRow(ROW_INFO, date=date_text, destination=job.category_labels.get(trip.category, trip.category))
            )
            continue

        km_start = trip.km_start if km_end is None else km_end
        km_end = km_start + trip.km_business + trip.km_private
        month_business += trip.km_business
        month_private += trip.km_private
        total_business += trip.km_business
        total_private += trip.km_private
        month_has_trips = True

        rows.append(
            TableRow(
                ROW_TRIP,
                date="" if is_untimed_private(trip) else date_text,
                time=format_time_range(trip.time_from, trip.time_to),
                destination=trip.destination,
                purpose=trip.purpose,
                km_start=km_start or None,
                km_end=km_end,
                km_business=trip.km_business,
                km_private=trip.km_private,
            )
        )

    if job.group_by_month and current_month is not None and month_has_trips:
        rows.append(_sum(f"Summe {month_label(*current_month)}", km_end, month_business, month_private))
    rows.append(_sum("Gesamt", km_end, total_business, total_private))
    return rows


def _sum(label: str, km_end: int | None, business: int, private: int) -> TableRow:
    return TableRow(ROW_SUM, purpose=label, km_end=km_end, km_business=business, km_private=private)
