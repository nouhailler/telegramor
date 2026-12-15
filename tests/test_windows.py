"""Portabilité Windows : logique testée sur tous les systèmes (le système est
simulé là où c'est nécessaire), et vérifications réelles quand la suite tourne
sous Windows (job CI « windows-latest »)."""

from __future__ import annotations

import os
import types
from pathlib import Path

import pytest

from database import db_manager
from importer.media_scanner import resolve_media_path
from services import dependencies, vault


@pytest.mark.parametrize("rel", [
    "C:\\Windows\\win.ini", "C:/Windows/win.ini", "C:win.ini", "c:photos/x.jpg",
    "\\\\serveur\\partage\\x.jpg", "//serveur/partage/x.jpg", "\\photos\\x.jpg", "/etc/passwd",
])
def test_windows_style_paths_rejected_everywhere(tmp_path, rel):
    """Lecteur, chemin réseau ou racine : refusés avant toute résolution (sous
    Windows, résoudre un chemin réseau contacterait le serveur)."""
    path, err = resolve_media_path(tmp_path, tmp_path, rel)
    assert path is None and err == "chemin absolu"


def test_relative_paths_still_accepted(tmp_path):
    (tmp_path / "photos").mkdir()
    (tmp_path / "photos" / "a.jpg").write_bytes(b"x")
    path, err = resolve_media_path(tmp_path, tmp_path, "photos/a.jpg")
    assert err is None and path == (tmp_path / "photos" / "a.jpg").resolve()
    assert resolve_media_path(tmp_path, tmp_path, "../dehors.jpg")[1] == "chemin hors de l'archive"


def _fake_os(name: str, environ: dict) -> types.SimpleNamespace:
    """Module os simulé : seuls name et environ sont lus (aucun getuid sous Windows)."""
    return types.SimpleNamespace(name=name, environ=environ, chmod=os.chmod)


def test_user_data_dir_per_system(monkeypatch, tmp_path):
    monkeypatch.setattr(db_manager, "os", _fake_os("nt", {"LOCALAPPDATA": str(tmp_path / "Local")}))
    assert db_manager.user_data_dir() == tmp_path / "Local" / "telegram-archive-explorer"
    assert db_manager.default_db_path() == tmp_path / "Local" / "telegram-archive-explorer" / "bibliotheque.sqlite"
    monkeypatch.setattr(db_manager, "os", _fake_os("posix", {"XDG_DATA_HOME": str(tmp_path / "xdg")}))
    assert db_manager.user_data_dir() == tmp_path / "xdg" / "telegram-archive-explorer"
    monkeypatch.setattr(db_manager, "os", _fake_os("nt", {"TAE_DB": str(tmp_path / "x.sqlite")}))
    assert db_manager.default_db_path() == tmp_path / "x.sqlite"


def test_vault_secure_dir_on_windows(monkeypatch, tmp_path):
    """Sous Windows : pas de dossier en mémoire vive, pas de getuid ; la copie de
    travail va dans le dossier de données de l'utilisateur et l'interface doit
    l'annoncer comme étant sur le disque (in_memory = False)."""
    fake = _fake_os("nt", {"LOCALAPPDATA": str(tmp_path / "Local")})
    monkeypatch.setattr(vault, "os", fake)
    monkeypatch.setattr(db_manager, "os", fake)
    path, in_memory = vault.secure_dir()
    assert path == tmp_path / "Local" / "telegram-archive-explorer" / "travail"
    assert path.is_dir() and in_memory is False


def test_install_commands_for_windows():
    by_key = {d.key: d for d in dependencies.DEPENDENCIES}
    st = [dependencies.DependencyStatus(by_key[k], False) for k in ("tesseract", "ffmpeg", "whisper")]
    cmd = dependencies.install_command(st, "windows")
    assert cmd == ("winget install --id UB-Mannheim.TesseractOCR -e ; winget install --id Gyan.FFmpeg -e ; "
                   "# Installation depuis les sources : py -m pip install faster-whisper")
    assert "sudo" not in cmd and "apt" not in cmd
    assert dependencies.install_command([dependencies.DependencyStatus(by_key["qtcore"], True)], "windows") == ""
    assert dependencies.package_label(by_key["ffmpeg"], "windows") == "winget Gyan.FFmpeg"
    assert dependencies.package_label(by_key["ffmpeg"], "debian") == "ffmpeg"


def test_frozen_detection(monkeypatch):
    import sys
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert dependencies.frozen()
    by_key = {d.key: d for d in dependencies.DEPENDENCIES}
    assert dependencies.package_label(by_key["lxml"], "windows") == "inclus dans l'application"


def test_main_calls_freeze_support():
    """Sans freeze_support, chaque processus d'import d'un .exe rouvrirait l'interface."""
    src = (Path(__file__).parents[1] / "main.py").read_text(encoding="utf-8")
    guard = src[src.index('if __name__ == "__main__":'):]
    assert guard.index("freeze_support()") < guard.index("main()")


@pytest.mark.skipif(os.name != "nt", reason="vérification propre à Windows (exécutée dans le job CI Windows)")
def test_real_windows_environment():
    assert dependencies.detect_distribution() == "windows"
    path, in_memory = vault.secure_dir() if not os.environ.get("TAE_SECURE_DIR") else (None, None)
    if path is not None:
        assert in_memory is False and "telegram-archive-explorer" in str(path)
    statuses = {s.dep.key: s for s in dependencies.check_all()}
    assert all(statuses[k].available for k in ("qtcore", "qtgui", "qtwidgets", "qtsvg", "bs4", "lxml"))


def test_settings_are_a_file():
    """Les réglages doivent être un fichier (sauvegarde) : jamais le registre Windows."""
    from PySide6.QtCore import QSettings
    from app.settings import default_qsettings
    s = default_qsettings()
    assert s.format() in (QSettings.IniFormat, QSettings.NativeFormat)
    if os.name == "nt":
        assert s.format() == QSettings.IniFormat and s.fileName().lower().endswith(".ini")
    else:
        assert s.fileName().endswith(".conf") or s.fileName().endswith(".ini")
