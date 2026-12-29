"""Namen und Zwecke stehen in Rueckfragen woertlich da, nicht als Markup."""

from __future__ import annotations

import pytest
from textual.app import App
from textual.widgets import Static

from christo.app import FahrtenbuchApp
from christo.screens.confirm_screen import ConfirmScreen

BOESE = "Hof [Kremmen] [/x] [@click=app.quit]KLICK[/]"


async def test_rueckfrage_zeigt_den_namen_woertlich() -> None:
    app: App[None] = App()
    async with app.run_test() as pilot:
        await app.push_screen(ConfirmScreen(title=BOESE, message=BOESE, confirm_label="Ja"))
        await pilot.pause()
        assert str(app.screen.query_one("#title", Static).render()) == BOESE
        assert str(app.screen.query_one("#message", Static).render()) == BOESE


def test_meldungen_sind_nie_markup(monkeypatch: pytest.MonkeyPatch) -> None:
    """Widgets reichen ``markup=True`` von sich aus durch, auch das muss ins Leere laufen."""
    gesehen: list[object] = []
    monkeypatch.setattr(App, "notify", lambda self, message, *, markup=True, **rest: gesehen.append(markup))
    FahrtenbuchApp.notify(FahrtenbuchApp.__new__(FahrtenbuchApp), "Titel [/x]")
    FahrtenbuchApp.notify(FahrtenbuchApp.__new__(FahrtenbuchApp), "Titel [/x]", markup=True)
    assert gesehen == [False, False]
