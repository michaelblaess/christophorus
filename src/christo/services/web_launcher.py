"""Startet die Web-Oberflaeche aus der TUI heraus und findet einen laufenden Server wieder.

Die TUI kennt `christo.web` nicht (Schichtvertrag), sie startet den Server als eigenen Prozess
ueber `python -m christo.web`. Ob auf dem Port schon ein Server fuer dasselbe Fahrtenbuch
laeuft, sagt `/api/info`.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PORT = 5056
HOST = "127.0.0.1"


class WebUnavailableError(RuntimeError):
    """Die Web-Oberflaeche laesst sich hier nicht starten. Die Meldung ist fuer den Anwender."""


@dataclass(frozen=True)
class RunningServer:
    """Ein Server, der auf dem Port antwortet.

    Attributes:
        url: Basisadresse, z.B. "http://127.0.0.1:5056".
        source: Das Fahrtenbuch, auf dem er arbeitet.
    """

    url: str
    source: Path


def base_url(port: int = DEFAULT_PORT) -> str:
    return f"http://{HOST}:{port}"


def probe(port: int = DEFAULT_PORT, timeout: float = 0.5) -> RunningServer | None:
    """Fragt einen laufenden Server nach seinem Fahrtenbuch, None wenn keiner antwortet."""
    try:
        with urllib.request.urlopen(f"{base_url(port)}/api/info", timeout=timeout) as antwort:
            daten = json.loads(antwort.read().decode("utf-8"))
    except (OSError, ValueError, urllib.error.URLError):
        return None
    quelle = daten.get("quelle") if isinstance(daten, dict) else None
    if not isinstance(quelle, str):
        return None
    return RunningServer(url=base_url(port), source=Path(quelle))


def same_logbook(a: Path, b: Path) -> bool:
    """Vergleicht zwei Fahrtenbuch-Pfade, unter Windows ohne Gross- und Kleinschreibung."""
    return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))


def check_available() -> None:
    """Prueft, ob sich der Server starten laesst.

    Raises:
        WebUnavailableError: In der kompilierten Fassung oder ohne das Extra `web`.
    """
    if "__compiled__" in globals():
        raise WebUnavailableError("Die Weboberfläche gibt es nur in der Python-Installation, nicht im Binary.")
    if importlib.util.find_spec("fasthtml") is None:
        raise WebUnavailableError('Die Weboberfläche braucht das Extra "web": uv sync --extra web')


def start(logbook: Path, log_file: Path, port: int = DEFAULT_PORT) -> subprocess.Popen[bytes]:
    """Startet den Server als eigenen Prozess, ohne Konsolenfenster.

    Args:
        logbook: Verzeichnis des Fahrtenbuchs.
        log_file: Dorthin gehen Ausgabe und Fehler des Servers.
        port: Der Port.

    Returns:
        Der Prozess. Wer ihn startet, beendet ihn auch.
    """
    check_available()
    log_file.parent.mkdir(parents=True, exist_ok=True)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    with log_file.open("ab") as ausgabe:
        return subprocess.Popen(
            [sys.executable, "-m", "christo.web", str(logbook), "--port", str(port)],
            stdin=subprocess.DEVNULL,
            stdout=ausgabe,
            stderr=subprocess.STDOUT,
            creationflags=flags,
        )


def wait_until_ready(port: int = DEFAULT_PORT, timeout: float = 20.0) -> RunningServer | None:
    """Wartet, bis der Server antwortet. None, wenn er in der Zeit nicht hochkommt."""
    ende = time.monotonic() + timeout
    while time.monotonic() < ende:
        laufend = probe(port)
        if laufend is not None:
            return laufend
        time.sleep(0.25)
    return None
