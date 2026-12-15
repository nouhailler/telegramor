"""Texte des médias : OCR et transcription locaux, avec de FAUX exécutables
(tesseract, whisper-cli, ffmpeg) — aucun moteur réel n'est nécessaire."""

from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

import pytest

from database.search_engine import SearchEngine, SearchQuery
from services import media_text as mt
from services.assistant import Assistant
from services.ollama_client import OllamaClient
from tests.conftest import msg, page, photo_msg


def _script(path: Path, body: str) -> Path:
    """Faux exécutable écrit en Python. Linux : script avec « #! ». Windows :
    lanceur « .cmd » (trouvé par shutil.which grâce à PATHEXT) qui exécute le
    script Python à côté."""
    if os.name == "nt":
        py = path.with_suffix(".py")
        py.write_text(f"import sys\n{body}\n", encoding="utf-8")
        launcher = path.with_suffix(".cmd")
        launcher.write_text(f'@"{sys.executable}" "{py}" %*\r\n', encoding="utf-8")
        return launcher
    path.write_text(f"#!{sys.executable}\nimport sys\n{body}\n")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return path


@pytest.fixture
def fake_bin(tmp_path, monkeypatch):
    d = tmp_path / "bin"
    d.mkdir()
    _script(d / "tesseract", """
if sys.argv[1] == "--list-langs":
    print('List of available languages in "/usr/share" (3):'); print("eng"); print("fra"); print("osd")
    sys.exit(0)
name = sys.argv[1]
if "sienne" in name:
    print("~ | ."); sys.exit(0)                     # bruit : aucune vraie lettre
if "casse" in name:
    sys.stderr.write("Error: image illisible\\n"); sys.exit(1)
print("BILLET TRAIN DE NUIT\\nFlorence S.M.N. 07:12\\n|")
""")
    _script(d / "ffmpeg", """
out = sys.argv[-1]
open(out, "wb").write(b"RIFF fausse conversion")
""")
    _script(d / "whisper-cli", """
args = sys.argv
assert "-l" in args and args[args.index("-l") + 1] == "fr"
wav = args[args.index("-f") + 1]
assert open(wav, "rb").read().startswith(b"RIFF")
print("  On se retrouve devant la gare à huit heures.  ")
""")
    monkeypatch.setenv("PATH", f"{d}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("TAE_SECURE_DIR", str(tmp_path / "memoire"))
    return d


@pytest.fixture
def lib_with_voice(synthetic_lib, tmp_path):
    """Bibliothèque synthétique + une conversation avec un message vocal et une image cassée."""
    from importer.import_manager import import_path
    db, repo, convs = synthetic_lib
    c = tmp_path / "exports" / "ExportVocal"
    (c / "voice_messages").mkdir(parents=True)
    (c / "photos").mkdir()
    (c / "voice_messages" / "audio_1.ogg").write_bytes(b"OggS faux vocal")
    (c / "photos" / "casse.jpg").write_bytes(b"pas une image")
    voice = ('<div class="media_wrap clearfix"><a class="media clearfix pull_left block_link media_voice_message" '
             'href="voice_messages/audio_1.ogg"><div class="fill pull_left"></div><div class="body">'
             '<div class="title bold">Voice message</div><div class="status details">00:04, 9.1 KB</div>'
             '</div></a></div>')
    (c / "messages.html").write_text(page(
        msg(1, voice, sender="Léa", title="10.07.2025 07:00:00 UTC+02:00")
        + photo_msg(2, "photos/casse.jpg", "", sender="Marc", title="10.07.2025 07:05:00 UTC+02:00"),
        name="Rendez-vous"))
    repo.save_import(import_path(c), c)
    return db, repo, {cv.name: cv for cv in repo.list_conversations()}


def test_ocr_with_tesseract_command(lib_with_voice, fake_bin):
    db, repo, convs = lib_with_voice
    eng = mt.TesseractEngine()
    assert eng.available() and eng.langs == "fra+eng" and "fra+eng" in eng.label
    svc = mt.MediaTextService(db, repo)
    pending = svc.pending_count(mt.OCR)
    assert pending == 5                                  # 4 images présentes (dont une illisible) + 1 absente
    steps = []
    s = svc.process(eng, progress=lambda i, n: steps.append((i, n)) or True)
    assert s.processed == 5 and s.missing == 1 and s.errors == 1 and steps[-1] == (5, 5)
    assert "illisible" in s.messages[0]
    st = svc.stats()[mt.OCR]
    assert st["done"] == 5 and st["errors"] == 2
    assert svc.pending_count(mt.OCR) == 0 and svc.pending_count(mt.OCR, retry_errors=True) == 2
    texts = dict(db.conn.execute("SELECT md.file_path, t.text FROM media_texts t JOIN medias md ON md.id = t.media_id"))
    assert texts["photos/sienne.jpg"] == ""                  # bruit filtré
    assert texts["photos/florence.jpg"].startswith("BILLET TRAIN DE NUIT")
    assert "|" not in texts["photos/florence.jpg"].splitlines()

    # Recherche globale : trouvé dans le texte de l'image, signalé comme tel
    eng_search = SearchEngine(db)
    page_ = eng_search.search(SearchQuery("billet"))
    assert page_.total >= 1
    hit = page_.hits[0]
    assert hit.media_text_source == "ocr" and "Texte de l'image" in hit.snippet_html and "<mark>" in hit.snippet_html
    assert eng_search.search(SearchQuery("billet", include_media_text=False)).total == 0
    # « train » : présent dans des messages ET dans l'image, sans doublon de résultat
    both = eng_search.search(SearchQuery("train"), 0, 100)
    assert len({h.pk for h in both.hits}) == len(both.hits) == both.total
    # Le texte est affiché avec le message
    voyage = convs["Voyage en Italie"]
    rows = repo.messages_after(voyage.id, -1, 100)
    m6 = next(r for r in rows if r.message_id == 6)
    assert m6.media[0].extracted_source == "ocr" and "BILLET" in m6.media[0].extracted_text
    # Effacer
    assert svc.clear(mt.OCR) == 5 and eng_search.search(SearchQuery("billet")).total == 0


def test_transcription_whisper_cpp_and_assistant(lib_with_voice, fake_bin, tmp_path):
    db, repo, convs = lib_with_voice
    model = tmp_path / "ggml-small.bin"

    class S:  # réglages minimaux
        whisper_backend, whisper_cpp_model, whisper_language, whisper_model = "auto", "", "fr", "small"
        whisper_allow_download = False

    assert mt.transcription_engine(S) is None or isinstance(mt.transcription_engine(S), mt.FasterWhisperEngine)
    S.whisper_cpp_model = str(model)
    assert not mt.WhisperCppEngine(model).available()        # fichier de modèle absent
    model.write_bytes(b"modele")
    eng = mt.transcription_engine(S)
    assert isinstance(eng, mt.WhisperCppEngine) and eng.available() and "ggml-small.bin" in eng.label
    svc = mt.MediaTextService(db, repo)
    assert svc.pending_count(mt.TRANSCRIPTION) == 1
    s = svc.process(eng)
    assert s.processed == 1 and s.with_text == 1 and s.errors == 0
    assert not list((tmp_path / "memoire").glob("*.wav"))     # audio temporaire effacé
    pk = db.conn.execute("SELECT message_pk FROM media_texts WHERE source = 'transcription'").fetchone()[0]
    assert svc.text_for_message(pk) == "On se retrouve devant la gare à huit heures."
    hit = SearchEngine(db).search(SearchQuery("gare")).hits[0]
    assert hit.media_text_source == "transcription" and "Transcription" in hit.snippet_html

    # L'assistant retrouve et cite la transcription, étiquetée comme telle
    from tests.test_ai_local import FakeOllama
    fake = FakeOllama(answer="Rendez-vous devant la gare [1].")
    asst = Assistant(db, repo, OllamaClient(opener=fake), "qwen2.5:7b")
    sources, _ = asst.retrieve("Où est le rendez-vous à la gare ?")
    src = next(x for x in sources if "gare" in x.text)
    assert "Transcription du message vocal" in src.text
    summary = asst.summarize(convs["Rendez-vous"].id)
    assert any("Transcription du message vocal" in x.text for x in summary.sources)


def test_engine_errors_are_readable(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))                 # aucun exécutable
    e = mt.TesseractEngine()
    assert not e.available() and e.languages() == []
    with pytest.raises(mt.MediaTextError, match="tesseract-ocr"):
        e.run(tmp_path / "x.jpg")
    assert not mt.WhisperCppEngine(None).available()
    assert mt.clean_ocr("  a\n§§ ¤\nBonjour  tout   le monde\n") == "Bonjour tout le monde"


def test_media_text_dialog(qapp, lib_with_voice, fake_bin, monkeypatch):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QMessageBox

    from app.settings import AppSettings
    from ui.media_text_dialog import MediaTextDialog
    db, repo, convs = lib_with_voice
    st = AppSettings(QSettings(str(fake_bin / "s.ini"), QSettings.IniFormat))
    st.s.clear()
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.Yes))
    dlg = MediaTextDialog(st, db.path, [(c.id, c.name) for c in convs.values()])
    assert dlg.ocr_btn.isEnabled() and "5</b> à traiter" in dlg.ocr_status.text()
    assert not dlg.tr_btn.isEnabled()
    changed = []
    dlg.changed.connect(lambda: changed.append(1))
    dlg.start(mt.OCR)
    import time
    deadline = time.monotonic() + 20
    while not changed and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    assert changed and "Terminé" in dlg.result.text()
    assert "0</b> à traiter" in dlg.ocr_status.text()
    dlg.clear(mt.OCR)
    assert "5</b> à traiter" in dlg.ocr_status.text()
    dlg.close()
