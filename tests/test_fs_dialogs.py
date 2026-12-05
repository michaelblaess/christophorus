"""Belegauswahl und Ordnerauswahl aus textual-fspicker."""

from __future__ import annotations

from pathlib import Path

from textual_fspicker import FileOpen, SelectDirectory

from christo.screens.fs_dialogs import directory_dialog, existing_dir, is_receipt, receipt_dialog


def test_the_first_existing_directory_is_the_start(tmp_path: Path) -> None:
    assert existing_dir(None, "", tmp_path / "fehlt", tmp_path) == tmp_path
    assert existing_dir(tmp_path / "fehlt") == Path.home()


def test_only_photos_and_pdfs_count_as_receipts() -> None:
    assert is_receipt(Path("2025-11-30 1159 tanken HEM.JPG"))
    assert is_receipt(Path("rechnung.pdf"))
    assert not is_receipt(Path("notiz.txt"))
    assert not is_receipt(Path("ordner"))


def test_the_dialogs_start_in_an_existing_folder(tmp_path: Path) -> None:
    belege = tmp_path / "belege"
    assert isinstance(receipt_dialog([belege, tmp_path]), FileOpen)
    assert isinstance(directory_dialog([tmp_path / "fehlt", tmp_path]), SelectDirectory)
