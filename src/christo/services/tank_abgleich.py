"""Abgleich der Tankzahlungen vom Bankkonto mit den Tankfahrten im Fahrtenbuch.

Quelle der Zahlungen ist die Datenbank von tr-monitor (Tabelle `tr_export`, ein Export des
Bankkontos). Sie wird ausschliesslich lesend geoeffnet, geschrieben wird nur ins
Fahrtenbuch, und das erst, wenn der Benutzer einen Vorschlag bestaetigt.

Das Buchungsdatum einer Kartenzahlung liegt ein bis vier Tage nach dem Tanken (11.01.2025
getankt, am 13.01.2025 gebucht, ueber ein Wochenende 21.11. -> 25.11.2025). Eine Zahlung gehoert
deshalb zu einer Tankfahrt aus den vier Tagen davor, bevorzugt zur juengsten. Ein weiteres
Fenster schadet: am 05.02. und 12.02.2025 je ein HEM-Beleg, aber nur eine HEM-Zahlung am 14.02.
- mit zehn Tagen und "aelteste zuerst" bekam sie den falschen. Die 6 und 9 Tage, auf die sich
das Zehn-Tage-Fenster stuetzte, waren ein Lesefehler (Datum aus DATEV statt vom Bon).
"""

from __future__ import annotations

import os
import re
import sqlite3
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from christo.models.trip import Trip

# Pfad der tr-monitor-Datenbank, abweichend vom Standard per Umgebungsvariable
TR_DB_UMGEBUNG = "CHRISTO_TR_DB"
STANDARD_TR_DB = Path.home() / ".tr-monitor" / "portfolio.db"

BUCHUNGSVERZUG_TAGE = 4
TANKKATEGORIEN = ("fuel", "fuel_private")
KARTENTYPEN = ("CARD_TRANSACTION", "CARD_TRANSACTION_INTERNATIONAL")

# Haendlernamen, die nach Tankstelle aussehen. Ganze Woerter, sonst trifft "star" auch
# "Starbucks" und "station" auch "PAYPAL *PLAYSTATION".
TANKSTELLE = re.compile(
    r"\b(tankstelle|tank|aral|shell|esso|total|jet|star|agip|eni|omv|hem|avia|orlen|sprint|bft"
    r"|raiffeisen|westfalen|hoyer|tamoil|elan|q1|team)\b|service station",
    re.IGNORECASE,
)

# Woerter, die in fast jedem Tankstellennamen stehen und darum nichts ueber die Station sagen
_FUELLWOERTER = {"tankstelle", "service", "station", "gmbh", "paypal", "vertriebs", "und", "der"}


class TrDatenbankFehltError(FileNotFoundError):
    """Die Datenbank von tr-monitor liegt nicht am erwarteten Ort."""


@dataclass(frozen=True)
class Zahlung:
    """Eine Kartenzahlung an einer Tankstelle."""

    kennung: str
    gebucht: date
    haendler: str
    betrag: Decimal

    @property
    def betrag_text(self) -> str:
        """Der Betrag deutsch formatiert, etwa "77,70 EUR"."""
        return f"{self.betrag:,.2f} EUR".replace(",", "X").replace(".", ",").replace("X", ".")


@dataclass
class Zeile:
    """Eine Zeile im Abgleich: Zahlung, Fahrt oder beides.

    `beleg_id` ist ein Beleg aus dem Eingang, der zur Zahlung passt (nur ohne Fahrt).
    """

    zahlung: Zahlung | None = None
    fahrt: Trip | None = None
    belege: int = 0
    beleg_id: int | None = None
    ausgeblendet: bool = False

    @property
    def datum(self) -> date:
        """Wonach sortiert wird: der Tag der Fahrt, sonst der Buchungstag."""
        if self.fahrt is not None:
            return date.fromisoformat(self.fahrt.date)
        assert self.zahlung is not None
        return self.zahlung.gebucht

    @property
    def status(self) -> str:
        """`zugeordnet`, `ohne_fahrt` oder `ohne_zahlung`."""
        if self.zahlung is not None and self.fahrt is not None:
            return "zugeordnet"
        return "ohne_fahrt" if self.zahlung is not None else "ohne_zahlung"


