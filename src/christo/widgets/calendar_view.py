"""Kalenderansicht mit farbigen Tageskacheln."""

import calendar
from datetime import date
from typing import Any

from rich.style import Style
from rich.text import Text
from textual.app import RenderResult
from textual.containers import Horizontal, Vertical
from textual.events import Click
from textual.message import Message
from textual.widget import Widget

from christo.i18n import t, weekday_short
from christo.models.trip import MonthData, Trip, TripDay, is_business_meal
from christo.services.formatting import format_km
from christo.services.tank_verlauf import STATUS_OK, STATUS_ZU_WENIG_KM, TankVerlauf

# Reduziertes Farbschema: gruen fuer geschaeftlich, rot fuer Blacklist /
# Warnungen, alles andere neutral.
_STYLE_BUSINESS = "green"
_STYLE_ERROR = "bold red"
_STYLE_MUTED = "dim"
_STYLE_HOLIDAY = "yellow"
_STYLE_HOLIDAY_BOLD = "bold yellow"


class DayTile(Widget):
    """Einzelne Tageskachel im Kalender."""

    DEFAULT_CSS = """
    DayTile {
        width: 1fr;
        height: 7;
        padding: 0 1;
        border: solid $surface;
    }
    DayTile.weekend {
        background: $surface-darken-2;
        border: solid $surface-darken-1;
    }
    DayTile.holiday {
        background: $surface-darken-2;
        border: solid yellow;
    }
    DayTile.business {
        border: solid green;
    }
    DayTile.fuel {
        border: solid yellow;
    }
    DayTile.outside {
        background: $surface-darken-2;
    }
    DayTile.today {
        border: double $accent;
    }
    DayTile.blacklisted {
        border: double red;
        background: $surface-darken-3;
    }
    DayTile.tank-zu-wenig-km {
        border-bottom: heavy red;
    }
    DayTile.tank-zu-viele-km {
        border-bottom: heavy yellow;
    }
    """

    TANK_BALKEN_BREITE = 10

    def __init__(
        self,
        day: date,
        trip_day: TripDay | None = None,
        is_outside: bool = False,
        holiday_name: str = "",
        blacklist_reason: str = "",
        tank_verlauf: TankVerlauf | None = None,
        diary_entries: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self._diary = diary_entries or []
        self._tank_verlauf = tank_verlauf
        self._date = day
        self._trip_day = trip_day
        self._is_outside = is_outside
        self._holiday_name = holiday_name
        self._blacklist_reason = blacklist_reason

    def on_mount(self) -> None:
        """Setzt CSS-Klassen basierend auf Tagtyp."""
        if self._diary:
            # Als Text, damit eckige Klammern in einer Notiz nicht als Markup gelten
            self.tooltip = Text("\n\n".join(str(entry["text"]) for entry in self._diary))

        if self._is_outside:
            self.add_class("outside")
        elif self._blacklist_reason:
            self.add_class("blacklisted")
        elif self._date.weekday() >= 5:
            self.add_class("weekend")
        elif self._holiday_name:
            self.add_class("holiday")
        elif self._trip_day and self._trip_day.has_business:
            self.add_class("business")

        # Tanktage gelb markieren — unabhaengig von weekend/holiday/business,
        # damit auch Samstags-Tankungen sichtbar sind.
        if not self._is_outside and self._trip_day and self._trip_day.has_fuel:
            self.add_class("fuel")

        if self._date == date.today():
            self.add_class("today")

        abschnitt = (
            None if self._is_outside or self._tank_verlauf is None else self._tank_verlauf.abschnitt_fuer(self._date)
        )
        if abschnitt is not None and abschnitt.status != STATUS_OK:
            self.add_class("tank-zu-wenig-km" if abschnitt.status == STATUS_ZU_WENIG_KM else "tank-zu-viele-km")

    def render(self) -> RenderResult:
        """Rendert die Kachel, unten mit Tankstand und am Tanktag mit Soll und Ist."""
        inhalt = Text()
        for entry in self._diary:
            # Die Kennung haengt am Zeichen, on_click erkennt daran den Klick auf den Stift
            farbe = Style(color=None if entry["done"] else "yellow", dim=bool(entry["done"]), bold=not entry["done"])
            inhalt.append("\u270e", style=farbe + Style(meta={"diary_id": int(entry["id"])}))
            inhalt.append(" ")
        inhalt.append_text(self._render_inhalt())
        if self._is_outside or self._tank_verlauf is None:
            return inhalt
        tankzeilen = self._tankzeilen(self._tank_verlauf)
        if not tankzeilen:
            return inhalt

        # Der Tank steht immer unten, der Tagesinhalt wird bei Platzmangel oben gekuerzt
        breite = max(1, self.content_size.width)
        frei = max(0, self.content_size.height - len(tankzeilen))
        zeilen = list(inhalt.wrap(self.app.console, breite))[:frei]
        zeilen += [Text("")] * (frei - len(zeilen))
        return Text("\n").join(zeilen + tankzeilen)

    def _tankzeilen(self, verlauf: TankVerlauf) -> list[Text]:
        """Soll/Ist am Tanktag eines auffaelligen Abschnitts, darunter der Fuellstandsbalken."""
        zeilen: list[Text] = []
        endet = verlauf.abschnitt_endet_am(self._date)
        if endet is not None and endet.status != STATUS_OK:
            stil = _STYLE_ERROR if endet.status == STATUS_ZU_WENIG_KM else "bold yellow"
            zeilen.append(
                Text(
                    t("calendar.tank_soll_ist", soll=f"{endet.liter_soll:.0f}", ist=f"{endet.liter_ist:.0f}"),
                    style=stil,
                )
            )
            differenz = endet.km_differenz(verlauf.sollverbrauch)
            schluessel = "calendar.tank_km_fehlen" if differenz > 0 else "calendar.tank_km_zuviel"
            zeilen.append(Text(t(schluessel, km=format_km(abs(differenz))), style=stil))

        stand = verlauf.stand_am(self._date)
        if stand is not None:
            zeilen.append(self._tankbalken(stand, verlauf.tankinhalt))
        return zeilen

    def _tankbalken(self, stand: float, tankinhalt: float) -> Text:
        """Fuellstand als Balken, unter null rot: dann fehlt eine Tankung oder es sind zu viele km."""
        anteil = max(0.0, min(1.0, stand / tankinhalt))
        voll = round(anteil * self.TANK_BALKEN_BREITE)
        if stand < 0:
            farbe = "red"
        elif anteil < 0.25:
            farbe = "dark_orange"
        else:
            farbe = "green" if anteil >= 0.5 else "yellow"
        balken = Text("\u2595", style=_STYLE_MUTED)
        balken.append("\u2588" * voll, style=farbe)
        balken.append("\u2591" * (self.TANK_BALKEN_BREITE - voll), style=_STYLE_MUTED)
        balken.append("\u258f", style=_STYLE_MUTED)
        balken.append(f" {stand:.0f}L", style="bold red" if stand < 0 else farbe)
        return balken

    def _render_inhalt(self) -> Text:
        """Rendert den Tagesinhalt ohne Tankanzeige."""
        text = Text()
        day_num = str(self._date.day)
        weekday = weekday_short(self._date.weekday())

        if self._is_outside:
            text.append(f"{day_num} {weekday}", style="dim")
            return text

        # Blacklist: rot mit Grund anzeigen
        if self._blacklist_reason:
            text.append(f"{day_num} {weekday} ", style=_STYLE_ERROR)
            text.append(t("calendar.blocked"), style=_STYLE_ERROR)
            text.append("\n")
            text.append(self._blacklist_reason, style="red italic")
            if self._trip_day and self._trip_day.has_business:
                text.append(
                    f"\n{format_km(self._trip_day.km_total)} {t('calendar.km_business_warning')}",
                    style=_STYLE_ERROR,
                )
            elif self._trip_day and self._trip_day.trips:
                text.append(f"\n{format_km(self._trip_day.km_total)} km", style=_STYLE_MUTED)
            return text

        is_weekend = self._date.weekday() >= 5

        has_warnable_business = False
        if self._trip_day and self._trip_day.has_business:
            has_warnable_business = any(
                trip.category == "business" and not is_business_meal(trip.purpose) for trip in self._trip_day.trips
            )

        if self._holiday_name and has_warnable_business:
            assert self._trip_day is not None, "has_warnable_business setzt einen TripDay voraus"
            text.append(f"{day_num} {weekday} ", style=_STYLE_ERROR)
            text.append(t("calendar.warning"), style=_STYLE_ERROR)
            text.append(f"\n{self._holiday_name}", style="red italic")
            text.append(
                f"\n{format_km(self._trip_day.km_total)} {t('calendar.km_business_warning')}",
                style=_STYLE_ERROR,
            )
            return text

        if is_weekend and has_warnable_business:
            assert self._trip_day is not None, "has_warnable_business setzt einen TripDay voraus"
            text.append(f"{day_num} {weekday} ", style=_STYLE_ERROR)
            text.append(t("calendar.warning"), style=_STYLE_ERROR)
            text.append(
                f"\n{format_km(self._trip_day.km_total)} {t('calendar.km_business_warning')}",
                style=_STYLE_ERROR,
            )
            return text

        if self._holiday_name:
            text.append(f"{day_num} {weekday}", style=_STYLE_HOLIDAY_BOLD)
            text.append(f"\n{self._holiday_name}", style=_STYLE_HOLIDAY)
            if self._trip_day and self._trip_day.trips:
                # Erlaubte Geschaeftsfahrten (Geschaeftsessen) nicht als privat beschriften
                if self._trip_day.has_business:
                    text.append(f"\n{format_km(self._trip_day.km_total)} km", style=f"bold {_STYLE_BUSINESS}")
                else:
                    text.append(
                        f"\n{format_km(self._trip_day.km_total)} {t('calendar.km_private')}",
                        style=_STYLE_MUTED,
                    )
                if self._trip_day.fuel_liters > 0:
                    text.append(f"  {self._trip_day.fuel_liters:.0f}L", style="bold yellow")
            return text

        # Ein erlaubtes Geschaeftsessen am Wochenende laeuft wie ein Werktag, sonst stuende es als privat da
        if is_weekend and not (self._trip_day and self._trip_day.has_business):
            text.append(f"{day_num} {weekday}", style=_STYLE_MUTED)
            if self._trip_day and self._trip_day.trips:
                text.append(
                    f"\n{format_km(self._trip_day.km_total)} {t('calendar.km_private')}",
                    style=_STYLE_MUTED,
                )
                if self._trip_day.fuel_liters > 0:
                    text.append(f"  {self._trip_day.fuel_liters:.0f}L", style="bold yellow")
            return text

        if self._trip_day and self._trip_day.trips:
            td = self._trip_day
            km_style = _STYLE_BUSINESS if td.has_business else _STYLE_MUTED
            text.append(f"{day_num} {weekday} ", style="bold")
            text.append(f"{format_km(td.km_total)} km", style=f"bold {km_style}")
            if td.fuel_liters > 0:
                text.append(f"  {td.fuel_liters:.0f}L", style="bold yellow")
            text.append("\n")
            for trip in td.trips[:2]:
                # Nicht kuerzen: Rich bricht in der Kachelbreite um, ein harter Schnitt verlor Woerter
                label = trip.purpose or trip.category
                if trip.trailer:
                    label = f"{label} [{t('trip.trailer_marker')}]"
                text.append(f"{label}\n", style=_STYLE_MUTED)
        else:
            text.append(f"{day_num} {weekday}", style=_STYLE_MUTED)

        return text

    def on_click(self, event: Click) -> None:
        """Klick: Notiz am Stift oder Fahrt bearbeiten. Doppelklick auf leere Kachel: neue Fahrt.

        An einem Tag ohne Fahrt oeffnet ein Klick irgendwo auf der Kachel die Notiz.
        """
        if self._is_outside:
            return
        diary_id = event.style.meta.get("diary_id")
        if diary_id is not None:
            self.post_message(CalendarView.DiaryRequested(int(diary_id)))
        elif self._trip_day and self._trip_day.trips:
            self.post_message(CalendarView.TripEditRequested(self._trip_day.trips[0]))
        elif self._diary:
            self.post_message(CalendarView.DiaryRequested(int(self._diary[0]["id"])))
        elif event.chain > 1:
            self.post_message(CalendarView.NewTripRequested(self._date))


class WeekRow(Horizontal):
    """Eine Wochenzeile mit 7 Tageskacheln."""

    DEFAULT_CSS = """
    WeekRow {
        height: 7;
        width: 1fr;
    }
    """


class CalendarView(Vertical):
    """Monatskalender mit farbigen Tageskacheln."""

    class TripEditRequested(Message):
        """Wird gesendet wenn der Benutzer einen Trip im Kalender anklickt."""

        def __init__(self, trip: Trip) -> None:
            super().__init__()
            self.trip = trip

    class NewTripRequested(Message):
        """Wird gesendet bei Doppelklick auf eine leere Kalender-Kachel."""

        def __init__(self, day: date) -> None:
            super().__init__()
            self.day = day

    class DiaryRequested(Message):
        """Wird gesendet wenn der Benutzer eine Notiz im Kalender anklickt."""

        def __init__(self, entry_id: int) -> None:
            super().__init__()
            self.entry_id = entry_id

    DEFAULT_CSS = """
    CalendarView {
        height: 1fr;
        min-height: 10;
        border: solid $accent;
    }
    """

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._last_month_data: MonthData | None = None
        self._last_holidays: dict[date, str] = {}
        self._blacklist_map: dict[date, str] = {}
        self._show_blacklist: bool = False
        self._tank_verlauf: TankVerlauf | None = None
        self._diary: dict[str, list[dict[str, Any]]] = {}

    def load_data(
        self,
        month_data: MonthData,
        holidays: dict[date, str] | None = None,
        category_colors: dict[str, str] | None = None,
        blacklist_map: dict[date, str] | None = None,
        tank_verlauf: TankVerlauf | None = None,
        diary_entries: list[dict[str, Any]] | None = None,
    ) -> None:
        """Baut den Kalender fuer den gegebenen Monat.

        Args:
            month_data: Monatsdaten mit Fahrten.
            holidays: Feiertage im Monat.
            category_colors: Unbenutzt (Legacy, bleibt fuer API-Kompatibilitaet).
            blacklist_map: Gesperrte Tage (date -> Grund). Aktualisiert internen Stand.
            tank_verlauf: Fuellstand und Tankabschnitte ueber das ganze Fahrtenbuch, None blendet den Tank aus.
            diary_entries: Notizen aus dem Tagebuch, die neuesten zuerst.
        """
        del category_colors
        self._last_month_data = month_data
        self._last_holidays = holidays if holidays is not None else {}
        if blacklist_map is not None:
            self._blacklist_map = blacklist_map
        self._tank_verlauf = tank_verlauf
        self._diary = {}
        for entry in reversed(diary_entries or []):
            self._diary.setdefault(str(entry["date"]), []).append(entry)
        self._build_tiles()

    def toggle_blacklist(self) -> bool:
        """Schaltet Blacklist-Markierung ein/aus. Gibt neuen Status zurueck."""
        self._show_blacklist = not self._show_blacklist
        self._build_tiles()
        return self._show_blacklist

    @property
    def blacklist_visible(self) -> bool:
        return self._show_blacklist

    def _build_tiles(self) -> None:
        """Baut alle Tageskacheln neu auf."""
        for widget in self.query("WeekRow"):
            widget.remove()

        if self._last_month_data is None:
            return

        month_data = self._last_month_data
        holidays = self._last_holidays
        active_blacklist = self._blacklist_map if self._show_blacklist else {}

        trip_days = {td.day: td for td in month_data.trip_days}
        year = month_data.year
        month = month_data.month
        cal = calendar.Calendar(firstweekday=0)
        weeks = cal.monthdatescalendar(year, month)

        for week in weeks:
            row = WeekRow()
            self.mount(row)
            for d in week:
                is_outside = d.month != month
                td = trip_days.get(d) if not is_outside else None
                holiday = holidays.get(d, "") if not is_outside else ""
                bl_reason = active_blacklist.get(d, "") if not is_outside else ""
                tile = DayTile(
                    day=d,
                    trip_day=td,
                    is_outside=is_outside,
                    holiday_name=holiday,
                    blacklist_reason=bl_reason,
                    tank_verlauf=self._tank_verlauf,
                    diary_entries=None if is_outside else self._diary.get(d.isoformat()),
                )
                row.mount(tile)
