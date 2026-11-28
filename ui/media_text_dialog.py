"""Texte des médias : OCR des images et transcription des messages vocaux (locaux)."""

from __future__ import annotations

from html import escape
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QProgressBar, QPushButton, QVBoxLayout,
)

from app import design, icons
from app.settings import AppSettings
from database.db_manager import Database
from services import media_text as mt
from ui.components import dialog_header
from ui.tools_dialogs import run_in_thread

OCR_HINT = "sudo apt install tesseract-ocr tesseract-ocr-fra"
WHISPER_HINT = ("Transcription : installez faster-whisper dans un environnement virtuel (python3 -m pip install "
                "faster-whisper) puis téléchargez une fois le modèle, ou compilez whisper.cpp (exécutable "
                "« whisper-cli ») et indiquez son fichier de modèle ggml-*.bin. FFmpeg est nécessaire pour "
                "whisper.cpp (sudo apt install ffmpeg). Prévoir une machine puissante pour les longs audios.")


class MediaTextDialog(QDialog):
    changed = Signal()

    def __init__(self, settings: AppSettings, db_path: Path, conversations: list[tuple[str, str]],
                 current: str | None = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Texte des images et transcriptions")
        self.settings, self.db_path = settings, db_path
        self._thread = self._worker = None
        self.scope = QComboBox()
        self.scope.addItem("Toute la bibliothèque", None)
        for cid, name in conversations:
            self.scope.addItem(name, cid)
        self.scope.setCurrentIndex(max(0, self.scope.findData(current)))
        self.scope.currentIndexChanged.connect(self.refresh)
        self.retry = QCheckBox("Réessayer les médias en erreur")
        self.retry.toggled.connect(self.refresh)

        # --- OCR ---
        cap1 = QLabel("TEXTE DES IMAGES (OCR)")
        cap1.setProperty("role", "overline")
        self.ocr_status = QLabel()
        self.ocr_status.setWordWrap(True)
        self.ocr_btn = QPushButton("Lire le texte des images")
        self.ocr_btn.setProperty("variant", "primary")
        icons.bind(self.ocr_btn, "image", "surface", 16, "surface", "surface")
        self.ocr_btn.clicked.connect(lambda: self.start(mt.OCR))
        ocr_clear = QPushButton("Effacer")
        ocr_clear.clicked.connect(lambda: self.clear(mt.OCR))
        r1 = QHBoxLayout()
        r1.addWidget(ocr_clear)
        r1.addStretch(1)
        r1.addWidget(self.ocr_btn)

        # --- Transcription ---
        cap2 = QLabel("TRANSCRIPTION DES MESSAGES VOCAUX")
        cap2.setProperty("role", "overline")
        self.backend = QComboBox()
        for key, label in (("auto", "Automatique"), ("faster", "faster-whisper"), ("cpp", "whisper.cpp")):
            self.backend.addItem(label, key)
        self.backend.setCurrentIndex(max(0, self.backend.findData(settings.whisper_backend)))
        self.model = QComboBox()
        self.model.addItems(mt.WHISPER_MODELS)
        self.model.setCurrentText(settings.whisper_model)
        self.cpp_model = QLineEdit(settings.whisper_cpp_model)
        self.cpp_model.setPlaceholderText("Fichier de modèle whisper.cpp (ggml-small.bin…)")
        browse = QPushButton("Parcourir…")
        browse.clicked.connect(self._browse)
        cpp_row = QHBoxLayout()
        cpp_row.addWidget(self.cpp_model, 1)
        cpp_row.addWidget(browse)
        self.language = QComboBox()
        for code, label in (("fr", "Français"), ("en", "Anglais"), ("", "Détection automatique")):
            self.language.addItem(label, code)
        self.language.setCurrentIndex(max(0, self.language.findData(settings.whisper_language)))
        self.allow_download = QCheckBox("Autoriser faster-whisper à télécharger le modèle une fois (Hugging Face) "
                                        "— seul le modèle est téléchargé, aucun audio n'est envoyé")
        self.allow_download.setChecked(settings.whisper_allow_download)
        self.include_video = QCheckBox("Transcrire aussi les vidéos (plus long)")
        for w in (self.backend, self.model, self.language):
            w.currentIndexChanged.connect(self._save_settings)
        self.cpp_model.editingFinished.connect(self._save_settings)
        self.allow_download.toggled.connect(self._save_settings)
        self.include_video.toggled.connect(self.refresh)
        form = QFormLayout()
        form.addRow("Moteur", self.backend)
        form.addRow("Modèle faster-whisper", self.model)
        form.addRow("Modèle whisper.cpp", cpp_row)
        form.addRow("Langue", self.language)
        form.addRow("", self.allow_download)
        form.addRow("", self.include_video)
        self.tr_status = QLabel()
        self.tr_status.setWordWrap(True)
        self.tr_btn = QPushButton("Transcrire")
        self.tr_btn.setProperty("variant", "primary")
        icons.bind(self.tr_btn, "activity", "surface", 16, "surface", "surface")
        self.tr_btn.clicked.connect(lambda: self.start(mt.TRANSCRIPTION))
        tr_clear = QPushButton("Effacer")
        tr_clear.clicked.connect(lambda: self.clear(mt.TRANSCRIPTION))
        r2 = QHBoxLayout()
        r2.addWidget(tr_clear)
        r2.addStretch(1)
        r2.addWidget(self.tr_btn)

        self.bar = QProgressBar()
        self.bar.hide()
        self.cancel_btn = QPushButton("Interrompre")
        self.cancel_btn.hide()
        self.cancel_btn.clicked.connect(lambda: self._worker and setattr(self._worker, "cancelled", True))
        self.result = QLabel()
        self.result.setWordWrap(True)
        info = QLabel("Tout est calculé sur cet ordinateur ; les fichiers d'origine ne sont jamais modifiés. Le "
                      "texte obtenu devient cherchable (recherche globale et assistant) et s'affiche sous le média. "
                      "Le traitement peut être interrompu et reprend là où il s'est arrêté.\n\n" + WHISPER_HINT)
        info.setWordWrap(True)
        info.setProperty("role", "caption")
        close = QPushButton("Fermer")
        close.clicked.connect(self.close)
        bottom = QHBoxLayout()
        bottom.addWidget(self.bar, 1)
        bottom.addWidget(self.cancel_btn)
        bottom.addWidget(close)

        top = QHBoxLayout()
        top.addWidget(QLabel("Portée"))
        top.addWidget(self.scope, 1)
        top.addWidget(self.retry)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 16)
        lay.setSpacing(8)
        lay.addWidget(dialog_header("Texte des médias", "OCR et transcription locaux : rien n'est envoyé en ligne",
                                    "image"))
        lay.addLayout(top)
        lay.addSpacing(6)
        lay.addWidget(cap1)
        lay.addWidget(self.ocr_status)
        lay.addLayout(r1)
        lay.addSpacing(6)
        lay.addWidget(cap2)
        lay.addLayout(form)
        lay.addWidget(self.tr_status)
        lay.addLayout(r2)
        lay.addWidget(self.result)
        lay.addWidget(info)
        lay.addStretch(1)
        lay.addLayout(bottom)
        self.resize(760, 760)
        self.refresh()

    # ------------------------------------------------------------------ #
    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Modèle whisper.cpp", str(Path.home()), "Modèle (*.bin)")
        if path:
            self.cpp_model.setText(path)
            self._save_settings()

    def _save_settings(self) -> None:
        s = self.settings
        s.whisper_backend = self.backend.currentData()
        s.whisper_model = self.model.currentText()
        s.whisper_cpp_model = self.cpp_model.text().strip()
        s.whisper_language = self.language.currentData()
        s.whisper_allow_download = self.allow_download.isChecked()
        self.refresh()

    def ocr_engine(self):
        return mt.TesseractEngine()

    def transcription_engine(self):
        return mt.transcription_engine(self.settings)

    def refresh(self) -> None:
        t = design.current()
        conv, retry, video = self.scope.currentData(), self.retry.isChecked(), self.include_video.isChecked()
        with Database(self.db_path) as db:
            svc = mt.MediaTextService(db)
            st = svc.stats()
            ocr_pending = svc.pending_count(mt.OCR, False, conv, retry)
            tr_pending = svc.pending_count(mt.TRANSCRIPTION, video, conv, retry)
        ocr = self.ocr_engine()
        busy = self._thread is not None and self._thread.isRunning()
        o = st[mt.OCR]
        if ocr.available():
            head = f"<span style='color:{t.success}'>✓ {escape(ocr.label)}</span>"
        else:
            head = f"<span style='color:{t.warning}'>Tesseract absent — {OCR_HINT}</span>"
        self.ocr_status.setText(f"{head}<br>{o['done']} image(s) traitée(s), {o['with_text']} avec du texte, "
                                f"{o['errors']} en erreur · <b>{ocr_pending}</b> à traiter dans la portée choisie.")
        self.ocr_btn.setEnabled(ocr.available() and ocr_pending > 0 and not busy)
        eng = self.transcription_engine()
        tr = st[mt.TRANSCRIPTION]
        if eng is not None:
            head = f"<span style='color:{t.success}'>✓ {escape(eng.label)}</span>"
        else:
            head = f"<span style='color:{t.warning}'>Aucun moteur de transcription utilisable (voir ci-dessous)</span>"
        self.tr_status.setText(f"{head}<br>{tr['done']} média(s) traité(s), {tr['with_text']} transcrit(s), "
                               f"{tr['errors']} en erreur · <b>{tr_pending}</b> à traiter dans la portée choisie.")
        self.tr_btn.setEnabled(eng is not None and tr_pending > 0 and not busy)

    def start(self, source: str) -> None:
        engine = self.ocr_engine() if source == mt.OCR else self.transcription_engine()
        if engine is None or not engine.available():
            return
        conv, retry, video = self.scope.currentData(), self.retry.isChecked(), self.include_video.isChecked()
        self.bar.show()
        self.bar.setRange(0, 0)
        self.cancel_btn.show()
        self.ocr_btn.setEnabled(False)
        self.tr_btn.setEnabled(False)
        self.result.clear()

        def job(db, repo, tick):
            return mt.MediaTextService(db, repo).process(engine, video, conv, retry,
                                                         lambda i, n: tick("Médias", i, n))

        self._thread, self._worker = run_in_thread(self, self.db_path, job, self._progress, self._done, self._failed)

    def _progress(self, _label: str, i: int, n: int) -> None:
        self.bar.setRange(0, max(n, 1))
        self.bar.setValue(i)
        self.bar.setFormat(f"{i} / {n}")

    def _finish(self) -> None:
        self.bar.hide()
        self.cancel_btn.hide()
        self._thread = None
        self.refresh()
        self.changed.emit()

    def _done(self, s: mt.MediaTextSummary) -> None:
        self._finish()
        msg = (f"{'Interrompu' if s.cancelled else 'Terminé'} : {s.processed} média(s) traité(s), "
               f"{s.with_text} avec du texte, {s.missing} fichier(s) introuvable(s), {s.errors} erreur(s).")
        if s.messages:
            msg += "<br>" + "<br>".join(escape(m) for m in s.messages)
        self.result.setText(msg)

    def _failed(self, msg: str) -> None:
        self._finish()
        self.result.setText(f"<span style='color:{design.current().danger}'>{escape(msg)}</span>")

    def clear(self, source: str) -> None:
        what = "le texte lu dans les images" if source == mt.OCR else "les transcriptions"
        if QMessageBox.question(self, "Effacer", f"Effacer {what} ? Ils pourront être recalculés. Les fichiers "
                                "d'origine ne sont pas touchés.") != QMessageBox.Yes:
            return
        with Database(self.db_path) as db:
            mt.MediaTextService(db).clear(source)
        self.refresh()
        self.changed.emit()

    def closeEvent(self, e) -> None:  # noqa: N802
        if self._thread is not None and self._thread.isRunning():
            self._worker.cancelled = True
            self._thread.quit()
            self._thread.wait(15000)
        super().closeEvent(e)
