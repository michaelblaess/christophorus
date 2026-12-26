"""Der Monat, auf den "Aktueller Monat" springt - fuer TUI und Web gleich."""

from datetime import date, datetime


def current_month(start_date: str, end_date: str, today: date | None = None) -> tuple[int, int]:
    """Gibt (Jahr, Monat) fuer den heutigen Tag zurueck, begrenzt auf den Leasingzeitraum.

    Liegt heute nach dem Vertragsende, ist der letzte Vertragsmonat gemeint, liegt heute vor
    dem Vertragsbeginn, der erste. Ohne lesbare Vertragsdaten gilt der heutige Monat.

    Args:
        start_date: Vertragsbeginn als ISO-Datum oder TT.MM.JJJJ, leer wenn unbekannt.
        end_date: Vertragsende als ISO-Datum oder TT.MM.JJJJ, leer wenn unbekannt.
        today: Bezugstag, Vorgabe ist das heutige Datum.
    """
    tag = today or date.today()
    ende = parse_contract_date(end_date)
    if ende is not None and tag > ende:
        return ende.year, ende.month
    beginn = parse_contract_date(start_date)
    if beginn is not None and tag < beginn:
        return beginn.year, beginn.month
    return tag.year, tag.month


def parse_contract_date(text: str) -> date | None:
    """Liest ein Vertragsdatum, None wenn es fehlt oder unlesbar ist.

    Die Fahrzeugdaten stehen je nach Alter der Datenbank als ISO oder als TT.MM.JJJJ drin.
    """
    text = text.strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None
