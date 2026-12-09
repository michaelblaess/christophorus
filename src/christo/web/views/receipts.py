"""Belege hochladen, ansehen und Fahrten zuordnen.

Drei Stellen nutzen diese Bausteine:

- der Belegeingang auf dem Reiter "Belege": abgelegte Dateien, die noch keiner Fahrt gehoeren,
- der Dialog "Beleg zuordnen": Vorschau links, Fahrten um das Datum des Belegs rechts,
- der Abschnitt "Belege" im Fahrtdialog: was zur Fahrt gehoert, und ein Feld zum Hochladen.

Die Dateien selbst landen ueber `christo.services.document_store` im Fahrtenbuch.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from fasthtml.common import A, Button, Div, Embed, Form, Img, Input, Label, Option, Select, Span

from christo.models.trip import Trip
from christo.services import document_store, kostenvergleich
from christo.services.formatting import format_euro, format_km, iso_to_de
from christo.web.context import Context, Monat
from christo.web.views.dialogkopf import titelzeile

FT = Any
BILDENDUNGEN = frozenset({".jpg", ".jpeg", ".png", ".webp", ".gif"})
WOCHENTAGE = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")


# --- Helfer -------------------------------------------------------------------------------


def dateiname(beleg: dict[str, Any]) -> str:
    """Der Dateiname eines Belegs ohne Ordner."""
    roh = str(beleg.get("path", ""))
    return Path(roh.replace("\\", "/")).name or roh


def ordner(beleg: dict[str, Any]) -> str:
    """Der Unterordner unter `belege/`, in dem der Beleg liegt, sonst leer."""
    teile = Path(str(beleg.get("path", "")).replace("\\", "/")).parts
    return teile[1] if len(teile) >= 3 and teile[0] == document_store.DOCUMENTS_DIR else ""


def ist_bild(beleg: dict[str, Any]) -> bool:
    return Path(dateiname(beleg)).suffix.lower() in BILDENDUNGEN


def ist_pdf(beleg: dict[str, Any]) -> bool:
    return Path(dateiname(beleg)).suffix.lower() == ".pdf"


def datumshinweis(beleg: dict[str, Any]) -> document_store.DateHint | None:
    return document_store.date_hint(dateiname(beleg))


def monat_des_belegs(ctx: Context, beleg: dict[str, Any]) -> Monat:
    """Der Monat aus dem Dateinamen, sonst der Standardmonat der Oberflaeche."""
    hinweis = datumshinweis(beleg)
    if hinweis is not None:
        return Monat(jahr=int(hinweis.date[:4]), monat=int(hinweis.date[5:7]))
    return ctx.standardmonat()


def _datei_url(beleg: dict[str, Any], inline: bool = False) -> str:
    return f"/belege/{beleg['id']}/datei" + ("?ansehen=1" if inline else "")


def _wochentag(iso: str) -> str:
    try:
        return WOCHENTAGE[date.fromisoformat(iso).weekday()]
    except ValueError:
        return ""


def _ordnerauswahl(name: str = "ordner", gewaehlt: str = document_store.AUTO_SUBFOLDER) -> FT:
    optionen = ((document_store.AUTO_SUBFOLDER, "Automatisch nach Dateiname"), *document_store.SUBFOLDERS)
    return Select(
        *[Option(titel, value=key, selected=(key == gewaehlt)) for key, titel in optionen],
        name=name,
        cls="form-select form-select-sm",
        aria_label="Ablageordner",
    )


# --- Vorschau -----------------------------------------------------------------------------


def vorschau(beleg: dict[str, Any], vorhanden: bool, gross: bool = False) -> FT:
    """Bild oder PDF im Browser, sonst ein Platzhalter mit Link."""
    klasse = "vorschau vorschau-gross" if gross else "vorschau"
    if not vorhanden:
        return Div(Span("▲ Datei nicht gefunden", cls="schwere-warning"), Div(dateiname(beleg)), cls=f"{klasse} leer")
    if ist_bild(beleg):
        return A(
            Img(src=_datei_url(beleg, inline=True), alt=dateiname(beleg), loading="lazy"),
            href=_datei_url(beleg, inline=True),
            target="_blank",
            rel="noopener",
            cls=klasse,
            title="In neuem Tab öffnen",
        )
    if ist_pdf(beleg) and gross:
        return Div(Embed(src=_datei_url(beleg, inline=True), type="application/pdf"), cls=klasse)
    endung = Path(dateiname(beleg)).suffix.lstrip(".").upper() or "?"
    return A(
        Span(endung, cls="vorschau-endung"),
        href=_datei_url(beleg, inline=True),
        target="_blank",
        rel="noopener",
        cls=f"{klasse} leer",
        title="In neuem Tab öffnen",
    )


# --- Hochladen ----------------------------------------------------------------------------


def ablage(ziel: str, ersetzt: str, ordner_wahl: FT | None, beschriftung: str, kompakt: bool = False) -> FT:
    """Das Feld zum Ablegen: Dateien hineinziehen oder auswaehlen.

    Args:
        ziel: Adresse, an die das Formular schickt.
        ersetzt: CSS-Selektor des Bausteins, den die Antwort ersetzt (Eingang oder Belegabschnitt).
        ordner_wahl: Auswahl des Unterordners, oder None, wenn er feststeht.
        beschriftung: Der Text im Feld.
        kompakt: Kleinere Fassung fuer den Fahrtdialog.
    """
    return Form(
        Label(
            Input(
                type="file",
                name="dateien",
                multiple=True,
                accept="image/*,application/pdf,.heic",
                cls="ablage-eingabe",
                onchange="this.form.requestSubmit()",
            ),
            Span("⇪", cls="ablage-symbol", aria_hidden="true"),
            Span(beschriftung, cls="ablage-text"),
            Span("Fotos und PDF, mehrere auf einmal", cls="gedaempft ablage-unter"),
            cls="ablage-flaeche",
        ),
        Div(Span("Ablegen in", cls="gedaempft"), ordner_wahl, cls="ablage-ordner") if ordner_wahl is not None else None,
        Div("Wird hochgeladen ...", cls="ablage-laeuft htmx-indicator"),
        hx_post=ziel,
        hx_encoding="multipart/form-data",
        hx_target=ersetzt,
        hx_swap="outerHTML",
        cls="ablage ablage-kompakt" if kompakt else "ablage",
        data_ablage="1",
    )


def meldungen(abgelehnt: list[str], angenommen: int) -> FT | None:
    """Ergebnis eines Uploads: wie viele angekommen sind, was abgelehnt wurde."""
    if not abgelehnt and not angenommen:
        return None
    zeilen: list[FT] = []
    if angenommen:
        zeilen.append(Div(f"{angenommen} {'Beleg' if angenommen == 1 else 'Belege'} abgelegt.", cls="gruen"))
    zeilen.extend(Div(f"▲ {text}", cls="schwere-warning") for text in abgelehnt)
    return Div(*zeilen, cls="ablage-meldung", role="status")


# --- Belegeingang -------------------------------------------------------------------------


def _ordnertitel(beleg: dict[str, Any]) -> str:
    unterordner = ordner(beleg)
    return dict(document_store.SUBFOLDERS).get(unterordner, unterordner)


def _datumstext(beleg: dict[str, Any]) -> str:
    hinweis = datumshinweis(beleg)
    if hinweis is None:
        return ""
    return f"{_wochentag(hinweis.date)} {iso_to_de(hinweis.date)} {hinweis.time}".strip()


def _zeile(beleg: dict[str, Any], aktiv: bool) -> FT:
    """Eine Zeile der Eingangsliste. Ein Klick zeigt den Beleg rechts in der Vorschau."""
    datum = _datumstext(beleg)
    return Button(
        Span(datum or "ohne Datum", cls="ez-datum" if datum else "ez-datum gedaempft"),
        Span(_ordnertitel(beleg), cls="ez-ordner"),
        Span(dateiname(beleg), cls="ez-name", title=dateiname(beleg)),
        type="button",
        cls="eingang-zeile aktiv" if aktiv else "eingang-zeile",
        data_ordner=ordner(beleg),
        hx_get=f"/belege/{beleg['id']}/detail",
        hx_target="#beleg-detail",
        hx_swap="outerHTML",
        id=f"beleg-{beleg['id']}",
    )


def detail(ctx: Context, beleg: dict[str, Any] | None, fehler: str = "") -> FT:
    """Rechte Seite des Eingangs: der gewaehlte Beleg gross, mit seinen Aktionen."""
    if beleg is None:
        return Div(Div("Kein Beleg gewählt.", cls="gedaempft"), cls="eingang-detail", id="beleg-detail")
    datei = document_store.resolve(ctx.workspace.source, str(beleg.get("path", "")))
    return Div(
        Div(
            Div(
                Div(dateiname(beleg), cls="detail-name"),
                Div(
                    Span(_datumstext(beleg) or "ohne Datum im Namen", cls="" if datumshinweis(beleg) else "gedaempft"),
                    Span(_ordnertitel(beleg), cls="karte-ordner"),
                    cls="karte-meta",
                ),
                cls="detail-titel",
            ),
            Div(
                Button(
                    "Zuordnen",
                    cls="btn btn-sm btn-primary",
                    hx_get=f"/belege/{beleg['id']}/zuordnen",
                    hx_target="#dialog",
                    hx_swap="outerHTML",
                ),
                Button(
                    "Zum Fahrzeug",
                    cls="btn btn-sm",
                    hx_post=f"/belege/{beleg['id']}/fahrzeug",
                    hx_target="#eingang",
                    hx_swap="outerHTML",
                    title="Gehört zum Fahrzeug selbst, nicht zu einer Fahrt: Vertrag, Monatsrechnung, Rückgabeprotokoll",
                ),
                Button(
                    "Neue Fahrt",
                    cls="btn btn-sm",
                    hx_get=f"/fahrten/neu?beleg={beleg['id']}",
                    hx_target="#dialog",
                    hx_swap="outerHTML",
                    title="Fahrt anlegen und diesen Beleg anhängen",
                ),
                A(
                    "In neuem Tab",
                    href=_datei_url(beleg, inline=True),
                    target="_blank",
                    rel="noopener",
                    cls="btn btn-sm",
                )
                if datei.is_file()
                else None,
                Button(
                    "×",
                    cls="btn btn-sm btn-leise",
                    hx_post=f"/belege/{beleg['id']}/entfernen",
                    hx_target="#eingang",
                    hx_swap="outerHTML",
                    hx_confirm=f"{dateiname(beleg)} aus dem Eingang nehmen? Die Datei bleibt im Ordner liegen.",
                    title="Aus dem Eingang nehmen",
                    aria_label="Aus dem Eingang nehmen",
                ),
                cls="karte-knoepfe",
            ),
            cls="detail-kopf",
        ),
        _kostenformular(beleg, fehler),
        vorschau(beleg, datei.is_file(), gross=True),
        cls="eingang-detail",
        id="beleg-detail",
    )


def _kostenformular(beleg: dict[str, Any], fehler: str) -> FT:
    """Betrag und Kostenart, die Grundlage der Auswertungen."""
    betrag = beleg.get("amount")
    gesetzt = str(beleg.get("cost_type") or "")
    vorgabe = kostenvergleich.effective_cost_type(beleg)
    optionen = [Option(f"Aus dem Ordner ({dict(kostenvergleich.COST_TYPES).get(vorgabe or '', 'keine')})", value="")]
    optionen += [Option(titel, value=key, selected=(key == gesetzt)) for key, titel in kostenvergleich.COST_TYPES]
    return Form(
        Label(
            "Betrag",
            Input(
                name="betrag",
                value=format_euro(float(str(betrag))) if betrag is not None else "",
                placeholder="0,00",
                inputmode="decimal",
                cls="form-control form-control-sm" + (" is-invalid" if fehler else ""),
            ),
            cls="kf-feld",
        ),
        Label("Kostenart", Select(*optionen, name="kostenart", cls="form-select form-select-sm"), cls="kf-feld"),
        Button("Speichern (Strg+S)", type="submit", cls="btn btn-sm"),
        Span(fehler, cls="schwere-warning") if fehler else None,
        hx_post=f"/belege/{beleg['id']}/kosten",
        hx_target="#beleg-detail",
        hx_swap="outerHTML",
        cls="kostenformular",
    )


def speichere_kosten(ctx: Context, doc_id: int, betrag: str, kostenart: str) -> str:
    """Speichert Betrag und Kostenart. Gibt einen Fehlertext zurueck, leer bei Erfolg."""
    roh = betrag.replace("€", "").replace(" ", "").strip()
    if "," in roh:
        roh = roh.replace(".", "").replace(",", ".")
    try:
        wert = float(roh) if roh else None
    except ValueError:
        return "Bitte einen Betrag wie 667,00 eintragen."
    erlaubt = {key for key, _ in kostenvergleich.COST_TYPES}
    art = kostenart if kostenart in erlaubt else None
    ctx.db().set_document_cost(doc_id, wert, art)
    return ""


def _filter(offen: list[dict[str, Any]]) -> FT:
    """Knoepfe je Ordner, die die Liste eingrenzen. Gefiltert wird im Browser."""
    zaehler: dict[str, int] = {}
    for beleg in offen:
        zaehler[ordner(beleg)] = zaehler.get(ordner(beleg), 0) + 1
    titel = dict(document_store.SUBFOLDERS)
    knoepfe = [Button(f"Alle {len(offen)}", type="button", cls="filterknopf aktiv", data_filter="")]
    for key, _ in (*document_store.SUBFOLDERS, *((k, k) for k in zaehler if k not in titel)):
        if zaehler.get(key):
            knoepfe.append(
                Button(f"{titel.get(key, key)} {zaehler[key]}", type="button", cls="filterknopf", data_filter=key)
            )
    return Div(*knoepfe, cls="eingang-filter", role="group", aria_label="Nach Ordner filtern")


def _eingangsfolge(beleg: dict[str, Any]) -> tuple[bool, str, str]:
    """Nach Datum im Namen, Belege ohne Datum zuletzt."""
    hinweis = datumshinweis(beleg)
    return (hinweis is None, hinweis.date if hinweis else "", dateiname(beleg))


def _ordnerhinweis(anzahl: int) -> str:
    if anzahl == 1:
        return "Im Ordner belege/ liegt eine Datei, die noch nicht erfasst ist."
    return f"Im Ordner belege/ liegen {anzahl} Dateien, die noch nicht erfasst sind."


def ungelistete(ctx: Context) -> list[str]:
    """Dateien im Ordner belege/, die die Datenbank noch nicht kennt."""
    bekannt = [str(d.get("path", "")) for d in ctx.db().get_all_documents()]
    return document_store.unregistered(ctx.workspace.source, bekannt)


def eingang(ctx: Context, abgelehnt: list[str] | None = None, angenommen: int = 0) -> FT:
    """Der Belegeingang: Ablage oben, darunter alle Belege ohne Fahrt."""
    offen = ctx.db().get_unassigned_documents()
    offen.sort(key=_eingangsfolge)
    neu_im_ordner = len(ungelistete(ctx))
    return Div(
        Span(f"Belegeingang ({len(offen)})" if offen else "Belegeingang", cls="legende"),
        Div(
            ablage("/belege/hochladen", "#eingang", _ordnerauswahl(), "Belege hierher ziehen oder klicken"),
            meldungen(abgelehnt or [], angenommen),
            Div(
                Span(_ordnerhinweis(neu_im_ordner), cls="gedaempft"),
                Button(
                    "In den Eingang holen",
                    cls="btn btn-sm",
                    hx_post="/belege/einlesen",
                    hx_target="#eingang",
                    hx_swap="outerHTML",
                ),
                cls="eingang-ordner",
            )
            if neu_im_ordner
            else None,
            cls="eingang-kopf",
        ),
        Div(
            Div(
                _filter(offen),
                Div(*[_zeile(b, i == 0) for i, b in enumerate(offen)], cls="eingang-liste"),
                cls="eingang-links",
            ),
            detail(ctx, offen[0]),
            cls="eingang-geteilt",
        )
        if offen
        else Div("Alle Belege sind einer Fahrt oder einem Sperrtag zugeordnet.", cls="gedaempft eingang-leer"),
        cls="panel eingang",
        id="eingang",
    )


# --- Zuordnen -----------------------------------------------------------------------------


def _fahrtzeile(ctx: Context, trip: Trip, doc_id: int, hervorheben: bool) -> FT:
    ziel = trip.destination.split("\n")[0].strip()
    zweck = trip.purpose.strip() or ctx.kategoriename(trip.category)
    anzahl = len(ctx.db().get_documents(trip_id=trip.id))
    return Button(
        Span(f"{_wochentag(trip.date)} {iso_to_de(trip.date)}", cls="zf-datum"),
        Span(trip.time_from or "", cls="zf-zeit gedaempft"),
        Span(Span(zweck, cls="zf-zweck"), Span(ziel, cls="gedaempft zf-ziel"), cls="zf-text"),
        Span(f"{format_km(trip.km_business + trip.km_private)} km" if not trip.is_informational else "", cls="zf-km"),
        Span(f"{anzahl} {'Beleg' if anzahl == 1 else 'Belege'}" if anzahl else "", cls="zf-belege gedaempft"),
        type="button",
        cls="zuordnen-fahrt hervor" if hervorheben else "zuordnen-fahrt",
        hx_post=f"/belege/{doc_id}/zuordnen?fahrt={trip.id}",
        hx_target="#dialog",
        hx_swap="outerHTML",
    )


def zuordnen_dialog(ctx: Context, beleg: dict[str, Any], monat: Monat) -> FT:
    """Vorschau des Belegs und die Fahrten des Monats zum Anklicken."""
    doc_id = int(beleg["id"])
    hinweis = datumshinweis(beleg)
    datei = document_store.resolve(ctx.workspace.source, str(beleg.get("path", "")))
    fahrten = ctx.db().get_trips_for_month(monat.jahr, monat.monat)
    tag = hinweis.date if hinweis else ""
    # Fahrten am Tag des Belegs zuerst, sonst in zeitlicher Reihenfolge
    passend = [t for t in fahrten if t.date == tag]
    uebrige = [t for t in fahrten if t.date != tag]

    def nav(schritt: int, zeichen: str) -> FT:
        anderer = monat.verschoben(schritt)
        return A(
            zeichen,
            href="#",
            hx_get=f"/belege/{doc_id}/zuordnen?jahr={anderer.jahr}&monat={anderer.monat}",
            hx_target="#dialog",
            hx_swap="outerHTML",
            aria_label="Vorheriger Monat" if schritt < 0 else "Nächster Monat",
        )

    liste: list[FT] = []
    if passend:
        liste.append(Div(f"Am {iso_to_de(tag)}", cls="zf-gruppe"))
        liste.extend(_fahrtzeile(ctx, t, doc_id, True) for t in passend)
        if uebrige:
            liste.append(Div(f"Weitere Fahrten im {monat.titel}", cls="zf-gruppe"))
    liste.extend(_fahrtzeile(ctx, t, doc_id, False) for t in uebrige)
    if not fahrten:
        liste.append(Div(f"Im {monat.titel} gibt es noch keine Fahrt.", cls="gedaempft"))

    return Div(
        Div(
            Div(
                titelzeile("Beleg zuordnen"),
                Div(
                    Div(
                        vorschau(beleg, datei.is_file(), gross=True),
                        Div(dateiname(beleg), cls="gedaempft vorschau-name"),
                        cls="zuordnen-links",
                    ),
                    Div(
                        Div(nav(-1, "‹"), Span(monat.titel), nav(1, "›"), cls="zeitraum zf-monat"),
                        Div(*liste, cls="zf-liste"),
                        cls="zuordnen-rechts",
                    ),
                    cls="zuordnen-raster",
                ),
                Div(
                    Span(cls="fuellung"),
                    Button(
                        "Neue Fahrt mit diesem Beleg",
                        type="button",
                        cls="btn",
                        hx_get=f"/fahrten/neu?beleg={doc_id}",
                        hx_target="#dialog",
                        hx_swap="outerHTML",
                    ),
                    Button("Abbrechen (Esc)", type="button", cls="btn", onclick="schliesseDialog()"),
                    cls="dialog-fuss",
                ),
                cls="panel dialog-inhalt",
            ),
            cls="dialog-rahmen dialog-breit",
        ),
        id="dialog",
        cls="dialog-hintergrund",
    )


# --- Belege einer Fahrt -------------------------------------------------------------------


def fahrt_belege(ctx: Context, trip: Trip, abgelehnt: list[str] | None = None, angenommen: int = 0) -> FT:
    """Der Abschnitt "Belege" im Fahrtdialog."""
    belege = ctx.db().get_documents(trip_id=trip.id)
    eintraege = []
    for beleg in belege:
        datei = document_store.resolve(ctx.workspace.source, str(beleg.get("path", "")))
        eintraege.append(
            Div(
                vorschau(beleg, datei.is_file()),
                A(
                    dateiname(beleg),
                    href=_datei_url(beleg, inline=True),
                    target="_blank",
                    rel="noopener",
                    cls="fb-name",
                ),
                Button(
                    "Lösen",
                    type="button",
                    cls="btn btn-sm btn-leise",
                    hx_post=f"/belege/{beleg['id']}/loesen?fahrt={trip.id}",
                    hx_target=f"#fahrt-belege-{trip.id}",
                    hx_swap="outerHTML",
                    title="Von der Fahrt lösen, der Beleg geht zurück in den Eingang",
                ),
                cls="fb-eintrag",
            )
        )
    offen = len(ctx.db().get_unassigned_documents())
    return Div(
        Div(
            Span("Belege", cls="fb-titel"),
            Button(
                f"Aus dem Eingang ({offen})",
                type="button",
                cls="btn btn-sm btn-leise",
                hx_get=f"/fahrten/{trip.id}/eingang",
                hx_target=f"#fahrt-belege-{trip.id}",
                hx_swap="outerHTML",
            )
            if offen
            else None,
            cls="fb-kopf",
        ),
        Div(*eintraege, cls="fb-liste") if eintraege else None,
        ablage(
            f"/fahrten/{trip.id}/belege",
            f"#fahrt-belege-{trip.id}",
            None,
            "Beleg anhängen",
            kompakt=True,
        ),
        meldungen(abgelehnt or [], angenommen),
        cls="fahrt-belege",
        id=f"fahrt-belege-{trip.id}",
    )


def eingang_fuer_fahrt(ctx: Context, trip: Trip) -> FT:
    """Die Belege des Eingangs zum Anklicken, im Fahrtdialog."""
    offen = ctx.db().get_unassigned_documents()
    # Belege vom Tag der Fahrt zuerst
    offen.sort(key=lambda b: (getattr(datumshinweis(b), "date", "") != trip.date, dateiname(b)))
    return Div(
        Div(
            Span("Aus dem Eingang wählen", cls="fb-titel"),
            Button(
                "Zurück",
                type="button",
                cls="btn btn-sm btn-leise",
                hx_get=f"/fahrten/{trip.id}/belege",
                hx_target=f"#fahrt-belege-{trip.id}",
                hx_swap="outerHTML",
            ),
            cls="fb-kopf",
        ),
        Div(
            *[
                Button(
                    vorschau(b, document_store.resolve(ctx.workspace.source, str(b.get("path", ""))).is_file()),
                    Span(dateiname(b), cls="fb-name"),
                    type="button",
                    cls="fb-wahl hervor" if getattr(datumshinweis(b), "date", "") == trip.date else "fb-wahl",
                    hx_post=f"/belege/{b['id']}/anhaengen?fahrt={trip.id}",
                    hx_target=f"#fahrt-belege-{trip.id}",
                    hx_swap="outerHTML",
                )
                for b in offen
            ],
            cls="fb-auswahl",
        ),
        cls="fahrt-belege",
        id=f"fahrt-belege-{trip.id}",
    )


def beleg_im_neuanlage(ctx: Context, beleg: dict[str, Any]) -> FT:
    """Die Vorschau links im Dialog, wenn eine neue Fahrt aus einem Beleg entsteht."""
    datei = document_store.resolve(ctx.workspace.source, str(beleg.get("path", "")))
    return Div(
        vorschau(beleg, datei.is_file(), gross=True),
        Div(dateiname(beleg), cls="gedaempft vorschau-name"),
        cls="neuanlage-beleg",
    )
