"""Der Startdialog findet die Fahrtenbuecher im Basisverzeichnis."""

from __future__ import annotations

from pathlib import Path

from textual.app import App
from textual.widgets import Button, Input

from christo.models.settings import GlobalConfig
from christo.models.vehicle import Vehicle
from christo.screens.start_screen import StartResult, StartScreen, logbooks_in
from christo.services.fahrtenbuch import Fahrtenbuch


def _fahrtenbuch(ordner: Path) -> Path:
    Fahrtenbuch.create(ordner, Vehicle(name=ordner.name)).close()
    return ordner


def test_logbooks_in_lists_only_real_logbooks(tmp_path: Path) -> None:
    _fahrtenbuch(tmp_path / "Mazda CX-5 (2025)")
    _fahrtenbuch(tmp_path / "Ford Puma (2026)")
    (tmp_path / "leer").mkdir()
    (tmp_path / "notiz.txt").write_text("x", encoding="utf-8")
    assert [p.name for p in logbooks_in(tmp_path)] == ["Ford Puma (2026)", "Mazda CX-5 (2025)"]
    assert logbooks_in(tmp_path / "gibt-es-nicht") == []


class _Rahmen(App[None]):
    def __init__(self, config: GlobalConfig) -> None:
        super().__init__()
        self.config_ = config
        self.ergebnis: StartResult | None = None

    def on_mount(self) -> None:
        def merken(wert: StartResult | None) -> None:
            self.ergebnis = wert

        self.push_screen(StartScreen(self.config_), merken)


async def test_a_logbook_in_the_base_dir_opens_with_one_click(tmp_path: Path) -> None:
    mazda = _fahrtenbuch(tmp_path / "Mazda CX-5 (2025)")
    puma = _fahrtenbuch(tmp_path / "Ford Puma (2026)")
    config = GlobalConfig(last_base_dir=str(tmp_path), recent_paths=[str(mazda)])
    config.save = lambda: None  # type: ignore[method-assign]
    app = _Rahmen(config)
    async with app.run_test(size=(140, 60)) as pilot:
        await pilot.pause()
        knoepfe = [b for b in app.screen.query(Button) if "Ford Puma (2026)" in str(b.label)]
        # Der Mazda steht schon unter "Zuletzt geoeffnet", der Puma kommt aus dem Basisverzeichnis
        assert len(knoepfe) == 1
        assert sum(1 for b in app.screen.query(Button) if "Mazda CX-5 (2025)" in str(b.label)) == 1
        knoepfe[0].press()
        await pilot.pause()
    assert app.ergebnis == (str(puma), None)


async def test_open_with_only_the_base_dir_names_the_logbooks(tmp_path: Path) -> None:
    _fahrtenbuch(tmp_path / "Ford Puma (2026)")
    config = GlobalConfig(last_base_dir=str(tmp_path), recent_paths=[])
    config.save = lambda: None  # type: ignore[method-assign]
    app = _Rahmen(config)
    meldungen: list[str] = []
    async with app.run_test(size=(140, 60)) as pilot:
        await pilot.pause()
        app.screen.notify = lambda text, **_: meldungen.append(str(text))  # type: ignore[method-assign]
        app.screen.query_one("#btn-open", Button).press()
        await pilot.pause()
    assert app.ergebnis is None
    assert len(meldungen) == 1 and "Ford Puma (2026)" in meldungen[0]


async def test_picking_a_logbook_folder_opens_it(tmp_path: Path) -> None:
    puma = _fahrtenbuch(tmp_path / "Ford Puma (2026)")
    config = GlobalConfig(last_base_dir="", recent_paths=[])
    config.save = lambda: None  # type: ignore[method-assign]
    app = _Rahmen(config)
    async with app.run_test(size=(140, 60)) as pilot:
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, StartScreen)
        assert screen.query_one("#btn-pick-dir", Button)
        screen._on_directory_picked(puma)
        await pilot.pause()
    assert app.ergebnis == (str(puma), None)
    assert config.last_base_dir == str(tmp_path)


async def test_picking_another_folder_makes_it_the_base_dir(tmp_path: Path) -> None:
    _fahrtenbuch(tmp_path / "Ford Puma (2026)")
    config = GlobalConfig(last_base_dir="", recent_paths=[])
    config.save = lambda: None  # type: ignore[method-assign]
    app = _Rahmen(config)
    async with app.run_test(size=(140, 60)) as pilot:
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, StartScreen)
        screen._on_directory_picked(tmp_path)
        await pilot.pause()
        assert screen.query_one("#input-base-dir", Input).value == str(tmp_path)
        assert app.screen is screen  # Dialog bleibt offen


async def test_the_pick_button_is_visible_and_opens_the_folder_dialog(tmp_path: Path) -> None:
    from textual_fspicker import SelectDirectory

    config = GlobalConfig(last_base_dir=str(tmp_path), recent_paths=[])
    config.save = lambda: None  # type: ignore[method-assign]
    app = _Rahmen(config)
    async with app.run_test(size=(140, 45)) as pilot:
        await pilot.pause()
        knopf = app.screen.query_one("#btn-pick-dir", Button)
        feld = app.screen.query_one("#input-base-dir", Input)
        assert knopf.region.width > 4 and knopf.region.right <= app.screen.region.right
        assert feld.region.width > 20
        knopf.press()
        await pilot.pause()
        assert isinstance(app.screen, SelectDirectory)
