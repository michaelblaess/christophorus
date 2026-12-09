"""Der Info-Dialog der Web-Oberflaeche: Version, Autor, Lizenz, Links und Haftungshinweis.

Gleiche Angaben wie der Info-Dialog der TUI (screens/info_screen.py), dazu das Impressum,
weil die Web-Oberflaeche im Browser laeuft und wie eine Webseite auftritt.
"""

from __future__ import annotations

from typing import Any

from fasthtml.common import A, Button, Div, Span

from christo import __author__, __version__, __year__
from christo.i18n import t
from christo.web.context import Context
from christo.web.views.dialogkopf import titelzeile

FT = Any

GITHUB_URL = "https://github.com/michaelblaess/christophorus"
IMPRESSUM_URL = "https://www.michaelblaess.de/impressum/"
LIZENZ = "Apache-2.0"


def _zeile(bezeichnung: str, wert: FT) -> FT:
    return Div(Span(bezeichnung, cls="gedaempft info-bezeichnung"), Span(wert), cls="info-zeile")


def dialog(ctx: Context) -> FT:
    """Der Dialog mit den Programmangaben."""
    beschreibung = t("info.description").replace("\n", " ")
    return Div(
        Div(
            Div(
                titelzeile("Über Christophorus"),
                Div(
                    Div(cls="info-logo", aria_hidden="true"),
                    Div(
                        Div(f"Christophorus {__version__}", cls="info-name"),
                        Div(beschreibung, cls="gedaempft"),
                    ),
                    cls="info-marke",
                ),
                _zeile("Autor", f"© {__year__} {__author__}"),
                _zeile("Lizenz", LIZENZ),
                _zeile(
                    "Quelltext",
                    A("github.com/michaelblaess/christophorus", href=GITHUB_URL, target="_blank", rel="noopener"),
                ),
                _zeile(
                    "Impressum", A("michaelblaess.de/impressum", href=IMPRESSUM_URL, target="_blank", rel="noopener")
                ),
                _zeile("Fahrtenbuch", str(ctx.workspace.source)),
                Div(
                    Div(t("disclaimer.title"), cls="info-hinweis-titel"),
                    Div(t("disclaimer.intro")),
                    cls="info-hinweis",
                ),
                Div(
                    Span(cls="fuellung"),
                    Button("Schließen (Esc)", type="button", cls="btn", onclick="schliesseDialog()"),
                    cls="dialog-fuss",
                ),
                cls="panel dialog-inhalt",
            ),
            cls="dialog-rahmen dialog-schmal",
        ),
        id="dialog",
        cls="dialog-hintergrund",
    )
