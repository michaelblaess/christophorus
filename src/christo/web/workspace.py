"""Das Fahrtenbuch, auf dem die Web-Oberflaeche arbeitet.

Seit dem 17.10.2026 arbeitet die Web-Version direkt auf der Datenbank des Fahrtenbuchs,
gleichzeitig mit der TUI (`direct`). Die fruehere Arbeitskopie unter `<config_dir>/web/<name>/`
bleibt als Option fuer Versuche (`prepare`), dort bleibt die Datei der TUI unberuehrt.

Belege liegen in beiden Faellen beim Original-Fahrtenbuch.
"""

from __future__ import annotations

import contextlib
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from christo.models.settings import config_dir
from christo.services.database import Database

WEB_DIR_NAME = "web"
MARKER_FILE = "kopie-von.txt"


@dataclass(frozen=True)
class Workspace:
    """Das Fahrtenbuch der Web-Oberflaeche, direkt oder als Arbeitskopie.

    Attributes:
        path: Verzeichnis der Datenbank (wird wie ein Fahrtenbuch geoeffnet).
        source: Das Original-Fahrtenbuch, dort liegen auch die Belege.
        copied_at: Zeitpunkt der Kopie, None beim direkten Zugriff.
    """

    path: Path
    source: Path
    copied_at: datetime | None = None

    @property
    def is_copy(self) -> bool:
        """True, wenn die Web-Version auf einer Arbeitskopie arbeitet."""
        return self.copied_at is not None

    @property
    def label(self) -> str:
        """Kurzbeschreibung fuer die Kopfzeile."""
        if self.copied_at is None:
            return self.source.name
        return f"{self.source.name}, Kopie vom {self.copied_at:%d.%m.%Y %H:%M}"


def workspace_root() -> Path:
    """Wurzel aller Arbeitskopien."""
    return config_dir() / WEB_DIR_NAME


def _vorhandene_db(source: Path) -> Path:
    """Die tatsaechlich vorhandene Datenbankdatei, auch unter einem alten Namen."""
    for name in (Database.DB_FILENAME, *Database.LEGACY_DB_FILENAMES):
        if (source / name).exists():
            return source / name
    raise FileNotFoundError(f"Keine Datenbank unter {source}")


def _backup_copy(source_db: Path, target_db: Path) -> None:
    # SQLite-Backup statt Dateikopie: liefert einen konsistenten Stand, auch wenn die TUI
    # gerade schreibt oder ein Journal offen ist
    target_db.parent.mkdir(parents=True, exist_ok=True)
    tmp = target_db.with_suffix(".db.tmp")
    tmp.unlink(missing_ok=True)
    # as_uri() maskiert Leerzeichen und Laufwerksbuchstaben korrekt
    quelle = sqlite3.connect(f"{source_db.resolve().as_uri()}?mode=ro", uri=True)
    try:
        ziel = sqlite3.connect(tmp)
        try:
            quelle.backup(ziel)
        finally:
            ziel.close()
    finally:
        quelle.close()
    tmp.replace(target_db)


def direct(source: Path) -> Workspace:
    """Das Fahrtenbuch selbst, ohne Kopie.

    Args:
        source: Verzeichnis des Fahrtenbuchs (mit christo.db oder einem frueheren Namen).

    Returns:
        Ein Workspace, dessen Datenbank die des Fahrtenbuchs ist.

    Raises:
        FileNotFoundError: Wenn am Pfad kein Fahrtenbuch liegt.
    """
    source = source.resolve()
    if not Database.has_logbook(source):
        raise FileNotFoundError(f"Kein Fahrtenbuch unter {source}")
    return Workspace(path=source, source=source)


def prepare(source: Path, refresh: bool = False) -> Workspace:
    """Legt die Arbeitskopie an oder nimmt die vorhandene.

    Args:
        source: Verzeichnis des Original-Fahrtenbuchs (mit christo.db).
        refresh: Vorhandene Kopie verwerfen und neu kopieren. Aenderungen in der Web-Version
            gehen dabei verloren.

    Returns:
        Die Arbeitskopie.

    Raises:
        FileNotFoundError: Wenn am Pfad kein Fahrtenbuch liegt.
    """
    source = source.resolve()
    if not Database.has_logbook(source):
        raise FileNotFoundError(f"Kein Fahrtenbuch unter {source}")
    source_db = _vorhandene_db(source)

    ziel = workspace_root() / source.name
    ziel_db = ziel / Database.DB_FILENAME
    marker = ziel / MARKER_FILE

    if refresh or not ziel_db.exists():
        _backup_copy(source_db, ziel_db)
        jetzt = datetime.now().replace(microsecond=0)
        marker.write_text(f"{source}\n{jetzt.isoformat()}\n", encoding="utf-8", newline="\n")
        return Workspace(path=ziel, source=source, copied_at=jetzt)

    zeitpunkt = datetime.fromtimestamp(ziel_db.stat().st_mtime).replace(microsecond=0)
    if marker.exists():
        zeilen = marker.read_text(encoding="utf-8").splitlines()
        if len(zeilen) >= 2:
            with contextlib.suppress(ValueError):
                zeitpunkt = datetime.fromisoformat(zeilen[1])
    return Workspace(path=ziel, source=source, copied_at=zeitpunkt)
