"""Dialog fuer eine Notiz im Tagebuch: anlegen, bearbeiten, loeschen, Fahrt anlegen."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, Static, TextArea

from christo.i18n import t
from christo.services.database import Database
from christo.services.formatting import de_to_iso, format_km, iso_to_de, parse_km

_KM = re.compile(r"^[\d.\s]+$")


@dataclass(frozen=True)
class DiaryResult:
    """Was im Dialog passiert ist. Bei "trip" oeffnet die App danach eine neue Fahrt."""

    entry_id: int
    action: Literal["saved", "deleted", "trip"]


def _iso_oder_leer(text: str) -> str:
    """Ein deutsches Datum als ISO, leer wenn es das Datum nicht gibt."""
    iso = de_to_iso(text.strip())
    try:
        return date.fromisoformat(iso).isoformat()
    except ValueError:
        return ""


class DiaryScreen(ModalScreen[DiaryResult | None]):
    """Bearbeitet eine Notiz. Rueckgabe None heisst: nichts geaendert."""

    DEFAULT_CSS = """
    DiaryScreen {
        align: center middle;
    }
    DiaryScreen > Vertical {
        width: 110;
        max-width: 95%;
        height: 36;
        max-height: 95%;
        border: thick $accent;
        background: $surface;
        padding: 1 2;
    }
    DiaryScreen #title {
        text-align: center;
        text-style: bold;
        margin-bottom: 1;
    }
    DiaryScreen .feld {
        height: 3;
    }
    DiaryScreen .feld Label {
        padding: 1 1 0 0;
    }
    DiaryScreen #diary-date {
        width: 18;
    }
    DiaryScreen #btn-date-picker {
        width: 5;
        min-width: 5;
        margin: 0 4 0 1;
    }
    DiaryScreen #diary-km {
        width: 18;
    }
    DiaryScreen .textkopf {
        height: 1;
        margin-top: 1;
    }
    DiaryScreen .textkopf Label {
        width: 1fr;
    }
    DiaryScreen #diary-text {
        height: 1fr;
        min-height: 4;
    }
    DiaryScreen .hinweis {
        height: auto;
        max-height: 4;
        color: $text-muted;
    }
    DiaryScreen .button-row {
        height: 3;
        margin-top: 1;
        align: right middle;
    }
    DiaryScreen Button {
        min-width: 11;
        margin-left: 1;
    }
    """

    BINDINGS = [
        Binding("escape", "cancel", "cancel"),
        Binding("ctrl+s", "save", "save"),
    ]

    def __init__(self, database: Database, entry: dict[str, Any] | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._database = database
        self._entry = entry

    def compose(self) -> ComposeResult:
        entry = self._entry
        km = entry["odometer"] if entry is not None else None
        with Vertical():
            yield Static(t("diary.title_new") if entry is None else t("diary.title_edit"), id="title")
            with Horizontal(classes="feld"):
                yield Label(t("trip.label.date"))
                yield Input(
                    value=iso_to_de(str(entry["date"])) if entry is not None else f"{date.today():%d.%m.%Y}",
                    placeholder=t("trip.placeholder.date_de"),
                    id="diary-date",
                )
                yield Button("...", id="btn-date-picker")
                yield Label(t("diary.label.odometer"))
                yield Input(
                    value=format_km(int(km)) if km is not None else "",
                    placeholder=t("diary.placeholder.odometer"),
                    id="diary-km",
                )
            with Horizontal(classes="textkopf"):
                yield Label(t("diary.label.text"))
                yield Checkbox(
                    t("diary.label.done"),
                    value=bool(entry["done"]) if entry is not None else False,
                    id="diary-done",
                    compact=True,
                )
            yield TextArea(str(entry["text"]) if entry is not None else "", id="diary-text")
            if entry is not None:
                yield Static(self._hinweis(entry), classes="hinweis", markup=False)
            with Horizontal(classes="button-row"):
                if entry is not None:
                    yield Button(t("settings.btn_delete"), variant="error", id="btn-delete")
                yield Button(t("diary.btn_save"), variant="primary", id="btn-save")
                yield Button(t("diary.btn_trip"), id="btn-trip")
                yield Button(t("diary.btn_cancel"), id="btn-cancel")

    def _hinweis(self, entry: dict[str, Any]) -> str:
        """Erfassungsdatum und die Fahrten, die schon aus der Notiz entstanden sind."""

        def zeitpunkt(roh: object) -> str:
            text = str(roh or "")
            return f"{iso_to_de(text[:10])} {text[11:16]}"

        zeilen = [t("diary.created", when=zeitpunkt(entry["created_at"]))]
        if entry["changed_at"]:
            zeilen[0] += t("diary.changed", when=zeitpunkt(entry["changed_at"]))
        fahrten = self._database.get_diary_trips(int(entry["id"]))
        if fahrten:
            liste = ", ".join(f"{iso_to_de(f.date)} {f.time_from} {f.purpose or f.category}" for f in fahrten)
            zeilen.append(t("diary.linked_trips", trips=liste))
        return "\n".join(zeilen)

    def on_mount(self) -> None:
        text = self.query_one("#diary-text", TextArea)
        text.move_cursor(text.document.end)
        text.focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        match event.button.id:
            case "btn-save":
                self.action_save()
            case "btn-trip":
                self._speichern("trip")
            case "btn-delete":
                self._loeschen()
            case "btn-cancel":
                self.action_cancel()
            case "btn-date-picker":
                self._datum_waehlen()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def action_save(self) -> None:
        self._speichern("saved")

    def _speichern(self, action: Literal["saved", "trip"]) -> None:
        iso = _iso_oder_leer(self.query_one("#diary-date", Input).value)
        text = self.query_one("#diary-text", TextArea).text.strip()
        km_text = self.query_one("#diary-km", Input).value.strip()
        km = parse_km(km_text) if _KM.match(km_text) else 0
        if not iso:
            self.notify(t("diary.notify.date_invalid"), severity="error")
            return
        if km_text and km <= 0:
            self.notify(t("diary.notify.odometer_invalid"), severity="error")
            return
        if not text and not km_text:
            self.notify(t("diary.notify.empty"), severity="error")
            return

        done = self.query_one("#diary-done", Checkbox).value
        odometer = km if km_text else None
        try:
            if self._entry is None:
                entry_id = self._database.add_diary_entry(iso, text, odometer, done)
            else:
                entry_id = int(self._entry["id"])
                self._database.update_diary_entry(entry_id, iso, text, odometer, done)
        except Exception as exc:
            # Dialog offen lassen, sonst waere der getippte Text weg
            self.notify(t("diary.notify.save_failed", error=exc), severity="error")
            return
        self.dismiss(DiaryResult(entry_id, action))

    def _loeschen(self) -> None:
        from christo.screens.confirm_screen import ConfirmScreen

        if self._entry is None:
            return
        entry_id = int(self._entry["id"])

        def bestaetigt(ok: bool | None) -> None:
            if ok:
                self._database.delete_diary_entry(entry_id)
                self.dismiss(DiaryResult(entry_id, "deleted"))

        self.app.push_screen(
            ConfirmScreen(
                title=t("diary.delete_title"),
                message=t("diary.delete_msg", date=iso_to_de(str(self._entry["date"]))),
                confirm_label=t("confirm.confirm_label_delete"),
            ),
            callback=bestaetigt,
        )

    def _datum_waehlen(self) -> None:
        from christo.screens.date_picker_screen import DatePickerScreen

        feld = self.query_one("#diary-date", Input)

        def gewaehlt(iso: str | None) -> None:
            if iso is not None:
                feld.value = iso_to_de(iso)

        self.app.push_screen(DatePickerScreen(initial_date=_iso_oder_leer(feld.value)), callback=gewaehlt)
