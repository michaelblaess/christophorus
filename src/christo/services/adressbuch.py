"""Das Adressbuch fuer TUI und Web: alle Adressen in einer Liste, mit Wohnung und Nutzung.

Die Wohnung steht nicht in der Tabelle addresses, sondern als Einstellung home_address. Sie
erscheint hier trotzdem als eigene Zeile, damit sie an derselben Stelle gepflegt wird.

Die Nutzung zaehlt Fahrten, deren Ziel mit dem Namen der Adresse beginnt. So traegt der
Fahrtdialog eine Adresse ein (Name, Zeilenumbruch, Anschrift), eine feste Verknuepfung gibt es
nicht. Ein spaeter umbenannter Eintrag zaehlt deshalb die alten Fahrten nicht mehr.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from christo.services.database import Database

KATEGORIE_WOHNUNG = "home"
HOME_SETTING = "home_address"

# Schluessel in der Datenbank, Reihenfolge der Auswahl
KATEGORIEN = ("customer", "gas_station", "shopping", "steuerberaterin", "restaurant", "other")


@dataclass(frozen=True)
class Adresse:
    """
    Eine Zeile im Adressbuch. Die Wohnung hat die Kennung 0.
    """

    id: int
    kategorie: str
    name: str
    anschrift: str
    km: float
    fahrten: int

    @property
    def ist_wohnung(self) -> bool:
        """
        Ob die Zeile die Wohnung aus den Einstellungen ist.
        """
        return self.kategorie == KATEGORIE_WOHNUNG


def _schluessel(text: str) -> str:
    return text.split("\n", 1)[0].strip().casefold()


def zaehle_ziele(db: Database) -> Counter[str]:
    """
    Zaehlt die erste Zeile jedes Fahrtziels, ohne Gross- und Kleinschreibung.
    """
    return Counter(_schluessel(trip.destination) for trip in db.get_all_trips_ordered() if trip.destination)


def adressliste(db: Database, wohnung_name: str = "Wohnung") -> list[Adresse]:
    """
    Alle Adressen mit der Wohnung vorneweg, danach nach Kategorie und Name.

    Args:
        db: Die Datenbank des Fahrtenbuchs.
        wohnung_name: Beschriftung der Wohnungszeile, die Oberflaeche uebersetzt sie.

    Returns:
        Die Zeilen des Adressbuchs mit der Zahl der Fahrten je Adresse.
    """
    ziele = zaehle_ziele(db)
    zeilen: list[Adresse] = []
    wohnung = db.get_setting(HOME_SETTING, "").strip()
    zeilen.append(Adresse(0, KATEGORIE_WOHNUNG, wohnung_name, wohnung, 0.0, 0))
    rang = {k: i for i, k in enumerate(KATEGORIEN)}
    eintraege = sorted(
        db.get_addresses(),
        key=lambda a: (rang.get(str(a.get("category")), len(rang)), str(a.get("name") or "").casefold()),
    )
    for a in eintraege:
        name = str(a.get("name") or "")
        zeilen.append(
            Adresse(
                id=int(a["id"]),
                kategorie=str(a.get("category") or ""),
                name=name,
                anschrift=str(a.get("address") or ""),
                km=float(a.get("km") or 0.0),
                fahrten=ziele[_schluessel(name)] if name.strip() else 0,
            )
        )
    return zeilen


def passt(adresse: Adresse, suche: str, kategorie_text: str = "") -> bool:
    """
    Ob die Adresse zur Suche passt. Jedes Wort muss in Name, Anschrift oder Kategorie stehen.
    """
    heuhaufen = f"{adresse.name} {adresse.anschrift} {kategorie_text}".casefold()
    return all(wort in heuhaufen for wort in suche.casefold().split())


def speichere(db: Database, adresse_id: int, kategorie: str, name: str, anschrift: str, km: float) -> int:
    """
    Legt eine Adresse an (Kennung 0) oder aendert sie. Die Wohnung geht in die Einstellung.

    Returns:
        Die Kennung der gespeicherten Adresse, bei der Wohnung 0.
    """
    if kategorie == KATEGORIE_WOHNUNG:
        db.set_setting(HOME_SETTING, anschrift.strip())
        return 0
    if adresse_id > 0:
        db.update_address(adresse_id, name.strip(), anschrift.strip(), km, kategorie)
        return adresse_id
    return db.add_address(kategorie, name.strip(), anschrift.strip(), km)
