"""Die Routen der Weboberflaeche.

Jeder Reiter ist eine eigene Adresse, die Dialoge kommen als HTMX-Fragmente zurueck. Die
Inhalte selbst stehen in `views/`, das Geruest in `layout.py`, der Zustand in `context.py`.
Alles laeuft gegen das Fahrtenbuch oder eine Arbeitskopie davon (siehe `workspace.py`), es
wird nichts aus dem Netz geladen.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from fasthtml.common import (
    Div,
    FileResponse,
    Mount,
    RedirectResponse,
    Request,
    Response,
    StaticFiles,
    fast_app,
    to_xml,
)
from starlette.datastructures import UploadFile

from christo.services import document_store
from christo.services.adressbuch import KATEGORIE_WOHNUNG, Adresse
from christo.services.adressbuch import speichere as speichere_adresse
from christo.services.formatting import FUEL_DECIMALS_SETTING, format_km, fuel_decimals, iso_to_de
from christo.services.plausibility import TANK_OVERFILL_ERROR_PERCENT, TANK_OVERFILL_SETTING
from christo.web import export as export_dienst
from christo.web.context import Context, Monat
from christo.web.forms import (
    FELDER,
    DiaryForm,
    TripForm,
    form_from_trip,
    read_blacklist_form,
    read_diary_form,
    read_form,
    read_vehicle_form,
    read_worktimes,
    trip_from_form,
)
from christo.web.herkunft import NurEigeneOberflaeche
from christo.web.layout import HEADERS, pfad, seite
from christo.web.views import (
    abgleich,
    addresses,
    auswertungen,
    calendar_view,
    diary,
    documents,
    info,
    receipts,
    settings,
    worktimes,
)
from christo.web.views import blacklist as blacklist_view
from christo.web.views import trips as trips_view
from christo.web.views import year as year_view
from christo.web.workspace import Workspace

FT = Any
STATIC = Path(__file__).resolve().parent / "static"
# Der Browser laedt nach jeder Aenderung Tabelle und Uebersicht neu
GEAENDERT = {"HX-Trigger": "datenGeaendert"}
# Nur Belege: Tabelle und Zaehler neu, die Seite selbst (und ein offener Dialog) bleibt stehen
BELEGE_GEAENDERT = {"HX-Trigger": "belegeGeaendert"}
# Notiz gespeichert, der Fahrtdialog geht sofort auf: neu laden, sobald er zu ist
NOTIZ_GEAENDERT = {"HX-Trigger": "notizGeaendert"}
LEERER_DIALOG = '<div id="dialog"></div>'


def _antwort(html: str, headers: dict[str, str] | None = None) -> Response:
    return Response(html, media_type="text/html; charset=utf-8", headers=headers)


def _json(daten: list[dict[str, object]]) -> Response:
    return Response(json.dumps(daten, ensure_ascii=False), media_type="application/json; charset=utf-8")


def _json_wert(daten: dict[str, object]) -> Response:
    return Response(json.dumps(daten), media_type="application/json")


def _html(baustein: FT) -> str:
    """Ein Baustein als HTML, fuer Antworten mit eigenem Kopf (HX-Trigger)."""
    return str(to_xml(baustein))


def create_app(workspace: Workspace) -> Any:
    """Baut die Anwendung fuer ein Fahrtenbuch oder eine Arbeitskopie."""
    ctx = Context(workspace)

    app, rt = fast_app(default_hdrs=False, pico=False, hdrs=HEADERS, htmlkw={"lang": "de"})
    # Vor die Sammelroute von FastHTML, die sonst /static/... abfaengt
    app.router.routes.insert(0, Mount("/static", app=StaticFiles(directory=STATIC), name="static"))
    app.add_middleware(NurEigeneOberflaeche)

    def zeitraum(jahr: int, monat: int) -> Monat:
        """Der angefragte Zeitraum, mit dem Standardmonat als Rueckfall."""
        if jahr > 0 and 1 <= monat <= 12:
            return Monat(jahr=jahr, monat=monat)
        standard = ctx.standardmonat()
        return Monat(jahr=jahr, monat=standard.monat) if jahr > 0 else standard

    def kategorienamen() -> set[str]:
        return {name for _, name in ctx.kategorien()}

    # --- Seiten -----------------------------------------------------------------------

    @rt("/")
    def index() -> RedirectResponse:
        return RedirectResponse(pfad("liste", ctx.standardmonat()), status_code=303)

    @rt("/fahrten")
    def fahrten(jahr: int = 0, monat: int = 0) -> tuple[FT, ...]:
        gewaehlt = zeitraum(jahr, monat)
        return seite(ctx, "liste", gewaehlt, trips_view.tabellenpanel(), trips_view.uebersicht(ctx, gewaehlt))

    @rt("/fahrten/jahr")
    def fahrten_jahr(jahr: int = 0, monat: int = 0) -> tuple[FT, ...]:
        gewaehlt = zeitraum(jahr, monat)
        return seite(
            ctx,
            "jahresliste",
            gewaehlt,
            trips_view.tabellenpanel(),
            trips_view.uebersicht(ctx, gewaehlt, jahresmodus=True),
        )

    @rt("/kalender")
    def kalender(jahr: int = 0, monat: int = 0) -> tuple[FT, ...]:
        gewaehlt = zeitraum(jahr, monat)
        return seite(
            ctx,
            "kalender",
            gewaehlt,
            calendar_view.ansicht(ctx, gewaehlt),
            trips_view.uebersicht(ctx, gewaehlt),
        )

    @rt("/jahr")
    def jahr_seite(jahr: int = 0, monat: int = 0) -> tuple[FT, ...]:
        gewaehlt = zeitraum(jahr, monat)
        return seite(ctx, "jahr", gewaehlt, year_view.ansicht(ctx, gewaehlt))

    @rt("/blacklist")
    def blacklist_seite(jahr: int = 0, monat: int = 0) -> tuple[FT, ...]:
        gewaehlt = zeitraum(jahr, monat)
        return seite(ctx, "blacklist", gewaehlt, blacklist_view.tabellenpanel(), blacklist_view.uebersicht(ctx))

    @rt("/tagebuch", methods=["GET"])
    def tagebuch_seite(jahr: int = 0, monat: int = 0) -> tuple[FT, ...]:
        return seite(ctx, "tagebuch", zeitraum(jahr, monat), diary.tabellenpanel(), diary.uebersicht(ctx))

    @rt("/tagebuch/uebersicht")
    def tagebuch_uebersicht() -> FT:
        return diary.uebersicht(ctx)

    @rt("/adressen")
    def adressen_seite(jahr: int = 0, monat: int = 0) -> tuple[FT, ...]:
        gewaehlt = zeitraum(jahr, monat)
        return seite(ctx, "adressen", gewaehlt, addresses.tabellenpanel(), addresses.uebersicht(ctx))

    @rt("/belege")
    def belege_seite(jahr: int = 0, monat: int = 0, teil: str = "offen") -> tuple[FT, ...]:
        gewaehlt = zeitraum(jahr, monat)
        return seite(
            ctx,
            "belege",
            gewaehlt,
            *documents.unterreiter(ctx, receipts.eingang(ctx), teil),
        )

    @rt("/arbeitszeit", methods=["GET"])
    def arbeitszeit_seite(jahr: int = 0, monat: int = 0) -> tuple[FT, ...]:
        gewaehlt = zeitraum(jahr, monat)
        return seite(ctx, "arbeitszeit", gewaehlt, worktimes.ansicht(ctx, gewaehlt))

    @rt("/arbeitszeit", methods=["POST"])
    async def arbeitszeit_speichern(request: Request, jahr: int = 0) -> FT:
        gewaehlt = zeitraum(jahr, 0)
        rohdaten = await request.form()
        db = ctx.db()
        for monat, stunden in read_worktimes({k: str(v) for k, v in rohdaten.items()}).items():
            if stunden > 0:
                db.save_worktime(gewaehlt.jahr, monat, stunden)
            else:
                db.delete_worktime(gewaehlt.jahr, monat)
        return worktimes.ansicht(ctx, gewaehlt, gespeichert=True)

    @rt("/abgleich", methods=["GET"])
    def abgleich_seite(jahr: int = 0, monat: int = 0) -> tuple[FT, ...]:
        gewaehlt = zeitraum(jahr, monat)
        return seite(ctx, "abgleich", gewaehlt, abgleich.ansicht(ctx, gewaehlt))

    @rt("/auswertungen", methods=["GET"])
    def auswertungen_seite(jahr: int = 0, monat: int = 0) -> tuple[FT, ...]:
        gewaehlt = zeitraum(jahr, monat)
        return seite(ctx, "auswertungen", gewaehlt, auswertungen.ansicht(ctx, gewaehlt))

    @rt("/abgleich/ausblenden", methods=["POST"])
    def abgleich_ausblenden(jahr: int, kennung: str) -> FT:
        abgleich.setze_ausgeblendet(ctx, kennung, True)
        return abgleich.ansicht(ctx, zeitraum(jahr, 0))

    @rt("/abgleich/einblenden", methods=["POST"])
    def abgleich_einblenden(jahr: int, kennung: str) -> FT:
        abgleich.setze_ausgeblendet(ctx, kennung, False)
        return abgleich.ansicht(ctx, zeitraum(jahr, 0))

    # --- Tabellendaten ----------------------------------------------------------------

    @rt("/api/fahrten")
    def api_fahrten(jahr: int, monat: int = 0) -> Response:
        return _json(trips_view.zeilen(ctx, jahr, monat if 1 <= monat <= 12 else None))

    @rt("/api/blacklist")
    def api_blacklist() -> Response:
        return _json(blacklist_view.zeilen(ctx))

    @rt("/api/tagebuch")
    def api_tagebuch() -> Response:
        return _json(diary.zeilen(ctx))

    @rt("/api/adressen")
    def api_adressen() -> Response:
        return _json(addresses.zeilen(ctx))

    @rt("/api/belege")
    def api_belege(teil: str = "") -> Response:
        zeilen = documents.zeilen(ctx)
        if teil == "zugeordnet":
            zeilen = [z for z in zeilen if z["art"] != "offen"]
        return _json(zeilen)

    @rt("/api/info")
    def api_info() -> Response:
        # Damit die TUI erkennt, ob ein laufender Server dasselbe Fahrtenbuch zeigt
        return _json_wert({"quelle": str(ctx.workspace.source), "kopie": ctx.workspace.is_copy})

    @rt("/api/stand")
    def api_stand() -> Response:
        # Steigt, sobald eine andere Verbindung schreibt - die TUI oder ein anderer Thread
        return _json_wert({"stand": ctx.stand()})

    @rt("/uebersicht")
    def uebersicht_route(jahr: int, monat: int = 0, art: str = "") -> FT:
        jahresmodus = art == "jahr" or not 1 <= monat <= 12
        return trips_view.uebersicht(ctx, Monat(jahr=jahr, monat=monat or 1), jahresmodus=jahresmodus)

    # --- Fahrt anlegen, bearbeiten, loeschen ------------------------------------------

    @rt("/fahrten/neu", methods=["GET"])
    def neue_fahrt(
        jahr: int = 0,
        monat: int = 0,
        datum: str = "",
        beleg: int = 0,
        kategorie: str = "",
        ziel: str = "",
        zweck: str = "",
    ) -> FT:
        gewaehlt = zeitraum(jahr, monat)
        quelle = _offener_beleg(beleg)
        uhrzeit = ""
        if quelle is not None:
            hinweis = receipts.datumshinweis(quelle)
            if hinweis is not None:
                datum, uhrzeit = hinweis.date, hinweis.time
        if datum:
            try:
                tag = date.fromisoformat(datum)
                gewaehlt = Monat(jahr=tag.year, monat=tag.month)
            except ValueError:
                datum = ""
        form = _leeres_formular(gewaehlt, datum)
        if quelle is not None:
            form.values["abfahrt"] = uhrzeit
            form.values["kategorie"] = _kategorie_zum_ordner(receipts.ordner(quelle))
            # Liter vom Bon, sofern sie am Beleg stehen
            liter = quelle.get("fuel_liters")
            if liter:
                form.values["tankliter"] = f"{float(str(liter)):.2f}".replace(".", ",")
        # Vorbelegung aus dem Abgleich: nur bekannte Kategorien, Texte wie uebergeben
        if kategorie in kategorienamen():
            form.values["kategorie"] = kategorie
        if ziel:
            form.values["ziel"] = ziel
        if zweck:
            form.values["zweck"] = zweck
        return trips_view.dialog(ctx, form, None, gewaehlt, beleg=quelle)

    def _fahrt_zur_notiz(notiz: dict[str, Any]) -> FT:
        """Der Dialog einer neuen Fahrt am Tag der Notiz, mit der Notiz als Merkzettel."""
        iso = str(notiz["date"])
        monat = _monat_der_fahrt(iso)
        return trips_view.dialog(ctx, _leeres_formular(monat, iso), None, monat, notiz=notiz)

    @rt("/fahrten/neu", methods=["POST"])
    async def fahrt_anlegen(request: Request, jahr: int = 0, monat: int = 0) -> FT | Response:
        gewaehlt = zeitraum(jahr, monat)
        rohdaten = await request.form()
        form = read_form({name: str(rohdaten.get(name, "")) for name in FELDER}, kategorienamen())
        roh_beleg = str(rohdaten.get("beleg", ""))
        quelle = _offener_beleg(int(roh_beleg)) if roh_beleg.isdigit() else None
        roh_notiz = str(rohdaten.get("notiz", ""))
        notiz = ctx.db().get_diary_entry(int(roh_notiz)) if roh_notiz.isdigit() else None
        if form.valid:
            try:
                neue_id = ctx.db().add_trip(trip_from_form(form, trip_id=0))
            except (ValueError, RuntimeError) as fehler:
                form.errors["speichern"] = str(fehler)
            else:
                if quelle is not None:
                    ctx.db().assign_document(int(quelle["id"]), trip_id=neue_id)
                if notiz is not None:
                    ctx.db().link_diary_trip(int(notiz["id"]), neue_id)
                return _antwort(LEERER_DIALOG, GEAENDERT)
        return trips_view.dialog(ctx, form, None, gewaehlt, beleg=quelle, notiz=notiz)

    @rt("/fahrten/{trip_id:int}/bearbeiten")
    def bearbeiten(trip_id: int) -> FT:
        trip = ctx.db().get_trip_by_id(trip_id)
        if trip is None:
            return Div(id="dialog")
        return trips_view.dialog(ctx, form_from_trip(trip), trip, _monat_der_fahrt(trip.date))

    @rt("/fahrten/{trip_id:int}", methods=["POST"])
    async def speichern(trip_id: int, request: Request) -> FT | Response:
        trip = ctx.db().get_trip_by_id(trip_id)
        if trip is None:
            return Div(id="dialog")
        rohdaten = await request.form()
        form = read_form({name: str(rohdaten.get(name, "")) for name in FELDER}, kategorienamen())
        if form.valid:
            try:
                ctx.db().update_trip(trip_id, trip_from_form(form, trip_id))
            except (ValueError, RuntimeError) as fehler:
                form.errors["speichern"] = str(fehler)
            else:
                return _antwort(LEERER_DIALOG, GEAENDERT)
        return trips_view.dialog(ctx, form, trip, _monat_der_fahrt(trip.date))

    @rt("/fahrten/{trip_id:int}/loeschen", methods=["GET"])
    def loeschen_fragen(trip_id: int) -> FT:
        trip = ctx.db().get_trip_by_id(trip_id)
        if trip is None:
            return Div(id="dialog")
        return trips_view.loeschdialog(ctx, trip)

    @rt("/fahrten/{trip_id:int}/loeschen", methods=["POST"])
    def loeschen(trip_id: int) -> Response:
        if ctx.db().get_trip_by_id(trip_id) is not None:
            ctx.db().delete_trip(trip_id)
        return _antwort(LEERER_DIALOG, GEAENDERT)

    # --- Tagebuch ---------------------------------------------------------------------

    @rt("/tagebuch/neu", methods=["GET"])
    def neue_notiz() -> FT:
        return diary.dialog(ctx, DiaryForm(datum=f"{date.today():%d.%m.%Y}"))

    @rt("/tagebuch/neu", methods=["POST"])
    async def notiz_anlegen(request: Request) -> FT | Response:
        rohdaten = await request.form()
        form = read_diary_form({k: str(v) for k, v in rohdaten.items()})
        if not form.valid:
            return diary.dialog(ctx, form)
        neue_id = ctx.db().add_diary_entry(form.datum_iso, form.text, form.odometer, form.erledigt)
        return _nach_notiz(neue_id, str(rohdaten.get("weiter", "")))

    @rt("/tagebuch/{entry_id:int}/bearbeiten")
    def notiz_bearbeiten(entry_id: int) -> FT:
        notiz = ctx.db().get_diary_entry(entry_id)
        if notiz is None:
            return Div(id="dialog")
        form = DiaryForm(
            datum=iso_to_de(str(notiz["date"])),
            text=str(notiz["text"]),
            km_stand=format_km(int(notiz["odometer"])) if notiz["odometer"] is not None else "",
            erledigt=bool(notiz["done"]),
        )
        return diary.dialog(ctx, form, notiz)

    @rt("/tagebuch/{entry_id:int}", methods=["POST"])
    async def notiz_speichern(entry_id: int, request: Request) -> FT | Response:
        notiz = ctx.db().get_diary_entry(entry_id)
        if notiz is None:
            return Div(id="dialog")
        rohdaten = await request.form()
        form = read_diary_form({k: str(v) for k, v in rohdaten.items()})
        if not form.valid:
            return diary.dialog(ctx, form, notiz)
        ctx.db().update_diary_entry(entry_id, form.datum_iso, form.text, form.odometer, form.erledigt)
        return _nach_notiz(entry_id, str(rohdaten.get("weiter", "")))

    @rt("/tagebuch/{entry_id:int}/loeschen", methods=["POST"])
    def notiz_loeschen(entry_id: int) -> Response:
        ctx.db().delete_diary_entry(entry_id)
        return _antwort(LEERER_DIALOG, GEAENDERT)

    def _nach_notiz(entry_id: int, weiter: str) -> Response:
        """Nach dem Speichern: Dialog zu, oder gleich weiter zur Fahrt."""
        notiz = ctx.db().get_diary_entry(entry_id)
        if weiter == "fahrt" and notiz is not None:
            return _antwort(_html(_fahrt_zur_notiz(notiz)), NOTIZ_GEAENDERT)
        return _antwort(LEERER_DIALOG, GEAENDERT)

    # --- Sperrtage --------------------------------------------------------------------

    @rt("/blacklist/neu", methods=["GET"])
    def neuer_sperrtag(jahr: int = 0, monat: int = 0) -> FT:
        gewaehlt = zeitraum(jahr, monat)
        return blacklist_view.dialog(0, f"01.{gewaehlt.monat:02d}.{gewaehlt.jahr}", "")

    @rt("/blacklist/neu", methods=["POST"])
    async def sperrtag_anlegen(request: Request) -> FT | Response:
        rohdaten = await request.form()
        form = read_blacklist_form({k: str(v) for k, v in rohdaten.items()})
        if form.valid:
            ctx.db().add_blacklist_entry(form.datum_iso, form.grund)
            return _antwort(LEERER_DIALOG, GEAENDERT)
        return blacklist_view.dialog(0, form.datum, form.grund, form.errors)

    @rt("/blacklist/{entry_id:int}/bearbeiten")
    def sperrtag_bearbeiten(entry_id: int) -> FT:
        eintrag = _sperrtag(entry_id)
        if eintrag is None:
            return Div(id="dialog")
        return blacklist_view.dialog(entry_id, iso_to_de(str(eintrag.get("date", ""))), str(eintrag.get("reason", "")))

    @rt("/blacklist/{entry_id:int}", methods=["POST"])
    async def sperrtag_speichern(entry_id: int, request: Request) -> FT | Response:
        if _sperrtag(entry_id) is None:
            return Div(id="dialog")
        rohdaten = await request.form()
        form = read_blacklist_form({k: str(v) for k, v in rohdaten.items()})
        if form.valid:
            ctx.db().update_blacklist_entry(entry_id, form.datum_iso, form.grund)
            return _antwort(LEERER_DIALOG, GEAENDERT)
        return blacklist_view.dialog(entry_id, form.datum, form.grund, form.errors)

    @rt("/blacklist/{entry_id:int}/loeschen", methods=["POST"])
    def sperrtag_loeschen(entry_id: int) -> Response:
        if _sperrtag(entry_id) is not None:
            ctx.db().delete_blacklist_entry(entry_id)
        return _antwort(LEERER_DIALOG, GEAENDERT)

    # --- Adressbuch -------------------------------------------------------------------

    def _adresse(schluessel: str) -> Adresse | None:
        if schluessel == addresses.WOHNUNG:
            return addresses.finde(ctx, 0)
        return addresses.finde(ctx, int(schluessel)) if schluessel.isdigit() else None

    @rt("/adressen/neu", methods=["GET"])
    def neue_adresse() -> FT:
        return addresses.dialog(None)

    @rt("/adressen/neu", methods=["POST"])
    async def adresse_anlegen(request: Request) -> FT | Response:
        werte = {k: str(v) for k, v in (await request.form()).items()}
        fehler = addresses.pruefe(werte, wohnung=False)
        if fehler:
            return addresses.dialog(None, werte, fehler)
        speichere_adresse(
            ctx.db(),
            0,
            werte["kategorie"],
            werte["name"],
            werte.get("adresse", ""),
            addresses.zahl(werte.get("km", "")) or 0.0,
        )
        return _antwort(LEERER_DIALOG, GEAENDERT)

    @rt("/adressen/{schluessel}/bearbeiten")
    def adresse_bearbeiten(schluessel: str) -> FT:
        adresse = _adresse(schluessel)
        return addresses.dialog(adresse) if adresse is not None else Div(id="dialog")

    @rt("/adressen/{schluessel}", methods=["POST"])
    async def adresse_speichern(schluessel: str, request: Request) -> FT | Response:
        adresse = _adresse(schluessel)
        if adresse is None:
            return Div(id="dialog")
        werte = {k: str(v) for k, v in (await request.form()).items()}
        fehler = addresses.pruefe(werte, wohnung=adresse.ist_wohnung)
        if fehler:
            return addresses.dialog(adresse, werte, fehler)
        if adresse.ist_wohnung:
            speichere_adresse(ctx.db(), 0, KATEGORIE_WOHNUNG, "", werte.get("adresse", ""), 0.0)
        else:
            km = addresses.zahl(werte.get("km", "")) or 0.0
            speichere_adresse(ctx.db(), adresse.id, werte["kategorie"], werte["name"], werte.get("adresse", ""), km)
        return _antwort(LEERER_DIALOG, GEAENDERT)

    @rt("/adressen/{adresse_id:int}/loeschen", methods=["POST"])
    def adresse_loeschen(adresse_id: int) -> Response:
        adresse = addresses.finde(ctx, adresse_id)
        if adresse is not None and not adresse.ist_wohnung:
            ctx.db().delete_address(adresse_id)
        return _antwort(LEERER_DIALOG, GEAENDERT)

    # --- Belege -----------------------------------------------------------------------

    @rt("/belege/{doc_id:int}/datei")
    def beleg_datei(doc_id: int, ansehen: int = 0) -> Response:
        datei = documents.datei_pfad(ctx, doc_id)
        if datei is None:
            return Response("Diesen Beleg gibt es nicht mehr.", status_code=404, media_type="text/plain")
        # "ansehen" zeigt Bild und PDF im Browser, sonst kommt die Datei als Download
        art = "inline" if ansehen else "attachment"
        return FileResponse(datei, filename=datei.name, content_disposition_type=art)

    @rt("/belege/hochladen", methods=["POST"])
    async def belege_hochladen(request: Request) -> Response:
        rohdaten = await request.form()
        unterordner = str(rohdaten.get("ordner", document_store.AUTO_SUBFOLDER))
        angenommen, abgelehnt = await _ablegen(rohdaten.getlist("dateien"), unterordner, trip_id=None)
        return _antwort(_html(receipts.eingang(ctx, abgelehnt, angenommen)), BELEGE_GEAENDERT)

    @rt("/belege/einlesen", methods=["POST"])
    def belege_einlesen() -> Response:
        # Dateien, die jemand von Hand in belege/ gelegt hat, kommen in den Eingang
        neue = receipts.ungelistete(ctx)
        for beleg_pfad in neue:
            ctx.db().add_document(beleg_pfad)
        return _antwort(_html(receipts.eingang(ctx, angenommen=len(neue))), BELEGE_GEAENDERT)

    @rt("/belege/eingang")
    def belege_eingang() -> FT:
        return receipts.eingang(ctx)

    @rt("/belege/unterreiter")
    def belege_unterreiter(teil: str = "offen") -> FT:
        return documents.unterreiterleiste(ctx, teil if teil in documents.TEILE else "offen")

    @rt("/belege/uebersicht")
    def belege_uebersicht() -> FT:
        return documents.uebersicht(ctx)

    @rt("/belege/{doc_id:int}/detail", methods=["GET"])
    def beleg_detail(doc_id: int) -> FT:
        return receipts.detail(ctx, ctx.db().get_document(doc_id))

    @rt("/belege/{doc_id:int}/kosten", methods=["POST"])
    def beleg_kosten(doc_id: int, betrag: str = "", kostenart: str = "") -> Response:
        fehler = receipts.speichere_kosten(ctx, doc_id, betrag, kostenart)
        return _antwort(_html(receipts.detail(ctx, ctx.db().get_document(doc_id), fehler)), BELEGE_GEAENDERT)

    @rt("/belege/{doc_id:int}/zuordnen", methods=["GET"])
    def beleg_zuordnen_dialog(doc_id: int, jahr: int = 0, monat: int = 0) -> FT:
        beleg = ctx.db().get_document(doc_id)
        if beleg is None:
            return Div(id="dialog")
        if jahr > 0 and 1 <= monat <= 12:
            gewaehlt = Monat(jahr=jahr, monat=monat)
        else:
            gewaehlt = receipts.monat_des_belegs(ctx, beleg)
        return receipts.zuordnen_dialog(ctx, beleg, gewaehlt)

    @rt("/belege/{doc_id:int}/zuordnen", methods=["POST"])
    def beleg_zuordnen(doc_id: int, fahrt: int) -> Response:
        if _offener_beleg(doc_id) is not None and ctx.db().get_trip_by_id(fahrt) is not None:
            ctx.db().assign_document(doc_id, trip_id=fahrt)
        # belegeGeaendert laedt Tabelle, Uebersicht und Eingang neu und auch die Zaehler der Unterreiter
        return _antwort(LEERER_DIALOG, BELEGE_GEAENDERT)

    @rt("/belege/{doc_id:int}/entfernen", methods=["POST"])
    def beleg_entfernen(doc_id: int) -> Response:
        # Nur aus dem Eingang, und nur die Verknuepfung: die Datei bleibt im Ordner liegen
        if _offener_beleg(doc_id) is not None:
            ctx.db().delete_document(doc_id)
        return _antwort(_html(receipts.eingang(ctx)), BELEGE_GEAENDERT)

    @rt("/belege/{doc_id:int}/fahrzeug", methods=["POST"])
    def beleg_zum_fahrzeug(doc_id: int) -> Response:
        # Nur aus dem Eingang: Vertrag, Monatsrechnung und Co. haengen am Fahrzeug, nicht an einer Fahrt
        if _offener_beleg(doc_id) is not None:
            ctx.db().assign_document_to_vehicle(doc_id)
        return _antwort(_html(receipts.eingang(ctx)), BELEGE_GEAENDERT)

    @rt("/belege/{doc_id:int}/loesen", methods=["POST"])
    def beleg_loesen(doc_id: int, fahrt: int) -> Response:
        trip = ctx.db().get_trip_by_id(fahrt)
        if trip is None:
            return _antwort("<div></div>")
        beleg = ctx.db().get_document(doc_id)
        if beleg is not None and beleg.get("trip_id") == fahrt:
            ctx.db().assign_document(doc_id)
        return _antwort(_html(receipts.fahrt_belege(ctx, trip)), BELEGE_GEAENDERT)

    @rt("/belege/{doc_id:int}/anhaengen", methods=["POST"])
    def beleg_anhaengen(doc_id: int, fahrt: int) -> Response:
        trip = ctx.db().get_trip_by_id(fahrt)
        if trip is None:
            return _antwort("<div></div>")
        if _offener_beleg(doc_id) is not None:
            ctx.db().assign_document(doc_id, trip_id=fahrt)
        return _antwort(_html(receipts.fahrt_belege(ctx, trip)), BELEGE_GEAENDERT)

    @rt("/fahrten/{trip_id:int}/belege", methods=["GET"])
    def fahrt_belege(trip_id: int) -> FT:
        trip = ctx.db().get_trip_by_id(trip_id)
        return Div() if trip is None else receipts.fahrt_belege(ctx, trip)

    @rt("/fahrten/{trip_id:int}/belege", methods=["POST"])
    async def fahrt_belege_hochladen(trip_id: int, request: Request) -> Response:
        trip = ctx.db().get_trip_by_id(trip_id)
        if trip is None:
            return _antwort("<div></div>")
        rohdaten = await request.form()
        unterordner = document_store.subfolder_for_category(trip.category)
        angenommen, abgelehnt = await _ablegen(rohdaten.getlist("dateien"), unterordner, trip_id=trip_id)
        return _antwort(_html(receipts.fahrt_belege(ctx, trip, abgelehnt, angenommen)), BELEGE_GEAENDERT)

    @rt("/fahrten/{trip_id:int}/eingang")
    def fahrt_eingang(trip_id: int) -> FT:
        trip = ctx.db().get_trip_by_id(trip_id)
        return Div() if trip is None else receipts.eingang_fuer_fahrt(ctx, trip)

    # --- Export -----------------------------------------------------------------------

    @rt("/export")
    def export_route(jahr: int = 0, monat: int = 0, format: str = "xlsx") -> Response:
        gewaehlt = zeitraum(jahr, monat)
        auftrag = export_dienst.baue(ctx, gewaehlt, jahresexport=not 1 <= monat <= 12)
        if auftrag is None:
            return Response(
                "In diesem Zeitraum gibt es keine Fahrten zum Exportieren.",
                status_code=404,
                media_type="text/plain; charset=utf-8",
            )
        ausgabe = export_dienst.schreibe(*auftrag, export_dienst.format_aus_wahl(format))
        return Response(ausgabe.inhalt, media_type=ausgabe.medientyp, headers=ausgabe.headers)

    # --- Einstellungen ----------------------------------------------------------------

    @rt("/info")
    def info_seite(request: Request) -> FT:
        # Aus der Seite heraus nur der Dialog, direkt aufgerufen die Startseite darunter
        if request.headers.get("HX-Request"):
            return info.dialog(ctx)
        standard = ctx.standardmonat()
        return seite(
            ctx, "liste", standard, trips_view.tabellenpanel(), trips_view.uebersicht(ctx, standard), info.dialog(ctx)
        )

    @rt("/einstellungen", methods=["GET"])
    def einstellungen(request: Request, reiter: str = settings.STANDARDREITER) -> FT:
        # Aus der Seite heraus nur der Dialog. Direkt aufgerufen die Monatsliste mit dem
        # offenen Dialog darueber - nach dem Schliessen steht man so bei den Fahrten.
        if request.headers.get("HX-Request"):
            return settings.dialog(ctx, reiter)
        gewaehlt = ctx.standardmonat()
        return seite(
            ctx,
            "liste",
            gewaehlt,
            trips_view.tabellenpanel(),
            trips_view.uebersicht(ctx, gewaehlt),
            dialog=settings.dialog(ctx, reiter),
        )

    @rt("/einstellungen", methods=["POST"])
    async def einstellungen_speichern(request: Request) -> FT:
        rohdaten = {k: str(v) for k, v in (await request.form()).items()}
        form = read_vehicle_form(rohdaten)
        fehler = dict(form.errors)
        spielraum = rohdaten.get(TANK_OVERFILL_SETTING, "").strip().replace(",", ".") or "0"
        try:
            prozent = float(spielraum)
        except ValueError:
            prozent = -1.0
        if not 0 <= prozent <= TANK_OVERFILL_ERROR_PERCENT:
            fehler[TANK_OVERFILL_SETTING] = "Eine Zahl von 0 bis 20 eintragen."
        if fehler:
            return settings.dialog(ctx, "fahrzeug", fehler, rohdaten)
        db = ctx.db()
        # Nur schreiben, was sich geaendert hat - sonst traegt jedes Speichern neue
        # Aenderungsvermerke in Fahrzeug, Einstellungen und Kategorien ein.
        if form.vehicle != ctx.vehicle:
            db.save_vehicle(form.vehicle)
        neue_werte = {
            TANK_OVERFILL_SETTING: f"{prozent:g}",
        }
        land = rohdaten.get("federal_state", "BB")
        if land in {code for code, _ in settings.BUNDESLAENDER}:
            neue_werte["federal_state"] = land
        for name, *_ in settings.SCHALTER:
            neue_werte[name] = "1" if rohdaten.get(name) else "0"
        if FUEL_DECIMALS_SETTING in rohdaten:
            neue_werte[FUEL_DECIMALS_SETTING] = str(fuel_decimals(rohdaten[FUEL_DECIMALS_SETTING]))
        for name, wert in neue_werte.items():
            if db.get_setting(name, "") != wert:
                db.set_setting(name, wert)
        for kategorie in db.get_categories():
            kid = int(str(kategorie.get("id", 0)) or 0)
            if f"beschriftung_{kid}" not in rohdaten:
                continue
            name = str(kategorie.get("name", ""))
            beschriftung = rohdaten.get(f"beschriftung_{kid}", "").strip() or name
            geschaeftlich = bool(rohdaten.get(f"geschaeftlich_{kid}"))
            farbe = rohdaten.get(f"farbe_{kid}", "").strip() or str(kategorie.get("color", "") or "")
            bisher = (
                str(kategorie.get("display_name", "") or name),
                bool(kategorie.get("counts_as_business")),
                str(kategorie.get("color", "") or ""),
            )
            if bisher != (beschriftung, geschaeftlich, farbe):
                db.update_category(kid, name, beschriftung, geschaeftlich, farbe)
        ctx.uebernehme_kategorien()
        # Fahrzeug, Kopf und Pruefung haengen an allem hier - die Seite laedt komplett neu.
        return _antwort(LEERER_DIALOG, {"HX-Refresh": "true"})

    @rt("/einstellungen/kategorien/{kid:int}/loeschen", methods=["POST"])
    def kategorie_loeschen(kid: int) -> FT:
        db = ctx.db()
        kategorie = next((k for k in db.get_categories() if int(str(k.get("id", 0)) or 0) == kid), None)
        if kategorie is None:
            return settings.kategorienliste(ctx, meldung="Die Kategorie gibt es nicht mehr.")
        name = str(kategorie.get("name", ""))
        if any(t.category == name for t in db.get_all_trips_ordered()):
            return settings.kategorienliste(ctx, meldung="Die Kategorie wird von Fahrten verwendet.")
        db.delete_category(kid)
        ctx.uebernehme_kategorien()
        return settings.kategorienliste(ctx, meldung="Kategorie gelöscht.")

    # --- Helfer -----------------------------------------------------------------------

    def _offener_beleg(doc_id: int) -> dict[str, Any] | None:
        """Ein Beleg aus dem Eingang (ohne Fahrt und ohne Sperrtag), sonst None."""
        if doc_id <= 0:
            return None
        beleg = ctx.db().get_document(doc_id)
        if beleg is None or beleg.get("trip_id") is not None or beleg.get("blacklist_id") is not None:
            return None
        return beleg

    async def _ablegen(dateien: list[Any], unterordner: str, trip_id: int | None) -> tuple[int, list[str]]:
        """Legt hochgeladene Dateien ab und traegt sie ein. Gibt (angenommen, Ablehnungen) zurueck."""
        angenommen = 0
        abgelehnt: list[str] = []
        for datei in dateien:
            if not isinstance(datei, UploadFile) or not datei.filename:
                continue
            try:
                beleg_pfad = document_store.store(ctx.workspace.source, datei.filename, await datei.read(), unterordner)
            except document_store.DocumentRejectedError as fehler:
                abgelehnt.append(str(fehler))
                continue
            except OSError as fehler:
                abgelehnt.append(f"{datei.filename}: konnte nicht gespeichert werden ({fehler.strerror or fehler}).")
                continue
            ctx.db().add_document(beleg_pfad, trip_id=trip_id)
            angenommen += 1
        return angenommen, abgelehnt

    def _kategorie_zum_ordner(unterordner: str) -> str:
        """Vorschlag fuer die Kategorie einer Fahrt, die aus einem Beleg entsteht."""
        vorschlag = {"tanken": "fuel", "service": "service", "einkauf": "private"}.get(unterordner, "business")
        return vorschlag if vorschlag in kategorienamen() else "business"

    def _sperrtag(entry_id: int) -> dict[str, Any] | None:
        return next((e for e in ctx.db().get_blacklist() if int(str(e.get("id", 0)) or 0) == entry_id), None)

    def _monat_der_fahrt(iso: str) -> Monat:
        try:
            tag = date.fromisoformat(iso)
        except ValueError:
            return ctx.standardmonat()
        return Monat(jahr=tag.year, monat=tag.month)

    def _leeres_formular(monat: Monat, datum_iso: str) -> TripForm:
        """Vorbelegung einer neuen Fahrt: Datum aus dem Zeitraum, km-Stand vom Vorgaenger.

        `get_last_km_end` sieht nur in den Monat selbst, in einem leeren Monat also ins
        Leere. Dann zaehlt der Stand vor dem ersten Tag des Zeitraums.
        """
        heute = date.today()
        if datum_iso:
            vorgabe = iso_to_de(datum_iso)
        elif (heute.year, heute.month) == (monat.jahr, monat.monat):
            vorgabe = f"{heute:%d.%m.%Y}"
        else:
            vorgabe = f"01.{monat.monat:02d}.{monat.jahr}"
        db = ctx.db()
        letzter_stand = db.get_last_km_end(monat.jahr, monat.monat)
        if not letzter_stand:
            letzter_stand = db.get_km_end_before(f"{monat.jahr}-{monat.monat:02d}-01")
        werte = dict.fromkeys(FELDER, "")
        werte.update(
            {
                "datum": vorgabe,
                "kategorie": "business",
                "km_anfang": format_km(letzter_stand) if letzter_stand else "",
            }
        )
        return TripForm(values=werte)

    return app
