"""Ablage hochgeladener Belege im Ordner des Fahrtenbuchs.

Belege liegen neben der Datenbank unter `belege/<unterordner>/`, so wie sie bisher von Hand
abgelegt wurden (`belege/tanken/2025-01-11 1708 tanken HEM Altlandsberg.jpg`). In der
Datenbank steht der Pfad relativ zum Fahrtenbuch, damit der Ordner mit Dropbox auf einen
anderen Rechner wandern kann.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

DOCUMENTS_DIR = "belege"

SUBFOLDERS: tuple[tuple[str, str], ...] = (
    ("tanken", "Tanken"),
    ("service", "Werkstatt"),
    ("einkauf", "Einkauf"),
    ("restaurant", "Restaurant"),
    ("kilometer", "Kilometerstand"),
    ("sonstiges", "Sonstiges"),
)
"""Unterordner und ihre Beschriftung, in der Reihenfolge der Auswahl."""

DEFAULT_SUBFOLDER = "sonstiges"
AUTO_SUBFOLDER = "auto"
"""Kein fester Ordner: `subfolder_for_name` waehlt ihn nach dem Dateinamen."""

_ORDNER_STICHWORTE: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("tanken", ("tanken", "tankstelle", "tank", "aral", "shell", "esso", "jet", "total", "sprint", "hem")),
    ("service", ("service", "werkstatt", "inspektion", "reifen", "aufbereitung", "wartung", "tuev", "tüv")),
    ("restaurant", ("restaurant", "bewirtung", "gaststaette", "gaststätte", "cafe", "café", "imbiss")),
    ("einkauf", ("einkauf", "rewe", "edeka", "lidl", "aldi", "kaufland", "netto", "penny", "baumarkt")),
    ("kilometer", ("kilometer", "km-stand", "kmstand", "tacho")),
)

ALLOWED_SUFFIXES: frozenset[str] = frozenset(
    {".pdf", ".jpg", ".jpeg", ".png", ".webp", ".heic", ".gif", ".tif", ".tiff"}
)
"""Was als Beleg angenommen wird: Fotos und PDF."""

MAX_SIZE_BYTES = 25 * 1024 * 1024
"""Obergrenze je Datei. Ein Handyfoto hat 3 bis 8 MB, ein Scan als PDF selten mehr."""

_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_DATE_IN_NAME = re.compile(
    r"(?<!\d)(20\d{2})[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])(?:[ _T-]?([01]\d|2[0-3])[:.]?([0-5]\d))?"
)


class DocumentRejectedError(ValueError):
    """Die Datei wird nicht als Beleg angenommen. Die Meldung ist fuer den Anwender."""


@dataclass(frozen=True)
class DateHint:
    """Datum und Uhrzeit, die im Dateinamen eines Belegs stehen.

    Attributes:
        date: ISO-Datum, z.B. "2025-01-11".
        time: Uhrzeit "HH:MM" oder leer.
    """

    date: str
    time: str = ""


def subfolder_for_category(category: str) -> str:
    """Der passende Unterordner zur Kategorie einer Fahrt."""
    if category in ("fuel", "fuel_private"):
        return "tanken"
    if category == "service":
        return "service"
    return DEFAULT_SUBFOLDER


def subfolder_for_name(name: str) -> str:
    """Der Unterordner nach Stichworten im Dateinamen, sonst "sonstiges".

    Verglichen wird mit ganzen Woertern, damit "Sprinter" nicht als Tankstelle "Sprint" zaehlt.
    """
    woerter = set(re.findall(r"[a-zäöüß]+(?:-[a-zäöüß]+)?", Path(name).stem.lower()))
    for ordner, stichworte in _ORDNER_STICHWORTE:
        if woerter & set(stichworte):
            return ordner
    return DEFAULT_SUBFOLDER


def safe_filename(name: str) -> str:
    """Ein Dateiname ohne Pfadanteile und ohne Zeichen, die Windows ablehnt.

    Args:
        name: Der Name, wie ihn der Browser oder das Dateisystem liefert.

    Returns:
        Der bereinigte Name, nie leer.
    """
    # Browser liefern teils den ganzen Pfad (alte Edge-Versionen), nur der letzte Teil zaehlt
    basis = re.split(r"[\\/]", name)[-1]
    basis = _UNSAFE.sub("_", basis).strip(" .")
    return basis or "beleg"


def date_hint(name: str) -> DateHint | None:
    """Datum und Uhrzeit aus einem Dateinamen wie "2025-01-11 1708 tanken.jpg".

    Erkennt auch die Namen von Handykameras ("IMG_20250111_170812.jpg").

    Args:
        name: Der Dateiname.

    Returns:
        Der Hinweis, oder None wenn kein Datum im Namen steht.
    """
    treffer = _DATE_IN_NAME.search(Path(name).stem)
    if treffer is None:
        return None
    jahr, monat, tag, stunde, minute = treffer.groups()
    zeit = f"{stunde}:{minute}" if stunde and minute else ""
    return DateHint(date=f"{jahr}-{monat}-{tag}", time=zeit)


@dataclass(frozen=True)
class InboxInfo:
    """Was der Dateiname eines Belegs ohne Fahrt verraet: Tag, Uhrzeit, Bezug."""

    date: str
    """ISO-Datum, leer wenn keines im Namen steht."""
    time: str
    """HH:MM, leer wenn keine Uhrzeit im Namen steht."""
    label: str
    """Ordner und Rest des Namens, etwa "Tanken: Musterstation Beispielort"."""


def inbox_info(stored_path: str) -> InboxInfo:
    """Datum, Uhrzeit und Bezug eines abgelegten Belegs aus Ordner und Dateiname.

    Aus "belege/tanken/2025-07-31 1413 tanken Musterstation Beispielort.pdf" wird Tag 2025-07-31,
    14:13 und "Tanken: Musterstation Beispielort". Das Stichwort des Ordners im Namen faellt weg, es
    steht schon vorn. Bleibt vom Namen nur Zahlenrest (Kamera-Sekunden), steht nur der Ordner da.
    """
    teile = [t for t in re.split(r"[\\/]", stored_path) if t]
    name = teile[-1] if teile else stored_path
    ordner = teile[-2] if len(teile) >= 2 else ""
    beschriftung = dict(SUBFOLDERS).get(ordner, "")
    stamm = Path(name).stem
    hinweis = date_hint(name)
    treffer = _DATE_IN_NAME.search(stamm)
    rest = (stamm[: treffer.start()] + " " + stamm[treffer.end() :]) if treffer else stamm
    woerter = [w for w in re.split(r"[\s_]+", rest.strip(" ._-")) if w]
    # Stichwort des Ordners und eine Wiederholung der Beschriftung stehen schon vorn
    for doppelt in (ordner, beschriftung.lower()):
        if woerter and doppelt and woerter[0].lower() == doppelt:
            woerter = woerter[1:]
    rest = " ".join(woerter)
    if not re.search(r"[^\W\d_]", rest):
        rest = ""
    label = f"{beschriftung}: {rest}" if beschriftung and rest else (beschriftung or rest)
    return InboxInfo(
        date=hinweis.date if hinweis else "",
        time=hinweis.time if hinweis else "",
        label=label,
    )


def store(logbook_dir: Path, filename: str, data: bytes, subfolder: str = DEFAULT_SUBFOLDER) -> str:
    """Legt einen Beleg im Fahrtenbuch ab, ohne vorhandene Dateien zu ueberschreiben.

    Args:
        logbook_dir: Verzeichnis des Fahrtenbuchs.
        filename: Der urspruengliche Dateiname.
        data: Der Inhalt.
        subfolder: Einer der Unterordner aus `SUBFOLDERS` oder `AUTO_SUBFOLDER`.

    Returns:
        Der Pfad relativ zum Fahrtenbuch, so wie er in die Datenbank gehoert.

    Raises:
        DocumentRejectedError: Bei falscher Endung, leerer oder zu grosser Datei.
    """
    name = safe_filename(filename)
    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise DocumentRejectedError(f"{name}: nur Fotos und PDF werden als Beleg angenommen.")
    if not data:
        raise DocumentRejectedError(f"{name}: die Datei ist leer.")
    if len(data) > MAX_SIZE_BYTES:
        raise DocumentRejectedError(f"{name}: größer als {MAX_SIZE_BYTES // (1024 * 1024)} MB.")
    if subfolder == AUTO_SUBFOLDER:
        subfolder = subfolder_for_name(name)
    if subfolder not in {key for key, _ in SUBFOLDERS}:
        subfolder = DEFAULT_SUBFOLDER

    ordner = logbook_dir / DOCUMENTS_DIR / subfolder
    ordner.mkdir(parents=True, exist_ok=True)
    ziel = ordner / name
    nummer = 2
    while ziel.exists():
        ziel = ordner / f"{Path(name).stem} ({nummer}){Path(name).suffix}"
        nummer += 1
    # "x" statt "w": scheitert, falls zwischen Pruefung und Schreiben jemand dieselbe Datei anlegt
    with ziel.open("xb") as handle:
        handle.write(data)
    return str(ziel.relative_to(logbook_dir))


def _schluessel(pfad: str) -> str:
    # Gleiche Datei, verschieden geschrieben: Schraegstriche und unter Windows die Grossschreibung
    return os.path.normcase(os.path.normpath(pfad.replace("\\", "/")))


def unregistered(logbook_dir: Path, known_paths: list[str]) -> list[str]:
    """Belegdateien im Ordner `belege/`, die in keiner Datenbankzeile stehen.

    Args:
        logbook_dir: Verzeichnis des Fahrtenbuchs.
        known_paths: Die gespeicherten Pfade aller Belege (relativ oder absolut).

    Returns:
        Die neuen Dateien relativ zum Fahrtenbuch, sortiert.
    """
    wurzel = logbook_dir / DOCUMENTS_DIR
    if not wurzel.is_dir():
        return []
    bekannt = {
        _schluessel(str(resolve(logbook_dir, p).relative_to(logbook_dir)))
        for p in known_paths
        if resolve(logbook_dir, p).is_relative_to(logbook_dir)
    }
    neu = []
    for datei in wurzel.rglob("*"):
        if not datei.is_file() or datei.suffix.lower() not in ALLOWED_SUFFIXES or datei.name.startswith("."):
            continue
        relativ = str(datei.relative_to(logbook_dir))
        if _schluessel(relativ) not in bekannt:
            neu.append(relativ)
    return sorted(neu, key=str.lower)


def resolve(logbook_dir: Path, stored_path: str) -> Path:
    """Der absolute Pfad zu einem gespeicherten Beleg (relativ oder absolut abgelegt).

    Die TUI unter Windows speichert relative Pfade mit Backslash. Mit Dropbox kann dasselbe
    Fahrtenbuch auf einem Linux-Rechner landen, dort waere der Backslash Teil des Namens.
    """
    pfad = Path(stored_path) if Path(stored_path).is_absolute() else Path(stored_path.replace("\\", "/"))
    return pfad if pfad.is_absolute() else logbook_dir / pfad
