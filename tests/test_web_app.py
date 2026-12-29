"""Die Routen der Web-Oberflaeche, gegen eine echte Arbeitskopie."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

pytest.importorskip("fasthtml")

from starlette.testclient import TestClient  # noqa: E402

from christo.models.vehicle import Vehicle  # noqa: E402
from christo.services.database import Database  # noqa: E402
from christo.services.fahrtenbuch import Fahrtenbuch  # noqa: E402
from christo.services.holiday_service import HolidayService  # noqa: E402
from christo.web.app import create_app  # noqa: E402
from christo.web.workspace import prepare  # noqa: E402
from tests.conftest import make_trip  # noqa: E402

VERWEIS = re.compile(r'<(?:link|script)\b[^>]*?(?:href|src)="([^"]+)"')
GEAENDERT = "datenGeaendert"


@pytest.fixture
def client(tmp_path: Path, vehicle: Vehicle) -> Iterator[TestClient]:
    quelle = tmp_path / "Kompaktkombi"
    quelle.mkdir()
    fb = Fahrtenbuch.create(quelle, vehicle)
    fb.database.add_trip(make_trip("2024-05-02", 50, destination="Kunde Nord", purpose="Projektbesprechung"))
    fb.database.add_trip(make_trip("2024-05-11", 20, business=False, destination="Badesee", purpose="Ausflug"))
    fb.database.add_trip(make_trip("2024-06-04", 30, destination="Werkstatt", purpose="Inspektion"))
    fb.database.add_blacklist_entry("2024-05-20", "Urlaub")
    fb.close()
    kopie = prepare(quelle)
    with TestClient(create_app(kopie), base_url="http://127.0.0.1:5056") as client:
        client.quelle = quelle  # type: ignore[attr-defined]
        client.kopie = kopie.path  # type: ignore[attr-defined]
        yield client


def _db(client: TestClient) -> Database:
    db = Database(client.kopie)  # type: ignore[attr-defined]
    db.open()
    return db


def _fahrten(client: TestClient, jahr: int = 2024, monat: int = 5) -> list[dict[str, object]]:
    antwort = client.get(f"/api/fahrten?jahr={jahr}&monat={monat}")
    assert antwort.status_code == 200
    daten = json.loads(antwort.text)
    assert isinstance(daten, list)
    return daten


def _erste_id(client: TestClient) -> int:
    return int(str(_fahrten(client)[0]["id"]))


# --- Geruest ---------------------------------------------------------------------------


def test_start_redirects_to_a_month(client: TestClient) -> None:
    antwort = client.get("/", follow_redirects=False)
    assert antwort.status_code == 303
    assert antwort.headers["location"].startswith("/fahrten?jahr=")


def test_month_page_shows_vehicle_and_copy_note(client: TestClient) -> None:
    html = client.get("/fahrten?jahr=2024&monat=5").text
    assert "Mai 2024" in html
    assert "Kompaktkombi" in html
    assert "Kopie vom" in html


@pytest.mark.parametrize(
    "adresse",
    [
        "/fahrten?jahr=2024&monat=5",
        "/fahrten/jahr?jahr=2024",
        "/kalender?jahr=2024&monat=5",
        "/jahr?jahr=2024",
        "/blacklist",
        "/tagebuch",
        "/belege",
        "/arbeitszeit?jahr=2024",
        "/einstellungen",
    ],
)
def test_every_page_answers_and_links_only_local_assets(client: TestClient, adresse: str) -> None:
    antwort = client.get(adresse)
    assert antwort.status_code == 200, adresse
    # rel=canonical von FastHTML zeigt absolut auf den eigenen Server, das laedt nichts
    verweise = [v for v in VERWEIS.findall(antwort.text) if "127.0.0.1:5056" not in v]
    assert verweise
    for verweis in verweise:
        assert verweis.startswith("/"), f"externer Verweis: {verweis}"
        assert client.get(verweis).status_code == 200, verweis


def test_every_tab_is_reachable_from_every_page(client: TestClient) -> None:
    html = client.get("/fahrten?jahr=2024&monat=5").text
    for titel in ("Liste (Jahr)", "Kalender", "Jahr", "Blacklist", "Belege", "Arbeitszeit"):
        assert titel in html
    assert 'class="reiter gesperrt"' not in html


# --- Monats- und Jahresliste -----------------------------------------------------------


def test_month_data_is_json_for_the_table(client: TestClient) -> None:
    daten = _fahrten(client)
    assert [zeile["ziel"] for zeile in daten] == ["Kunde Nord", "Badesee"]
    assert daten[0]["datum"] == "02.05.2024"
    assert daten[0]["privatfahrt"] is False
    assert daten[1]["privatfahrt"] is True
    # Kuerzel wie in der TUI, Liter nur bei Tankfahrten
    assert (daten[0]["kat"], daten[1]["kat"]) == ("G", "P")
    assert daten[0]["liter"] == ""


def test_year_data_covers_every_month_and_names_it(client: TestClient) -> None:
    antwort = client.get("/api/fahrten?jahr=2024")
    daten = json.loads(antwort.text)
    assert [zeile["ziel"] for zeile in daten] == ["Kunde Nord", "Badesee", "Werkstatt"]
    assert daten[-1]["monat"] == "Juni 2024"


def test_overview_reports_the_month(client: TestClient) -> None:
    html = client.get("/uebersicht?jahr=2024&monat=5").text
    assert "km gesamt: 70" in html
    assert "privat: 20 (29 %)" in html
    # 70 von 1.500 km Monatskontingent, wie in der Statuszeile der TUI
    assert "Leasing: 1.500 (5 %)" in html
    assert "Plausibilitätsprüfung" in html


def test_overview_for_the_year_adds_the_other_months(client: TestClient) -> None:
    html = client.get("/uebersicht?jahr=2024&art=jahr").text
    assert "km gesamt: 100" in html
    assert "Leasing: 18.000 (1 %)" in html


# --- Bearbeiten ------------------------------------------------------------------------


def test_edit_dialog_is_prefilled(client: TestClient) -> None:
    html = client.get(f"/fahrten/{_erste_id(client)}/bearbeiten").text
    assert 'value="02.05.2024"' in html
    assert "Kunde Nord" in html


def test_saving_writes_into_the_copy_only(client: TestClient) -> None:
    fahrt_id = _erste_id(client)
    antwort = client.post(
        f"/fahrten/{fahrt_id}",
        data={
            "datum": "02.05.2024",
            "abfahrt": "07:15",
            "ankunft": "10:40",
            "ziel": "Kunde Süd, Beispielhausen",
            "zweck": "Schulung",
            "kategorie": "business",
            "km_anfang": "0",
            "km_geschaeftlich": "60",
            "km_privat": "0",
        },
    )
    assert antwort.status_code == 200
    assert antwort.headers.get("HX-Trigger") == GEAENDERT

    kopie = _db(client)
    gespeichert = kopie.get_trip_by_id(fahrt_id)
    kopie.close()
    assert gespeichert is not None
    assert (gespeichert.destination, gespeichert.km_business) == ("Kunde Süd, Beispielhausen", 60)

    quelle = Database(client.quelle)  # type: ignore[attr-defined]
    quelle.open()
    im_original = quelle.get_trip_by_id(fahrt_id)
    quelle.close()
    assert im_original is not None
    assert im_original.destination == "Kunde Nord"


def test_invalid_input_returns_the_dialog_with_the_error(client: TestClient) -> None:
    fahrt_id = _erste_id(client)
    antwort = client.post(f"/fahrten/{fahrt_id}", data={"datum": "", "kategorie": "business"})
    assert antwort.status_code == 200
    assert "HX-Trigger" not in antwort.headers
    assert "Bitte ein Datum eintragen." in antwort.text

    kopie = _db(client)
    unveraendert = kopie.get_trip_by_id(fahrt_id)
    kopie.close()
    assert unveraendert is not None and unveraendert.destination == "Kunde Nord"


def test_unknown_trip_gives_an_empty_dialog(client: TestClient) -> None:
    assert '<div id="dialog"></div>' in client.get("/fahrten/9999/bearbeiten").text


# --- Anlegen und Loeschen --------------------------------------------------------------


def test_new_trip_dialog_starts_at_the_last_km(client: TestClient) -> None:
    html = client.get("/fahrten/neu?jahr=2024&monat=7").text
    assert "Neue Fahrt" in html
    assert 'value="01.07.2024"' in html
    # Im Juli steht noch nichts, also zaehlt das Ende der letzten Fahrt davor (Juni: 10.100)
    assert 'value="10.100"' in html
    assert "/fahrten/neu?jahr=2024&amp;monat=7" in html


def test_new_trip_dialog_takes_the_day_from_the_calendar(client: TestClient) -> None:
    assert 'value="17.05.2024"' in client.get("/fahrten/neu?datum=2024-05-17").text


def test_creating_a_trip_adds_it_to_the_month(client: TestClient) -> None:
    antwort = client.post(
        "/fahrten/neu?jahr=2024&monat=5",
        data={
            "datum": "17.05.2024",
            "ziel": "Messe",
            "zweck": "Messeaufbau",
            "kategorie": "business",
            "km_anfang": "10.070",
            "km_geschaeftlich": "84",
            "km_privat": "0",
        },
    )
    assert antwort.status_code == 200
    assert antwort.headers.get("HX-Trigger") == GEAENDERT
    assert [z["zweck"] for z in _fahrten(client)] == ["Projektbesprechung", "Ausflug", "Messeaufbau"]


def test_creating_a_trip_with_errors_keeps_the_dialog(client: TestClient) -> None:
    vorher = len(_fahrten(client))
    antwort = client.post("/fahrten/neu?jahr=2024&monat=5", data={"datum": "32.05.2024", "kategorie": "business"})
    assert "HX-Trigger" not in antwort.headers
    assert "Dieses Datum gibt es nicht." in antwort.text
    assert len(_fahrten(client)) == vorher


def test_delete_asks_first_and_then_removes(client: TestClient) -> None:
    fahrt_id = _erste_id(client)
    frage = client.get(f"/fahrten/{fahrt_id}/loeschen")
    assert "Endgültig löschen" in frage.text
    assert "02.05.2024" in frage.text
    # Die Rueckfrage allein loescht nichts
    assert len(_fahrten(client)) == 2

    antwort = client.post(f"/fahrten/{fahrt_id}/loeschen")
    assert antwort.headers.get("HX-Trigger") == GEAENDERT
    assert [z["ziel"] for z in _fahrten(client)] == ["Badesee"]


def test_delete_warns_about_attached_documents(client: TestClient, tmp_path: Path) -> None:
    fahrt_id = _erste_id(client)
    db = _db(client)
    db.add_document(path="quittung.pdf", description="Tankbeleg", trip_id=fahrt_id)
    db.close()
    assert "Beleg" in client.get(f"/fahrten/{fahrt_id}/loeschen").text


# --- Kalender und Jahr -----------------------------------------------------------------


def test_calendar_shows_trips_holidays_and_blocked_days(client: TestClient) -> None:
    html = client.get("/kalender?jahr=2024&monat=5").text
    assert "Projektbesprechung" in html
    assert "Christi Himmelfahrt" in html  # 09.05.2024
    assert "gesperrt: Urlaub" in html
    assert "/fahrten/neu?datum=2024-05-17" in html


def test_year_view_shows_twelve_tiles_and_the_sum(client: TestClient) -> None:
    html = client.get("/jahr?jahr=2024").text
    for name in ("Januar", "Mai", "Juni", "Dezember"):
        assert name in html
    assert "km gesamt: 100" in html
    assert "/fahrten?jahr=2024&amp;monat=5" in html


# --- Blacklist -------------------------------------------------------------------------


def test_blacklist_lists_the_blocked_days(client: TestClient) -> None:
    daten = json.loads(client.get("/api/blacklist").text)
    assert [(z["datum"], z["grund"]) for z in daten] == [("20.05.2024", "Urlaub")]


def test_blacklist_entry_can_be_created_changed_and_deleted(client: TestClient) -> None:
    angelegt = client.post("/blacklist/neu", data={"datum": "03.06.2024", "grund": "Krank"})
    assert angelegt.headers.get("HX-Trigger") == GEAENDERT
    eintraege = json.loads(client.get("/api/blacklist").text)
    assert [z["grund"] for z in eintraege] == ["Urlaub", "Krank"]

    neue_id = int(str(eintraege[1]["id"]))
    assert "Krank" in client.get(f"/blacklist/{neue_id}/bearbeiten").text
    client.post(f"/blacklist/{neue_id}", data={"datum": "03.06.2024", "grund": "Krankenschein"})
    assert json.loads(client.get("/api/blacklist").text)[1]["grund"] == "Krankenschein"

    geloescht = client.post(f"/blacklist/{neue_id}/loeschen")
    assert geloescht.headers.get("HX-Trigger") == GEAENDERT
    assert len(json.loads(client.get("/api/blacklist").text)) == 1


def test_blacklist_entry_without_reason_is_rejected(client: TestClient) -> None:
    antwort = client.post("/blacklist/neu", data={"datum": "03.06.2024", "grund": ""})
    assert "HX-Trigger" not in antwort.headers
    assert "Bitte einen Grund eintragen" in antwort.text
    assert len(json.loads(client.get("/api/blacklist").text)) == 1


# --- Belege ----------------------------------------------------------------------------


def test_documents_list_marks_missing_files(client: TestClient) -> None:
    fahrt_id = _erste_id(client)
    db = _db(client)
    db.add_document(path="belege/quittung.txt", description="Tankbeleg", trip_id=fahrt_id)
    db.close()
    (client.quelle / "belege").mkdir(exist_ok=True)  # type: ignore[attr-defined]

    zeilen = json.loads(client.get("/api/belege").text)
    assert zeilen[0]["datei"] == "quittung.txt"
    assert zeilen[0]["vorhanden"] is False
    assert "1 Datei fehlt" in client.get("/belege").text

    (client.quelle / "belege" / "quittung.txt").write_text("Beleg", encoding="utf-8")  # type: ignore[attr-defined]
    assert json.loads(client.get("/api/belege").text)[0]["vorhanden"] is True


def test_document_is_served_from_the_original_folder(client: TestClient) -> None:
    fahrt_id = _erste_id(client)
    db = _db(client)
    doc_id = db.add_document(path="belege/quittung.txt", trip_id=fahrt_id)
    db.close()
    (client.quelle / "belege").mkdir(exist_ok=True)  # type: ignore[attr-defined]
    (client.quelle / "belege" / "quittung.txt").write_text("Beleg", encoding="utf-8")  # type: ignore[attr-defined]

    antwort = client.get(f"/belege/{doc_id}/datei")
    assert antwort.status_code == 200
    assert antwort.text == "Beleg"
    assert client.get("/belege/9999/datei").status_code == 404


# --- Arbeitszeit -----------------------------------------------------------------------


def test_worktimes_are_saved_and_cleared(client: TestClient) -> None:
    html = client.get("/arbeitszeit?jahr=2024").text
    assert "Arbeitszeit 2024" in html
    assert 'name="monat_5"' in html

    antwort = client.post("/arbeitszeit?jahr=2024", data={"monat_5": "142,5", "monat_6": ""})
    assert antwort.status_code == 200
    assert "Gespeichert." in antwort.text
    db = _db(client)
    assert {int(w["month"]): float(w["hours"]) for w in db.get_worktimes(2024)} == {5: 142.5}

    client.post("/arbeitszeit?jahr=2024", data={"monat_5": ""})
    assert db.get_worktimes(2024) == []
    db.close()


# --- Export ----------------------------------------------------------------------------


def test_export_delivers_a_file_per_format(client: TestClient) -> None:
    for wahl, endung in (("xlsx", ".xlsx"), ("json", ".json"), ("md", ".md")):
        antwort = client.get(f"/export?jahr=2024&monat=5&format={wahl}")
        assert antwort.status_code == 200, wahl
        assert antwort.content
        assert endung in antwort.headers["content-disposition"]
    inhalt = client.get("/export?jahr=2024&monat=5&format=json").json()
    assert json.dumps(inhalt, ensure_ascii=False).count("Kunde Nord") == 1


def test_year_export_covers_every_month(client: TestClient) -> None:
    antwort = client.get("/export?jahr=2024&format=md")
    assert "Werkstatt" in antwort.text
    assert "Kunde Nord" in antwort.text


def test_export_of_an_empty_month_says_so(client: TestClient) -> None:
    antwort = client.get("/export?jahr=2024&monat=2&format=md")
    assert antwort.status_code == 404
    assert "keine Fahrten" in antwort.text


# --- Einstellungen ---------------------------------------------------------------------

HX = {"HX-Request": "true"}


def _formularwerte(html: str) -> dict[str, str]:
    """Was ein Browser aus dem Einstellungsdialog abschicken wuerde."""
    werte: dict[str, str] = {}
    for tag in re.findall(r"<input[^>]*>", html):
        name = re.search(r'name="([^"]*)"', tag)
        if not name:
            continue
        wert = re.search(r'value="([^"]*)"', tag)
        if 'type="checkbox"' in tag:
            if "checked" in tag:
                werte[name.group(1)] = wert.group(1) if wert else "on"
            continue
        werte[name.group(1)] = wert.group(1) if wert else ""
    for name, inhalt in re.findall(r'<select[^>]*name="([^"]*)"[^>]*>(.*?)</select>', html, re.S):
        gewaehlt = re.search(r'<option[^>]*value="([^"]*)"[^>]*selected', inhalt)
        if gewaehlt:
            werte[name] = gewaehlt.group(1)
    return werte


def _speichern(client: TestClient, **aenderungen: str | None) -> object:
    """Schickt den Dialog mit den gespeicherten Werten ab, `None` nimmt ein Feld heraus."""
    werte = _formularwerte(client.get("/einstellungen", headers=HX).text)
    for name, wert in aenderungen.items():
        if wert is None:
            werte.pop(name, None)
        else:
            werte[name] = wert
    return client.post("/einstellungen", data=werte, headers=HX)


def test_settings_open_as_a_dialog_with_tabs(client: TestClient) -> None:
    html = client.get("/einstellungen", headers=HX).text
    assert html.startswith('<div id="dialog" class="dialog-hintergrund">')
    for titel in ("Fahrzeug", "Prüfung und Export", "Kategorien"):
        assert f">{titel}</button>" in html
    assert "Speichern (Strg+S)" in html and "Abbrechen (Esc)" in html
    # Nur der erste Reiter ist sichtbar, die anderen liegen schon im Formular
    seiten = re.findall(r"<div[^>]*dlg-seite[^>]*>", html)
    assert len(seiten) == 3
    assert [" hidden" in seite for seite in seiten] == [False, True, True]


def test_settings_called_directly_stand_over_the_trip_list(client: TestClient) -> None:
    html = client.get("/einstellungen").text
    assert 'data-ansicht="liste"' in html
    assert 'id="tabelle"' in html
    assert 'class="dialog-hintergrund"' in html


def test_settings_show_the_vehicle_and_save_it(client: TestClient) -> None:
    html = client.get("/einstellungen").text
    assert 'value="Testwagen"' in html
    assert 'value="01.01.2024"' in html

    antwort = _speichern(
        client,
        name="Kombi neu",
        end_date="31.12.2026",
        lease_km_per_month="2.000",
        consumption_l_100km="6,4",
    )
    assert antwort.headers.get("HX-Refresh") == "true"  # type: ignore[attr-defined]
    db = _db(client)
    fahrzeug = db.get_vehicle()
    db.close()
    assert (fahrzeug.name, fahrzeug.lease_km_per_month, fahrzeug.end_date) == ("Kombi neu", 2000, "2026-12-31")
    assert fahrzeug.consumption_l_100km == 6.4
    assert "Kombi neu" in client.get("/fahrten?jahr=2024&monat=5").text


def test_vehicle_errors_keep_the_input_and_save_nothing(client: TestClient) -> None:
    antwort = _speichern(client, start_date="01.01.2026", end_date="01.01.2025")
    html = antwort.text  # type: ignore[attr-defined]
    assert "Das Vertragsende liegt vor dem Beginn." in html
    assert 'class="dlg-reiter aktiv fehlerhaft"' in html
    assert 'value="01.01.2025"' in html
    db = _db(client)
    assert db.get_vehicle().end_date != "2025-01-01"
    db.close()


def test_check_settings_are_saved(client: TestClient) -> None:
    _speichern(client, federal_state="SN", check_ghost_trips="1")
    db = _db(client)
    assert db.get_setting("federal_state") == "SN"
    assert db.get_setting("check_ghost_trips") == "1"
    assert db.get_setting("export_include_prev_december") == "0"
    db.close()


def test_saving_unchanged_settings_writes_nothing(client: TestClient) -> None:
    db = _db(client)
    vorher = db.get_audit_info("vehicle", 1)
    db.close()
    _speichern(client)
    _speichern(client)
    db = _db(client)
    assert db.get_audit_info("vehicle", 1) == vorher
    db.close()


def test_categories_can_be_relabelled(client: TestClient) -> None:
    db = _db(client)
    kategorie = next(k for k in db.get_categories() if k["name"] == "business")
    db.close()
    kid = int(str(kategorie["id"]))
    _speichern(client, **{f"beschriftung_{kid}": "Dienstfahrt", f"farbe_{kid}": "#112233"})
    db = _db(client)
    neu = next(k for k in db.get_categories() if k["name"] == "business")
    db.close()
    assert neu["display_name"] == "Dienstfahrt"
    assert neu["color"] == "#112233"
    assert neu["counts_as_business"]
    assert "Dienstfahrt" in client.get(f"/fahrten/{_erste_id(client)}/bearbeiten").text


def test_a_used_category_cannot_be_deleted(client: TestClient) -> None:
    html = client.get("/einstellungen").text
    db = _db(client)
    business = next(k for k in db.get_categories() if k["name"] == "business")
    unbenutzt = next(k for k in db.get_categories() if k["name"] not in {"business", "private"})
    db.close()
    assert f"/einstellungen/kategorien/{business['id']}/loeschen" not in html
    assert f"/einstellungen/kategorien/{unbenutzt['id']}/loeschen" in html

    # Auch ein direkter Aufruf loescht keine Kategorie, die Fahrten verwenden
    antwort = client.post(f"/einstellungen/kategorien/{business['id']}/loeschen", headers=HX)
    assert "wird von Fahrten verwendet" in antwort.text

    antwort = client.post(f"/einstellungen/kategorien/{unbenutzt['id']}/loeschen", headers=HX)
    assert "Kategorie gelöscht." in antwort.text
    assert antwort.text.startswith('<div id="kategorienliste">')
    db = _db(client)
    names = {k["name"] for k in db.get_categories()}
    db.close()
    assert unbenutzt["name"] not in names
    assert "business" in names


def test_switches_show_the_defaults_the_checks_really_use(client: TestClient) -> None:
    html = client.get("/einstellungen").text

    def kasten(name: str) -> str:
        treffer = re.search(rf"<input[^>]*name=\"{name}\"[^>]*>", html)
        assert treffer, name
        return treffer.group(0)

    # Die Pruefung liest fuel_winter_tolerance mit Standard "1" - die Maske muss das zeigen,
    # sonst schaltet das erste Speichern die Toleranz unbemerkt ab.
    assert "checked" in kasten("fuel_winter_tolerance")
    assert "checked" not in kasten("check_ghost_trips")
    assert "checked" not in kasten("export_include_prev_december")


def test_saving_the_checks_keeps_a_ticked_switch(client: TestClient) -> None:
    _speichern(client)
    db = _db(client)
    assert db.get_setting("fuel_winter_tolerance") == "1"
    db.close()
    assert "checked" in re.search(  # type: ignore[union-attr]
        r"<input[^>]*name=\"fuel_winter_tolerance\"[^>]*>", client.get("/einstellungen").text
    ).group(0)


def test_unticking_a_switch_saves_it_off(client: TestClient) -> None:
    _speichern(client, fuel_winter_tolerance=None)
    db = _db(client)
    assert db.get_setting("fuel_winter_tolerance") == "0"
    db.close()


def test_worktimes_average_is_per_workday_of_the_filled_months(client: TestClient) -> None:
    # Die Spalte heisst "je Arbeitstag" - der Schnitt teilt durch die Arbeitstage der
    # erfassten Monate, nicht durch deren Anzahl
    client.post("/arbeitszeit?jahr=2024", data={"monat_1": "100", "monat_2": "200"})
    html = client.get("/arbeitszeit?jahr=2024").text
    feiertage = HolidayService(_db(client).get_setting("federal_state", "BB"))
    tage = feiertage.count_workdays_in_month(2024, 1) + feiertage.count_workdays_in_month(2024, 2)
    assert "2 erfasst" in html
    assert f"Ø {300 / tage:.2f}".replace(".", ",") in html
    assert "Ø 150,00" not in html


def test_extra_fields_carry_their_own_heading(client: TestClient) -> None:
    # Ohne <summary> zeigt der Browser sein eigenes Wort "Details" statt der Beschriftung
    html = client.get(f"/fahrten/{_erste_id(client)}/bearbeiten").text
    assert "<summary" in html
    assert "Tanken und Hin- und Rückfahrt" in html


def test_the_tank_headroom_shows_ten_percent_and_saves_a_new_value(client: TestClient) -> None:
    html = client.get("/einstellungen", headers=HX).text
    assert re.search(r'name="tank_overfill_percent"[^>]*value="10"', html) or re.search(
        r'value="10"[^>]*name="tank_overfill_percent"', html
    )
    assert "ab 20 % einen Fehler" in html
    _speichern(client, tank_overfill_percent="7,5")
    db = _db(client)
    assert db.get_setting("tank_overfill_percent") == "7.5"
    db.close()


def test_a_tank_headroom_outside_zero_to_twenty_is_refused(client: TestClient) -> None:
    antwort = _speichern(client, tank_overfill_percent="25")
    assert "Eine Zahl von 0 bis 20 eintragen." in antwort.text  # type: ignore[attr-defined]
    db = _db(client)
    assert db.get_setting("tank_overfill_percent", "") == ""
    db.close()


def test_knopf_aktueller_monat_springt_in_den_vertrag(client: TestClient) -> None:
    # Vertrag 2024 im Testfahrzeug, heute liegt danach: Ziel ist Dezember 2024
    html = client.get("/fahrten?jahr=2024&monat=5").text
    assert '<a href="/fahrten?jahr=2024&amp;monat=12" class="heute"' in html
    jahresseite = client.get("/jahr?jahr=2023").text
    assert "Aktuelles Jahr" in jahresseite


def test_belege_haben_zwei_unterreiter(client: TestClient) -> None:
    html = client.get("/belege").text
    assert "Offen (0)" in html and "Zugeordnet (0)" in html
    assert '<div hidden id="teil-zugeordnet"' in html
    assert '<div hidden id="teil-offen"' not in html
    html = client.get("/belege?teil=zugeordnet").text
    assert 'data-teil="zugeordnet" class="unterreiter aktiv"' in html


def test_api_belege_zugeordnet_laesst_offene_weg(client: TestClient) -> None:
    alle = client.get("/api/belege").json()
    zugeordnet = client.get("/api/belege?teil=zugeordnet").json()
    assert all(z["art"] != "offen" for z in zugeordnet)
    assert len(zugeordnet) == len([z for z in alle if z["art"] != "offen"])


def test_kalender_zeigt_die_tankmenge(client: TestClient) -> None:
    db = _db(client)
    db.add_trip(make_trip("2024-05-15", 12, destination="Tankstelle", purpose="Tanken"))
    fahrt = next(t for t in db.get_trips_for_month(2024, 5) if t.purpose == "Tanken")
    fahrt.category = "fuel_private"
    fahrt.fuel_liters = 44.68
    db.update_trip(fahrt.id, fahrt)
    html = client.get("/kalender?jahr=2024&monat=5").text
    assert '<span class="kalendertag-liter tankfarbe">44,68 L</span>' in html


def test_adressbuch_hat_einen_eigenen_reiter_und_steht_im_fahrtdialog(client: TestClient) -> None:
    db = _db(client)
    db.add_address("shopping", "Equiva Rüdersdorf", "Ernst-Thälmann-Straße 12", 22)
    db.add_trip(make_trip("2024-05-20", 44, destination="Equiva Rüdersdorf\nErnst-Thälmann-Straße 12"))
    assert 'data-ansicht="adressen"' in client.get("/adressen").text
    assert "reiter=adressen" not in client.get("/einstellungen", headers=HX).text
    zeilen = client.get("/api/adressen").json()
    assert zeilen[0]["id"] == "wohnung"
    equiva = next(z for z in zeilen if z["name"] == "Equiva Rüdersdorf")
    assert (equiva["kategorie"], equiva["km"], equiva["fahrten"]) == ("Einkaufen", "22", 1)
    dialog = client.get("/fahrten/neu").text
    assert "Einkaufen: Equiva Rüdersdorf (22 km)" in dialog
    assert 'data-km="22"' in dialog


def test_adressen_anlegen_aendern_loeschen(client: TestClient) -> None:
    db = _db(client)
    bleibt = db.add_address("shopping", "Netto", "Beispielort", 1)
    weg = db.add_address("restaurant", "Alt", "Irgendwo", 5)
    antwort = client.post("/adressen/neu", data={"kategorie": "customer", "name": "", "km": "x"}, headers=HX)
    assert "Bitte einen Namen eintragen." in antwort.text
    assert "keine gültige Zahl" in antwort.text
    client.post(
        "/adressen/neu",
        data={"kategorie": "customer", "name": "Kunde Süd", "adresse": "Markkleeberg", "km": "130"},
        headers=HX,
    )
    client.post(
        f"/adressen/{bleibt}",
        data={"kategorie": "other", "name": "Netto", "adresse": "Beispielort", "km": "2,5"},
        headers=HX,
    )
    client.post(f"/adressen/{weg}/loeschen", headers=HX)
    adressen = {(a["category"], a["name"]): a["km"] for a in _db(client).get_addresses()}
    assert adressen == {("other", "Netto"): 2.5, ("customer", "Kunde Süd"): 130.0}


def test_wohnung_wird_im_adressbuch_gepflegt(client: TestClient) -> None:
    assert "Wohnung bearbeiten" in client.get("/adressen/wohnung/bearbeiten", headers=HX).text
    client.post("/adressen/wohnung", data={"adresse": "Musterweg 1"}, headers=HX)
    db = _db(client)
    assert db.get_setting("home_address") == "Musterweg 1"
    db.close()


def test_address_page_offers_the_category_filter_like_the_tui(client: TestClient) -> None:
    html = client.get("/adressen").text
    assert 'id="kategoriefilter"' in html
    assert ">Alle Kategorien<" in html
    assert ">Tankstellen<" in html
    # Die Farbe des Etiketts haengt am Schluessel, nicht am uebersetzten Titel
    zeilen = client.get("/api/adressen").json()
    assert zeilen[0]["art"] == "home"
    assert all("meiste" in z for z in zeilen)


def test_own_static_files_carry_a_version_so_the_browser_reloads_them(client: TestClient) -> None:
    html = client.get("/adressen").text
    assert re.search(r"christo-web\.css\?v=\d+", html)
    assert re.search(r"christo-web\.js\?v=\d+", html)


@pytest.mark.parametrize(
    "pfad",
    ["/einstellungen", "/adressen/neu", "/blacklist/neu?jahr=2025&monat=1", "/fahrten/neu?datum=2025-01-15"],
)
def test_every_dialog_has_the_same_title_bar_with_a_close_cross(client: TestClient, pfad: str) -> None:
    html = client.get(pfad, headers=HX).text
    assert 'class="dialog-titel"' in html
    assert 'class="dialog-schliessen"' in html
    assert "Abbrechen (Esc)" in html


def test_header_links_info_github_and_imprint_next_to_the_settings(client: TestClient) -> None:
    html = client.get("/adressen").text
    assert 'class="kopflinks"' in html
    assert 'aria-label="Impressum"' in html
    assert 'hx-get="/info"' in html
    assert "https://github.com/michaelblaess/christophorus" in html
    assert "https://www.michaelblaess.de/impressum/" in html


def test_info_dialog_shows_version_license_and_disclaimer(client: TestClient) -> None:
    from christo import __version__

    html = client.get("/info", headers=HX).text
    assert f"Christophorus {__version__}" in html
    assert "Apache-2.0" in html
    assert "Nutzung auf eigene Verantwortung" in html
    assert 'class="dialog-schliessen"' in html
    # Direkt aufgerufen steht der Dialog ueber einer ganzen Seite
    assert 'class="app"' in client.get("/info").text or "data-ansicht" in client.get("/info").text


@pytest.mark.parametrize(
    "pfad", ["/jahr?jahr=2026&monat=1", "/adressen?jahr=2026&monat=1", "/fahrten/jahr?jahr=2026&monat=1"]
)
def test_tabs_carry_the_month_through_year_and_timeless_views(client: TestClient, pfad: str) -> None:
    # Vorher: aus Januar 2026 wurde ueber "Jahr" ein Dezember 2026, ueber "Adressen" ein Dezember 2025
    html = client.get(pfad).text
    assert 'href="/kalender?jahr=2026&amp;monat=1"' in html
    assert 'href="/fahrten?jahr=2026&amp;monat=1"' in html


def test_year_day_bars_explain_the_trips_in_their_tooltip(client: TestClient) -> None:
    from datetime import date

    from christo.models.trip import Trip
    from christo.web.views.year import _tooltip

    fahrt = Trip(
        date="2026-03-14",
        time_from="09:00",
        time_to="12:00",
        destination="Pferdehof\nVehlefanzer Str.",
        purpose="Hoffahrt",
        km_start=0,
        km_end=150,
        km_private=150,
        category="private",
    )
    text = _tooltip(date(2026, 3, 14), [fahrt])
    assert text.splitlines()[0] == "Sa 14.03.2026: 150 km, 1 Fahrt"
    assert "09:00-12:00 · Pferdehof · Hoffahrt · 150 km privat" in text
    assert _tooltip(date(2026, 3, 15), []) == "So 15.03.2026: keine Fahrt"


def test_htmx_does_not_delay_the_dialog_class(client: TestClient) -> None:
    js = client.get("/static/christo-web.js").text
    assert "htmx.config.attributesToSettle = []" in js


def test_year_tiles_count_only_findings_of_their_own_year(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from christo.web.context import Context

    # Die Pruefung laeuft ueber das ganze Fahrtenbuch: Befunde aus 2026 duerfen nicht
    # auf den Kacheln von 2025 landen
    befunde = [
        SimpleNamespace(month_key=(2026, 1)),
        SimpleNamespace(month_key=(2025, 12)),
        SimpleNamespace(month_key=None),
    ]
    ctx = object.__new__(Context)
    monkeypatch.setattr(ctx, "issues", lambda jahr: befunde, raising=False)
    assert ctx.befunde_je_monat(2025) == {12: 1}
    assert ctx.befunde_je_monat(2026) == {1: 1}
