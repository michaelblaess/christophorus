"""Der gemeinsame Kopf aller modalen Dialoge: Titelbalken mit Schliessen-Kreuz.

Vorbild sind die Einstellungen. Vorher trug jeder andere Dialog nur eine Legende im Rahmen,
die Dialoge sahen dadurch je nach Ansicht verschieden aus.
"""

from __future__ import annotations

from typing import Any

from fasthtml.common import Button, Div, Span

FT = Any


def titelzeile(titel: str) -> FT:
    """Titelbalken mit dem Kreuz oben rechts, das wie Abbrechen und Esc schliesst."""
    return Div(
        Span(titel, cls="dialog-titeltext"),
        Button(
            "×",
            type="button",
            cls="dialog-schliessen",
            title="Schließen (Esc)",
            aria_label="Schließen",
            onclick="schliesseDialog()",
        ),
        cls="dialog-titel",
    )