def tr_pfad() -> Path:
    """Wo die tr-monitor-Datenbank liegt: Umgebungsvariable, sonst der Standard."""
    gesetzt = os.environ.get(TR_DB_UMGEBUNG, "").strip()
    return Path(gesetzt).expanduser() if gesetzt else STANDARD_TR_DB


def ist_tankstelle(haendler: str) -> bool:
    """Ob ein Haendlername nach Tankstelle aussieht."""
    return bool(TANKSTELLE.search(haendler))


def tankzahlungen(pfad: Path, von: date, bis: date) -> list[Zahlung]:
    """Die Kartenzahlungen an Tankstellen zwischen zwei Buchungstagen, beide eingeschlossen.

    Gutschriften (positive Betraege, etwa eine Erstattung) bleiben aussen vor.

    Raises:
        TrDatenbankFehltError: Die Datei gibt es nicht.
    """
    if not pfad.is_file():
        raise TrDatenbankFehltError(str(pfad))
    # mode=ro: tr-monitor ist der einzige, der in diese Datenbank schreibt
    verbindung = sqlite3.connect(f"file:{pfad.as_posix()}?mode=ro", uri=True)
    try:
        zeilen = verbindung.execute(
            "SELECT transaction_id, date, name, amount FROM tr_export"
            f" WHERE type IN ({', '.join('?' for _ in KARTENTYPEN)})"
            " AND date BETWEEN ? AND ? AND amount IS NOT NULL"
            " ORDER BY date, datetime_utc",
            (*KARTENTYPEN, von.isoformat(), bis.isoformat()),
        ).fetchall()
    finally:
        verbindung.close()
    ergebnis = []
    for kennung, tag, name, betrag in zeilen:
        haendler = str(name or "").strip()
        wert = Decimal(str(betrag)).quantize(Decimal("0.01"))
        if wert >= 0 or not ist_tankstelle(haendler):
            continue
        ergebnis.append(Zahlung(str(kennung), date.fromisoformat(str(tag)[:10]), haendler, -wert))
    return ergebnis


def _passt(tag: date, gebucht: date) -> bool:
    return gebucht - timedelta(days=BUCHUNGSVERZUG_TAGE) <= tag <= gebucht


