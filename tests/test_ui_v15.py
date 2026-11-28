"""Interface des fonctions 1.5 (hors écran) : menus, frise, texte des médias, liens, preuve, mise à jour."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

pytest.importorskip("PySide6.QtWidgets")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QDialog, QMessageBox  # noqa: E402

from app.settings import AppSettings  # noqa: E402
from database.db_manager import Database  # noqa: E402
from database.repositories import LibraryRepository  # noqa: E402
from importer.import_manager import import_path  # noqa: E402
from tests.conftest import build_synthetic_exports  # noqa: E402


@pytest.fixture
def win(qapp, tmp_path, monkeypatch):
    from app.main_window import MainWindow
    a, b = build_synthetic_exports(tmp_path / "exports")
    path = tmp_path / "lib.sqlite"
    with Database(path) as db:
        repo = LibraryRepository(db)
        repo.save_import(import_path(a), a)
        repo.save_import(import_path(b), b)
    st = AppSettings(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    st.s.clear()
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    w = MainWindow(path, st)
    w.show()
    qapp.processEvents()
    yield w
    w.close()


def _menu_texts(win) -> list[str]:
    return [a.text() for m in win.menuBar().actions() for a in m.menu().actions()]


def test_menus_and_dialogs(win, qapp, monkeypatch):
    texts = _menu_texts(win)
    for label in ("Protection par mot de passe…", "Dossier de &preuve…", "Texte des images et transcriptions…",
                  "&Liens, contacts et documents…", "Importer des fichiers &HTML ou JSON…"):
        assert label in texts
    assert not win.act_lock.isEnabled()                       # aucune protection active
    win.open_media_text()
    assert win._media_text.isVisible()
    win._media_text.close()
    win.open_entities()
    import time
    deadline = time.monotonic() + 15
    while win._entities._thread is not None and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    win._entities.scope.setCurrentIndex(0)                    # portée : toutes les conversations
    assert win._entities.tabs.tabText(0) == "Liens (1)"
    win._entities.close()
    opened = []
    monkeypatch.setattr(QDialog, "exec", lambda self: opened.append(type(self).__name__) or 0)
    win.open_evidence()
    win.open_protection()
    assert opened == ["EvidenceDialog", "ProtectionDialog"]
    win.open_library()
    assert win.library_dialog.b_update.toolTip().startswith("Ajouter un export plus récent")


def test_assistant_timeline_rendering(win, qapp):
    from services.assistant import Source, TimelineEvent, TimelineResult
    from ui.assistant_window import AssistantWindow
    convs = win._conversation_choices()
    w = AssistantWindow(win.settings, win.db.path, convs, convs[0][0], win)
    assert not w.time_btn.isEnabled()                         # IA non configurée
    win.settings.ai_enabled, win.settings.ai_chat_model = True, "qwen2.5:7b"
    w.settings_changed()
    assert w.time_btn.isEnabled()
    src = [Source(1, convs[0][0], convs[0][1], 1, 3, "2025-05-12T09:00:00+02:00", "Léa", "On part en juillet")]
    res = TimelineResult([TimelineEvent("2025-07-07", "Départ pour Florence", [1]),
                          TimelineEvent("2025-08-01", "Retour", [], [9])], src, "qwen2.5:7b", "…", "conversation")
    w.show_timeline(res)
    html = w.view.toHtml()
    assert "Départ pour Florence" in html and "non sourcé" in html and "[9?]" in html
    got = []
    w.go_to.connect(lambda c, s: got.append((c, s)))
    from PySide6.QtCore import QUrl
    w._anchor(QUrl("src:1"))
    assert got == [(convs[0][0], 3)]
    w.close()
