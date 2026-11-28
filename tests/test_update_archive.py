"""Mise à jour d'une archive avec un export plus récent, et réimportation :
seuls les nouveaux messages apparaissent ; données personnelles et calculées conservées."""

from __future__ import annotations

import shutil

from database.db_manager import Database
from database.repositories import LibraryRepository
from database.search_engine import SearchEngine, SearchQuery
from importer.import_manager import import_path
from services import media_text as mt
from services.personal_data import PersonalData
from services.semantic_search import OllamaSemanticProvider
from services.ollama_client import OllamaClient
from tests.conftest import build_synthetic_exports, msg


class FakeOcr:
    source, label, langs = mt.OCR, "faux OCR", "fra"

    def available(self):
        return True

    def run(self, path):
        return "PANNEAU GARE CENTRALE" if "florence" in path.name else ""


def _newer_export(a, root):
    """Copie de l'export « Voyage » complétée d'un message plus récent (export ultérieur)."""
    b = root / "ExportVoyage-2026"
    shutil.copytree(a, b)
    html = (b / "messages.html").read_text()
    extra = msg(9, '<div class="text">Album photo partagé, merci à tous</div>', sender="Léa",
                title="20.07.2025 18:00:00 UTC+02:00")
    marker = "\n</div></div></div></body>"
    assert html.count(marker) == 1
    (b / "messages.html").write_text(html.replace(marker, extra + marker))
    return b


def _setup(tmp_path):
    from tests.test_ai_local import FakeOllama
    a, _ = build_synthetic_exports(tmp_path / "exports")
    db = Database(tmp_path / "lib.sqlite")
    repo = LibraryRepository(db)
    repo.save_import(import_path(a), a)
    voyage = repo.list_conversations()[0]
    PersonalData(db).toggle_favorite(voyage.id, 3)
    mt.MediaTextService(db, repo).process(FakeOcr())
    provider = OllamaSemanticProvider(db, OllamaClient(opener=FakeOllama()), "nomic-embed-text:latest")
    provider.index_pending()
    return a, db, repo, voyage, provider


def test_newer_export_keeps_derived_and_personal_data(tmp_path):
    a, db, repo, voyage, provider = _setup(tmp_path)
    indexed = provider.indexed_count()
    b = _newer_export(a, tmp_path / "exports")
    summary = repo.save_import(import_path(b), b)
    assert summary.new_messages == 1 and summary.duplicates == 8
    assert summary.carried_over > 0 and "reportées" in summary.to_text()
    old_id = next(x.id for x in repo.list_archives() if x.name == "ExportVoyage")
    assert repo.compare_archives(old_id, summary.archive_id) == {"only_old": 0, "only_new": 1}
    # Recherche dans le texte de l'image et par le sens : toujours disponibles, sans doublon
    page = SearchEngine(db).search(SearchQuery("panneau"))
    assert page.total == 1 and page.hits[0].media_text_source == "ocr"
    assert provider.indexed_count() == indexed          # les copies affichées ont leurs vecteurs
    assert provider.pending_count() == 1                # seul le nouveau message reste à indexer
    # L'ancienne archive retirée : rien n'est perdu
    repo.delete_archive(old_id)
    assert SearchEngine(db).search(SearchQuery("panneau")).total == 1
    assert provider.indexed_count() == indexed
    assert PersonalData(db).is_favorite(voyage.id, 3)
    rows = repo.messages_after(voyage.id, -1, 100)
    assert any(r.message_id == 9 for r in rows)
    m6 = next(r for r in rows if r.message_id == 6)
    assert m6.media[0].extracted_text == "PANNEAU GARE CENTRALE"


def test_reimport_same_path_keeps_derived_data(tmp_path):
    a, db, repo, voyage, provider = _setup(tmp_path)
    indexed = provider.indexed_count()
    n_texts = db.conn.execute("SELECT COUNT(*) FROM media_texts").fetchone()[0]
    summary = repo.save_import(import_path(a), a)
    assert summary.replaced and summary.carried_over >= indexed + n_texts
    assert db.conn.execute("SELECT COUNT(*) FROM media_texts").fetchone()[0] == n_texts
    assert provider.indexed_count() == indexed
    assert SearchEngine(db).search(SearchQuery("panneau")).total == 1
    # Un message dont le texte a changé n'hérite pas de son ancien vecteur
    html = (a / "messages.html").read_text().replace("Le train de nuit est parfait", "Le bus de nuit est parfait")
    (a / "messages.html").write_text(html)
    repo.save_import(import_path(a), a)
    assert provider.indexed_count() == indexed - 1 and provider.pending_count() == 1


def test_update_from_main_window(qapp, tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QMessageBox

    from app.main_window import MainWindow
    from app.settings import AppSettings
    a, db, repo, voyage, provider = _setup(tmp_path)
    db.close()
    b = _newer_export(a, tmp_path / "exports")
    st = AppSettings(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    st.s.clear()
    asked = []
    for name in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, staticmethod(lambda *a, **k: QMessageBox.Ok))
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: (asked.append(a[2]),
                                                                                QMessageBox.Yes)[1]))
    monkeypatch.setattr(MainWindow, "show_import_report", lambda self, text: None)
    w = MainWindow(tmp_path / "lib.sqlite", st)
    old_id = w.repo.list_archives()[0].id
    w.update_archive(old_id, str(b))
    import time
    deadline = time.monotonic() + 30
    while w._import_thread is not None and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.02)
    qapp.processEvents()
    assert asked and "1 nouveau" in asked[-1]
    assert [x.name for x in w.repo.list_archives()] == ["ExportVoyage-2026"]   # ancienne retirée (accord simulé)
    w.close()