def abgleichen(
    zahlungen: Iterable[Zahlung],
    fahrten: Iterable[Trip],
    belege_je_fahrt: Mapping[int, int] | None = None,
    eingang: Iterable[tuple[int, date, str]] = (),
    ausgeblendet: Iterable[str] = (),
) -> list[Zeile]:
    """Legt Zahlungen und Tankfahrten nebeneinander.

    Jede Zahlung nimmt eine noch freie Tankfahrt aus den vier Tagen vor der Buchung, sonst
    einen Beleg aus dem Eingang. Zuerst zaehlt, ob der Name der Tankstelle im Ziel der Fahrt
    oder im Dateinamen des Belegs vorkommt, erst danach der juengste Tag. Sonst bekommt bei zwei
    Tankstellen an zwei Tagen die eine Zahlung den Beleg der anderen. Tankfahrten ohne Zahlung (bar oder mit einer anderen Karte bezahlt) stehen am Ende
    als eigene Zeile da.

    Args:
        zahlungen: Die Tankzahlungen, siehe `tankzahlungen`.
        fahrten: Alle Fahrten des Zeitraums, nur Tankfahrten werden beachtet.
        belege_je_fahrt: Anzahl der Belege je Fahrt-ID.
        eingang: Belege aus dem Eingang als (Beleg-ID, Tag laut Dateiname, Dateiname).
        ausgeblendet: Kennungen von Zahlungen, die der Benutzer als "kein Tanken" verworfen hat.
    """
    belege_je_fahrt = belege_je_fahrt or {}
    verworfen = set(ausgeblendet)
    freie_fahrten = [f for f in fahrten if f.category in TANKKATEGORIEN and f.date]
    freie_belege = list(eingang)
    zeilen = [
        Zeile(zahlung=zahlung, ausgeblendet=zahlung.kennung in verworfen)
        for zahlung in sorted(zahlungen, key=lambda z: (z.gebucht, z.kennung))
    ]
    # Erst alle Paare mit gleicher Tankstelle, dann der Rest. In einem einzigen Durchgang nimmt
    # sonst die erste Zahlung eines Tages die Fahrt, die zur zweiten gehoert (02.01.: ESSO vor
    # HEM, die Fahrt war bei HEM).
    for nur_gleiche in (True, False):
        for zeile in zeilen:
            zahlung = zeile.zahlung
            assert zahlung is not None
            if zeile.ausgeblendet or zeile.fahrt is not None:
                continue
            kandidaten = [
                f
                for f in freie_fahrten
                if _passt(date.fromisoformat(f.date), zahlung.gebucht)
                and (not nur_gleiche or _gleiche_station(zahlung, f.destination))
            ]
            if kandidaten:
                fahrt = max(kandidaten, key=lambda f: (f.date, f.time_from))
                freie_fahrten.remove(fahrt)
                zeile.fahrt = fahrt
                zeile.belege = belege_je_fahrt.get(fahrt.id, 0)
    # Belege nur fuer Zahlungen, die keine Fahrt gefunden haben, nach derselben Reihenfolge
    for nur_gleiche in (True, False):
        for zeile in zeilen:
            zahlung = zeile.zahlung
            assert zahlung is not None
            if zeile.ausgeblendet or zeile.fahrt is not None or zeile.beleg_id is not None:
                continue
            passende = [
                b
                for b in freie_belege
                if _passt(b[1], zahlung.gebucht) and (not nur_gleiche or _gleiche_station(zahlung, b[2]))
            ]
            if passende:
                beleg = max(passende, key=lambda b: b[1])
                freie_belege.remove(beleg)
                zeile.beleg_id = beleg[0]
    zeilen.extend(Zeile(fahrt=f, belege=belege_je_fahrt.get(f.id, 0)) for f in freie_fahrten)
    zeilen.sort(key=lambda z: (z.datum, z.zahlung.kennung if z.zahlung else ""))
    return zeilen


def _woerter(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-zäöüß0-9]{3,}", text.lower()) if w not in _FUELLWOERTER}


def _gleiche_station(zahlung: Zahlung, text: str) -> bool:
    """Ob ein Wort aus dem Haendlernamen im Text steht ("HEM Tankstelle" und "HEM Altlandsberg").

    Ein Wortanfang genuegt: der Bankexport schreibt "TOTAL SERVICE STATION", der Beleg
    "TotalEnergies".
    """
    text_woerter = _woerter(text)
    return any(a.startswith(b) or b.startswith(a) for a in _woerter(zahlung.haendler) for b in text_woerter)


def tankstelle_zum_haendler(haendler: str, tankstellen: Iterable[Mapping[str, object]]) -> Mapping[str, object] | None:
    """Die Tankstelle aus dem Adressbuch, deren Name zum Haendler passt.

    Nur ein eindeutiger Treffer zaehlt: "HEM Tankstelle" passt zu "HEM Altlandsberg", "STAR
    Vogelsdorf" passt zu "star Vogelsdorf", aber nicht zu "star Zehlendorf" allein. Bei
    mehreren gleich guten Treffern gibt es keinen Vorschlag.
    """
    gesucht = _woerter(haendler)
    if not gesucht:
        return None
    bewertet: list[tuple[int, Mapping[str, object]]] = []
    for station in tankstellen:
        treffer = len(gesucht & _woerter(str(station.get("name", ""))))
        if treffer:
            bewertet.append((treffer, station))
    if not bewertet:
        return None
    bester = max(t for t, _ in bewertet)
    oben = [s for t, s in bewertet if t == bester]
    return oben[0] if len(oben) == 1 else None
