"""Startet die Web-Oberflaeche.

    python -m christo.web [QUELLE] [--port 5056] [--kopie [--neu-kopieren]]

Ohne QUELLE wird das zuletzt in der TUI geoeffnete Fahrtenbuch genommen. Die Web-Version
arbeitet direkt auf dessen Datenbank, gleichzeitig mit der TUI. Mit `--kopie` arbeitet sie
stattdessen auf einer Kopie unter `<config_dir>/web/<name>/`.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from christo import __version__
from christo.i18n import load_locale
from christo.models.settings import GlobalConfig
from christo.web.workspace import direct, prepare


def main() -> int:
    """Waehlt das Fahrtenbuch und startet den Server."""
    settings = GlobalConfig.load()
    parser = argparse.ArgumentParser(
        prog="christo-web",
        description="Christophorus - Weboberflaeche fuer das Fahrtenbuch",
    )
    parser.add_argument(
        "quelle",
        nargs="?",
        default=settings.last_opened_path,
        help="Verzeichnis des Fahrtenbuchs (Vorgabe: zuletzt in der TUI geoeffnet)",
    )
    parser.add_argument("--port", type=int, default=5056, help="Port (Vorgabe: 5056)")
    parser.add_argument(
        "--kopie",
        action="store_true",
        help="Auf einer Arbeitskopie statt auf dem Fahrtenbuch selbst arbeiten",
    )
    parser.add_argument(
        "--neu-kopieren",
        action="store_true",
        help="Mit --kopie: vorhandene Arbeitskopie verwerfen und neu kopieren",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args()

    if not args.quelle:
        parser.error("Kein Fahrtenbuch angegeben und keins zuletzt geoeffnet.")

    # Die Weboberflaeche ist durchgehend deutsch. Monatsnamen und Pruefmeldungen kommen aus
    # i18n und muessen dazu passen, auch wenn die TUI auf Englisch steht.
    load_locale("de")

    try:
        quelle = Path(args.quelle)
        workspace = prepare(quelle, refresh=args.neu_kopieren) if args.kopie else direct(quelle)
    except FileNotFoundError as fehler:
        parser.error(str(fehler))

    import uvicorn

    from christo.web.app import create_app

    print(f"Fahrtenbuch:  {workspace.source}")
    if workspace.copied_at is not None:
        print(f"Arbeitskopie: {workspace.path} (vom {workspace.copied_at:%d.%m.%Y %H:%M})")
    print(f"Adresse:      http://127.0.0.1:{args.port}/")
    uvicorn.run(create_app(workspace), host="127.0.0.1", port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
