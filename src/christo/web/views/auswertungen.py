"""Der Reiter Auswertungen. Als erste Auswertung: Fahrtenbuch gegen 1-%-Regelung.

Die Rechnung steht in services/kostenvergleich.py, hier wird nur gezeichnet. Weitere
Auswertungen kommen als eigene Panels darunter.
"""

from __future__ import annotations

from typing import Any

from fasthtml.common import A, Div, Span, Table, Tbody, Td, Th, Thead, Tr

from christo.i18n import month_name
from christo.services.formatting import format_euro, format_km
from christo.services.kostenvergleich import COST_TYPES, Kostenvergleich, berechne
from christo.web.context import Context, Monat

FT = Any


def _eur(wert: float) -> str:
    return f"{format_euro(wert)} €"


def _prozent(anteil: float) -> str:
    return f"{anteil * 100:.1f} %".replace(".", ",")


def _zeile(beschriftung: str, wert: str, cls: str = "") -> FT:
    return Tr(Td(beschriftung), Td(wert, cls="zahl"), cls=cls)


def _hinweise(kv: Kostenvergleich) -> list[FT]:
    hinweise: list[FT] = []
    fehlend = [m for m in range(1, 13) if m not in kv.monate_mit_fahrten]
    if kv.nutzungsmonate and len(kv.monate_mit_fahrten) < kv.nutzungsmonate:
        namen = ", ".join(month_name(m, lang="de") for m in fehlend)
        hinweise.append(
            f"Fahrten stehen erst für {len(kv.monate_mit_fahrten)} von {kv.nutzungsmonate} Nutzungsmonaten. "
            f"Ohne Fahrten: {namen}. Der Privatanteil ist damit noch nicht belastbar."
        )
    if kv.belege_ohne_betrag:
        hinweise.append(
            f"{kv.belege_ohne_betrag} Kfz-Belege ohne Betrag fehlen in den Kosten. "
            "Den Betrag trägst du im Reiter Belege rechts beim Beleg ein."
        )
    if not kv.listenpreis:
        hinweise.append("Der Bruttolistenpreis fehlt, er steht in den Einstellungen auf dem Reiter Fahrzeug.")
    if kv.km_gesamt and not kv.ueber_haelfte_betrieblich:
        hinweise.append(
            "Die betriebliche Nutzung liegt nicht über 50 %. Dann kommt die 1-%-Regelung "
            "in der Regel nicht in Frage, das klärt die Steuerberatung."
        )
    return hinweise


def kostenvergleich_panel(kv: Kostenvergleich) -> FT:
    """Kosten, Kilometer und beide Methoden nebeneinander."""
    titel = dict(COST_TYPES)
    kostenzeilen = [_zeile(titel.get(art, art), _eur(betrag)) for art, betrag in sorted(kv.kosten.items())]
    if not kostenzeilen:
        kostenzeilen = [_zeile("Noch keine Kosten erfasst", _eur(0))]
    gleich = kv.gleichstand_privatanteil
    if kv.unterschied > 0:
        fazit = f"Nach Fahrtenbuch ist die Privatentnahme um {_eur(kv.unterschied)} kleiner."
    elif kv.unterschied < 0:
        fazit = f"Nach Fahrtenbuch ist die Privatentnahme um {_eur(-kv.unterschied)} größer."
    else:
        fazit = "Beide Methoden ergeben dieselbe Privatentnahme."
    return Div(
        Span(f"Fahrtenbuch gegen 1-%-Regelung {kv.jahr}", cls="legende"),
        Div(
            Div(
                Div("Kosten", cls="aw-titel"),
                Table(
                    Tbody(
                        *kostenzeilen,
                        _zeile("Summe", _eur(kv.kosten_gesamt), "aw-summe"),
                        _zeile("Belege mit Betrag", str(kv.belege_mit_betrag), "gedaempft"),
                    ),
                    cls="aw-tabelle",
                ),
                cls="aw-block",
            ),
            Div(
                Div("Kilometer", cls="aw-titel"),
                Table(
                    Tbody(
                        _zeile("geschäftlich", f"{format_km(kv.km_geschaeftlich)} km"),
                        _zeile("privat", f"{format_km(kv.km_privat)} km"),
                        _zeile("gesamt", f"{format_km(kv.km_gesamt)} km", "aw-summe"),
                        _zeile("Privatanteil", _prozent(kv.privatanteil)),
                    ),
                    cls="aw-tabelle",
                ),
                cls="aw-block",
            ),
            Div(
                Div("Privatentnahme", cls="aw-titel"),
                Table(
                    Thead(Tr(Th("Methode"), Th("Betrag", cls="zahl"))),
                    Tbody(
                        _zeile(
                            f"Fahrtenbuch: {_prozent(kv.privatanteil)} von {_eur(kv.kosten_gesamt)}",
                            _eur(kv.fahrtenbuch_entnahme),
                        ),
                        _zeile(
                            f"1 % von {_eur(kv.listenpreis_abgerundet)} × {kv.nutzungsmonate} Monate"
                            + (", gedeckelt auf die Kosten" if kv.gedeckelt else ""),
                            _eur(kv.pauschal_entnahme),
                        ),
                        _zeile("Unterschied", _eur(kv.unterschied), "aw-summe"),
                    ),
                    cls="aw-tabelle",
                ),
                Div(fazit, cls="aw-fazit"),
                Div(
                    f"Gleichstand bei {_prozent(gleich)} privat. Darunter ist das Fahrtenbuch günstiger."
                    if gleich is not None and kv.listenpreis
                    else "",
                    cls="gedaempft",
                ),
                cls="aw-block",
            ),
            cls="aw-raster",
        ),
        *[Div(f"▲ {h}", cls="schwere-warning aw-hinweis") for h in _hinweise(kv)],
        Div(
            "Keine Steuerberatung. Die Rechnung zeigt nur, was im Fahrtenbuch steht. Ob die "
            "1-%-Regelung in Frage kommt, welche Kosten zählen und was an Steuer gespart wird, "
            "entscheidet die Steuerberatung. ",
            A("Bruttolistenpreis ändern", href="/einstellungen", cls="aw-link"),
            cls="gedaempft aw-fuss",
        ),
        cls="panel aw-panel",
    )


def ansicht(ctx: Context, monat: Monat) -> FT:
    """Alle Auswertungen des Jahres untereinander."""
    return Div(kostenvergleich_panel(berechne(ctx.db(), monat.jahr)), cls="auswertungen")
