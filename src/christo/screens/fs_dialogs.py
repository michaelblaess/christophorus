"""Datei- und Ordnerdialoge aus textual-fspicker, einheitlich vorbelegt.

Dieselbe Bibliothek liefert schon den Speichern-Dialog des Exports
(`export_save_screen`). Hier kommen Belegauswahl und Ordnerauswahl dazu, damit
alle Dateidialoge der Anwendung gleich aussehen und sich gleich bedienen.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from textual_fspicker import FileOpen, Filters, SelectDirectory

from christo.i18n import t
from christo.services import document_store


def existing_dir(*candidates: str | Path | None) -> Path:
    """Das erste Verzeichnis aus der Liste, das es gibt, sonst das Heimatverzeichnis.

    textual-fspicker geht bei einem nicht vorhandenen Startverzeichnis mit einem
    Fehlerbildschirm hoch, deshalb wird jeder Kandidat geprueft.
    """
    for candidate in candidates:
        if candidate and Path(candidate).is_dir():
            return Path(candidate)
    return Path.home()


def is_receipt(path: Path) -> bool:
    """Ob die Datei eine Endung hat, die als Beleg angenommen wird (Foto, PDF)."""
    return path.suffix.lower() in document_store.ALLOWED_SUFFIXES


def receipt_dialog(start: Iterable[str | Path | None]) -> FileOpen:
    """Der Dialog zum Anhaengen eines Belegs, Filter zuerst auf Fotos und PDF."""
    return FileOpen(
        location=existing_dir(*start),
        title=t("filepicker.title"),
        open_button=t("filepicker.btn_select"),
        cancel_button=t("filepicker.btn_cancel"),
        filters=Filters(
            (t("filepicker.filter_receipts"), is_receipt),
            (t("filepicker.filter_all"), lambda _path: True),
        ),
    )


def directory_dialog(start: Iterable[str | Path | None]) -> SelectDirectory:
    """Der Dialog zur Wahl eines Ordners (Basisverzeichnis oder Fahrtenbuch)."""
    return SelectDirectory(
        location=existing_dir(*start),
        title=t("start.pick_dir_title"),
        select_button=t("filepicker.btn_select"),
        cancel_button=t("filepicker.btn_cancel"),
    )
