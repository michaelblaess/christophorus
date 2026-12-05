"""Zentrale Formatierungs-Helfer fuer Zahlen, km-Werte und deutsches Format."""


def format_km(value: int | float | None) -> str:
    """Formatiert einen km-Wert mit deutschem Tausender-Trennzeichen (Punkt).

    Beispiele:
      * 594     → "594"
      * 1234    → "1.234"
      * 19444   → "19.444"
      * 0 / None → "0"
      * 3.5     → "4"   (nur ganze km — Feldwerte sind im Modell int)
    """
    if value is None:
        return "0"
    n = int(round(float(value)))
    # Pythons f"{n:,}" benutzt Komma als Tausender-Trenner. Wir wollen einen
    # Punkt (deutsches Format), deshalb Komma -> Punkt.
    return f"{n:,}".replace(",", ".")


def parse_km(raw: str | None, default: int = 0) -> int:
    """Wandelt einen Anwender-String in einen int-km-Wert um.

    Akzeptiert Leerstring, reine Zahlen, deutsche Tausender-Trennzeichen
    (Punkt) und deutsches Dezimal-Komma — Kommastellen werden auf ganze
    km gerundet (das Modell speichert nur int, Tachos zeigen ganze km).

    Beispiele:
      * "19.444"  → 19444
      * "19444"   → 19444
      * "758,2"   → 758     (gerundet)
      * "758,6"   → 759     (gerundet)
      * "1.234,5" → 1235    (gerundet, deutsches Format)
      * ""        → default
      * " 1.234 " → 1234
      * "abc"     → default
    """
    if raw is None:
        return default
    # Punkte als Tausender-Trenner weg, Komma als Dezimal-Separator auf
    # Punkt umstellen, damit float() das parsen kann.
    cleaned = raw.strip().replace(".", "").replace(" ", "").replace(",", ".")
    if not cleaned:
        return default
    try:
        return int(round(float(cleaned)))
    except ValueError:
        return default


def iso_to_de(iso: str) -> str:
    """Konvertiert ISO-Datum (YYYY-MM-DD) zu deutschem Format (DD.MM.YYYY).

    Unbekannte Formate kommen unveraendert zurueck.
    """
    parts = iso.split("-")
    if len(parts) == 3 and len(parts[2]) > 0:
        return f"{parts[2]}.{parts[1]}.{parts[0]}"
    return iso


def de_to_iso(de: str) -> str:
    """Konvertiert deutsches Datum (DD.MM.YYYY) zu ISO-Format (YYYY-MM-DD).

    Unbekannte Formate kommen unveraendert zurueck.
    """
    parts = de.split(".")
    if len(parts) == 3:
        return f"{parts[2]}-{parts[1]}-{parts[0]}"
    return de


def format_euro(value: float) -> str:
    """Betrag deutsch mit Tausenderpunkt, etwa 48.122,50."""
    return f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def format_receipt(liters: object, price: object, amount: object) -> str:
    """Kurzform eines Tankbelegs, etwa "41,33 l x 1,699 EUR = 70,22 EUR".

    Fehlende Werte fallen weg. Ohne Liter gibt es keinen Text.
    """
    try:
        menge = float(str(liters)) if liters is not None else 0.0
    except ValueError:
        return ""
    if menge <= 0:
        return ""
    text = f"{menge:.2f} l".replace(".", ",")
    try:
        if price is not None:
            text += f" x {float(str(price)):.3f} EUR".replace(".", ",")
        if amount is not None:
            text += f" = {float(str(amount)):.2f} EUR".replace(".", ",")
    except ValueError:
        pass
    return text


def format_liters(value: float | None) -> str:
    """Formatiert Liter mit deutschem Komma. 0 / leer -> ''."""
    if value is None or value <= 0:
        return ""
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.2f}".rstrip("0").rstrip(".").replace(".", ",")


FUEL_DECIMALS_SETTING = "fuel_decimals"
"""Einstellung: Nachkommastellen der Tankmenge in den Listen."""
FUEL_DECIMALS_DEFAULT = 2
FUEL_DECIMALS_MAX = 3


def fuel_decimals(raw: str | None) -> int:
    """Liest die Einstellung der Nachkommastellen, unbrauchbare Werte ergeben die Vorgabe 2."""
    try:
        wert = int((raw or "").strip())
    except ValueError:
        return FUEL_DECIMALS_DEFAULT
    return wert if 0 <= wert <= FUEL_DECIMALS_MAX else FUEL_DECIMALS_DEFAULT


def format_fuel(value: float, decimals: int = FUEL_DECIMALS_DEFAULT) -> str:
    """Tankmenge fuer die Listen, etwa "44,70 L" - so viele Stellen wie auf der Quittung."""
    if value <= 0:
        return ""
    return f"{value:.{decimals}f} L".replace(".", ",")


def parse_liters(raw: str | None) -> float:
    """Parst Liter aus einer Eingabe mit deutschem Komma. Fehler -> 0.0."""
    s = (raw or "").strip().replace(",", ".")
    if not s:
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0
