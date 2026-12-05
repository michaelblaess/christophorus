"""Geschaeftsessen werden mit und ohne Umlaut erkannt - die TUI schlaegt "Geschäftsessen" vor."""

from christo.models.trip import is_business_meal


def test_umlaut_und_ersatzschreibung_zaehlen() -> None:
    assert is_business_meal("Geschäftsessen")
    assert is_business_meal("Geschaeftsessen mit Kunde")
    assert is_business_meal("GESCHÄFTSESSEN")


def test_andere_zwecke_zaehlen_nicht() -> None:
    assert not is_business_meal("Abstimmung Projekt")
    assert not is_business_meal("")
    assert not is_business_meal(None)
