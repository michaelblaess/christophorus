"""Dialog fuer eine Adresse: anlegen, bearbeiten, loeschen. Die Wohnung hat nur die Anschrift."""

from __future__ import annotations

from typing import Any

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Select, Static

from christo.i18n import t
from christo.services.adressbuch import KATEGORIE_WOHNUNG, KATEGORIEN, Adresse, speichere
from christo.services.database import Database
from christo.widgets.address_view import kategorie_text


def _km_text(km: float) -> str:
    if km <= 0:
        return ""
    return str(int(km)) if float(km).is_integer() else f"{km:g}".replace(".", ",")


def _km_wert(text: str) -> float | None:
    roh = text.strip().replace(",", ".")
    if not roh:
        return 0.0
    try:
        wert = float(roh)
    except ValueError:
        return None
    return wert if wert >= 0 else None


class AddressEditScreen(ModalScreen[bool | None]):
    """Bearbeitet eine Adresse. Rueckgabe True, wenn sich etwas geaendert hat."""

    DEFAULT_CSS = """
    AddressEditScreen {
        align: center middle;
    }
    AddressEditScreen > Vertical {
        width: 80;
        height: auto;
        border: double $accent;
        background: $surface;
        padding: 1 2;
    }
    AddressEditScreen .detail-title {
        text-style: bold;
        color: $accent;
        margin-bottom: 1;
    }
    AddressEditScreen .feld {
        height: 3;
    }
    AddressEditScreen .feld Label {
        width: 16;
        padding: 1 1 0 0;
    }
    AddressEditScreen .feld Input,
    AddressEditScreen .feld Select {
        width: 1fr;
    }
    AddressEditScreen .button-row {
        height: 3;
        margin-top: 1;
        align: right middle;
    }
    AddressEditScreen Button {
        margin-left: 1;
    }
    """

    BINDINGS = [
        Binding("escape", "cancel", "close"),
        Binding("ctrl+s", "save", "save", show=False),
    ]

    def __init__(self, database: Database, adresse: Adresse | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._database = database
        self._adresse = adresse
        self._wohnung = adresse is not None and adresse.ist_wohnung

    def compose(self) -> ComposeResult:
        a = self._adresse
        neu = a is None
        if self._wohnung:
            titel = t("addresses.title_home")
        else:
            titel = t("addresses.title_new") if neu else t("addresses.title_edit")
        with Vertical():
            yield Static(titel, classes="detail-title")
            if not self._wohnung:
                with Horizontal(classes="feld"):
                    yield Label(t("addresses.label.category"))
                    yield Select(
                        [(kategorie_text(k), k) for k in KATEGORIEN],
                        value=a.kategorie if a is not None and a.kategorie in KATEGORIEN else "other",
                        allow_blank=False,
                        id="adr-kategorie",
                    )
                with Horizontal(classes="feld"):
                    yield Label(t("settings.label.address_name"))
                    yield Input(value=a.name if a else "", id="adr-name")
            with Horizontal(classes="feld"):
                yield Label(t("settings.label.address_addr"))
                yield Input(value=a.anschrift if a else "", id="adr-anschrift")
            if not self._wohnung:
                with Horizontal(classes="feld"):
                    yield Label(t("settings.label.address_km"))
                    yield Input(value=_km_text(a.km) if a else "", id="adr-km", placeholder="km")
                if a is not None and a.fahrten:
                    yield Static(t("addresses.usage_hint", count=a.fahrten), classes="hint")
            with Horizontal(classes="button-row"):
                if not neu and not self._wohnung:
                    yield Button(t("settings.btn_delete"), variant="error", id="adr-loeschen")
                yield Button(t("addresses.btn_save"), variant="primary", id="adr-speichern")
                yield Button(t("addresses.btn_cancel"), id="adr-abbrechen")

    def on_mount(self) -> None:
        ziel = "#adr-anschrift" if self._wohnung else "#adr-name"
        self.query_one(ziel, Input).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "adr-speichern":
            self.action_save()
        elif event.button.id == "adr-abbrechen":
            self.action_cancel()
        elif event.button.id == "adr-loeschen":
            self._loeschen()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def action_save(self) -> None:
        anschrift = self.query_one("#adr-anschrift", Input).value
        if self._wohnung:
            speichere(self._database, 0, KATEGORIE_WOHNUNG, "", anschrift, 0.0)
            self.dismiss(True)
            return
        name = self.query_one("#adr-name", Input).value.strip()
        if not name:
            self.notify(t("addresses.name_missing"), severity="warning")
            return
        km = _km_wert(self.query_one("#adr-km", Input).value)
        if km is None:
            self.notify(t("addresses.km_invalid"), severity="warning")
            return
        kategorie = str(self.query_one("#adr-kategorie", Select).value)
        adresse_id = self._adresse.id if self._adresse is not None else 0
        speichere(self._database, adresse_id, kategorie, name, anschrift, km)
        self.dismiss(True)

    def _loeschen(self) -> None:
        from christo.screens.confirm_screen import ConfirmScreen

        a = self._adresse
        if a is None:
            return

        def bestaetigt(ok: bool | None) -> None:
            if ok:
                self._database.delete_address(a.id)
                self.dismiss(True)

        self.app.push_screen(
            ConfirmScreen(
                title=t("addresses.delete_title"),
                message=t("addresses.delete_msg", name=a.name, count=a.fahrten),
                confirm_label=t("confirm.confirm_label_delete"),
            ),
            callback=bestaetigt,
        )
