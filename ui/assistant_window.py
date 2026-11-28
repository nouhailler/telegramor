"""IA locale (Ollama) : réglages et index sémantique, assistant avec sources.

Tout passe par le serveur Ollama configuré (par défaut sur cet ordinateur) ;
aucun service en ligne n'est utilisé. Les appels longs tournent dans un thread.
"""

from __future__ import annotations

import re
from html import escape
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressBar,
    QPushButton, QTextBrowser, QVBoxLayout,
)

from app import design, icons
from app.settings import AppSettings
from services.assistant import Assistant, AssistantAnswer
from services.ollama_client import DEFAULT_URL, OllamaClient, OllamaError, is_local_url
from services.semantic_search import OllamaSemanticProvider, provider_status
from ui.advanced_search import OptionalDate
from ui.components import dialog_header
from ui.formatting import parse_iso
from ui.tools_dialogs import run_in_thread

INSTALL_HINT = ("Installez Ollama (https://ollama.com), puis les modèles, par exemple :\n"
                "  ollama pull nomic-embed-text    (recherche par le sens, ≈ 270 Mo)\n"
                "  ollama pull qwen2.5:7b          (assistant, ≈ 4,7 Go, ≈ 8 Go de mémoire)")


def _combo_editable() -> QComboBox:
    c = QComboBox()
    c.setEditable(True)
    c.setInsertPolicy(QComboBox.NoInsert)
    c.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    c.setMinimumContentsLength(24)
    return c


class AiSettingsDialog(QDialog):
    """Activation, serveur, modèles et index de la recherche sémantique."""
    changed = Signal()

    def __init__(self, settings: AppSettings, db_path: Path, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("IA locale (Ollama)")
        self.settings, self.db_path = settings, db_path
        self._thread = self._worker = None
        self.enabled = QCheckBox("Activer l'IA locale (recherche par le sens et assistant)")
        self.enabled.setChecked(settings.ai_enabled)
        self.url = QLineEdit(settings.ai_url or DEFAULT_URL)
        self.url.textChanged.connect(self._url_warning)
        test = QPushButton("Tester la connexion")
        icons.bind(test, "refresh", "muted", 16)
        test.clicked.connect(self.refresh_models)
        url_row = QHBoxLayout()
        url_row.addWidget(self.url, 1)
        url_row.addWidget(test)
        self.warning = QLabel()
        self.warning.setWordWrap(True)
        self.chat_model = _combo_editable()
        self.embed_model = _combo_editable()
        for combo, value in ((self.chat_model, settings.ai_chat_model), (self.embed_model, settings.ai_embed_model)):
            if value:
                combo.addItem(value, value)
            combo.setCurrentText(value)
        self.status = QLabel()
        self.status.setWordWrap(True)
        form = QFormLayout()
        form.addRow("", self.enabled)
        form.addRow("Serveur Ollama", url_row)
        form.addRow("", self.warning)
        form.addRow("Modèle de l'assistant", self.chat_model)
        form.addRow("Modèle d'embeddings", self.embed_model)

        cap = QLabel("INDEX DE RECHERCHE PAR LE SENS")
        cap.setProperty("role", "overline")
        self.index_status = QLabel()
        self.index_status.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.hide()
        self.index_btn = QPushButton("Indexer les messages")
        self.index_btn.setProperty("variant", "primary")
        icons.bind(self.index_btn, "activity", "surface", 16, "surface", "surface")
        self.index_btn.clicked.connect(self.start_index)
        self.cancel_btn = QPushButton("Interrompre")
        self.cancel_btn.hide()
        self.cancel_btn.clicked.connect(lambda: self._worker and setattr(self._worker, "cancelled", True))
        clear = QPushButton("Supprimer l'index")
        icons.bind(clear, "trash", "muted", 16)
        clear.clicked.connect(self.clear_index)
        ib = QHBoxLayout()
        ib.addWidget(clear)
        ib.addStretch(1)
        ib.addWidget(self.cancel_btn)
        ib.addWidget(self.index_btn)
        info = QLabel("Les textes ne sont envoyés qu'au serveur Ollama indiqué ci-dessus, jamais à un service en "
                      "ligne. Telegramor ne télécharge aucun modèle. Sans Ollama, la recherche plein texte "
                      "fonctionne normalement. L'indexation est incrémentale et peut être interrompue.\n\n"
                      + INSTALL_HINT)
        info.setWordWrap(True)
        info.setProperty("role", "caption")
        info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        save = QPushButton("Enregistrer")
        save.setProperty("variant", "primary")
        save.clicked.connect(self.save)
        close = QPushButton("Fermer")
        close.clicked.connect(self.close)
        btns = QHBoxLayout()
        btns.addStretch(1)
        btns.addWidget(close)
        btns.addWidget(save)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 16)
        lay.setSpacing(10)
        lay.addWidget(dialog_header("IA locale", "Ollama, sur cet ordinateur : aucune donnée envoyée en ligne",
                                    "shield"))
        lay.addLayout(form)
        lay.addWidget(self.status)
        lay.addSpacing(6)
        lay.addWidget(cap)
        lay.addWidget(self.index_status)
        lay.addWidget(self.bar)
        lay.addLayout(ib)
        lay.addWidget(info)
        lay.addStretch(1)
        lay.addLayout(btns)
        self.resize(720, 620)
        self._url_warning()
        self._update_index_status()

    def client(self) -> OllamaClient:
        return OllamaClient(self.url.text())

    def _url_warning(self) -> None:
        t = design.current()
        try:
            local = is_local_url(self.url.text().strip() or DEFAULT_URL)
        except Exception:
            local = False
        self.warning.setText("" if local else
                             f"<span style='color:{t.warning}'>⚠ Ce serveur n'est pas sur cet ordinateur : vos "
                             "messages lui seront transmis. N'utilisez qu'une machine de confiance de votre "
                             "réseau.</span>")
        self.warning.setVisible(not local)

    def refresh_models(self) -> bool:
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            client = self.client()
            models = client.list_models()
        except OllamaError as exc:
            QGuiApplication.restoreOverrideCursor()
            self.status.setText(f"<span style='color:{design.current().danger}'>{escape(str(exc))}</span>")
            return False
        QGuiApplication.restoreOverrideCursor()
        for combo, want_embed in ((self.chat_model, False), (self.embed_model, True)):
            current = combo.currentText()
            combo.clear()
            fitting = [m for m in models if m.is_embedding == want_embed] or models
            for m in fitting:
                combo.addItem(m.label(), m.name)
            i = combo.findData(current)
            combo.setCurrentIndex(i if i >= 0 else 0)
        n_embed = sum(m.is_embedding for m in models)
        t = design.current()
        if not models:
            self.status.setText(f"<span style='color:{t.warning}'>Connexion réussie, mais aucun modèle n'est "
                                "installé.</span>")
        else:
            self.status.setText(f"<span style='color:{t.success}'>✓ Connexion réussie</span> — {len(models)} "
                                f"modèle(s), dont {n_embed} d'embeddings.")
        self._update_index_status()
        return True

    @staticmethod
    def _model_name(combo: QComboBox) -> str:
        data = combo.currentData()
        text = combo.currentText().strip()
        return data if (data and combo.itemText(combo.currentIndex()) == text) else text.split(" (")[0]

    def save(self) -> None:
        s = self.settings
        s.ai_enabled = self.enabled.isChecked()
        s.ai_url = self.url.text().strip() or DEFAULT_URL
        s.ai_chat_model = self._model_name(self.chat_model)
        s.ai_embed_model = self._model_name(self.embed_model)
        self.changed.emit()
        self._update_index_status()
        self.status.setText("Réglages enregistrés.")

    def _provider(self, db) -> OllamaSemanticProvider:
        return OllamaSemanticProvider(db, OllamaClient(self.settings.ai_url), self.settings.ai_embed_model)

    def _update_index_status(self) -> None:
        from database.db_manager import Database
        model = self.settings.ai_embed_model
        if not model:
            self.index_status.setText("Choisissez un modèle d'embeddings puis enregistrez.")
            self.index_btn.setEnabled(False)
            return
        with Database(self.db_path) as db:
            p = self._provider(db)
            text = f"Modèle « {escape(model)} » : {provider_status(p)}."
            others = p.other_models()
            if others:
                text += (f"<br>Index d'un autre modèle présent ({escape(', '.join(others))}) : il n'est plus "
                         "utilisé ; « Supprimer l'index » libère la place.")
        self.index_status.setText(text)
        self.index_btn.setEnabled(self.settings.ai_enabled)

    def start_index(self) -> None:
        self.save()
        self.bar.show()
        self.bar.setRange(0, 0)
        self.index_btn.setEnabled(False)
        self.cancel_btn.show()

        def job(db, repo, tick):
            return self._provider(db).index_pending(lambda i, n: tick("Indexation", i, n))

        self._thread, self._worker = run_in_thread(self, self.db_path, job, self._progress, self._done, self._failed)

    def _progress(self, _label: str, i: int, n: int) -> None:
        self.bar.setRange(0, max(n, 1))
        self.bar.setValue(i)
        self.bar.setFormat(f"{i} / {n} messages")

    def _finish(self) -> None:
        self.bar.hide()
        self.cancel_btn.hide()
        self._update_index_status()
        self.changed.emit()

    def _done(self, summary) -> None:
        self._finish()
        self.status.setText(f"Indexation {'interrompue' if summary.cancelled else 'terminée'} : "
                            f"{summary.indexed} message(s) ajoutés à l'index.")

    def _failed(self, msg: str) -> None:
        self._finish()
        self.status.setText(f"<span style='color:{design.current().danger}'>{escape(msg)}</span>")

    def clear_index(self) -> None:
        if QMessageBox.question(self, "Supprimer l'index", "Supprimer tous les vecteurs de la recherche par le "
                                "sens ? Ils pourront être recalculés. Vos messages ne sont pas touchés.") \
                != QMessageBox.Yes:
            return
        from database.db_manager import Database
        with Database(self.db_path) as db:
            self._provider(db).clear(all_models=True)
        self._update_index_status()
        self.changed.emit()

    def closeEvent(self, e) -> None:  # noqa: N802
        if self._thread is not None and self._thread.isRunning():
            self._worker.cancelled = True
            self._thread.quit()
            self._thread.wait(15000)
        super().closeEvent(e)


class AssistantWindow(QDialog):
    """Questions et résumés ; chaque réponse renvoie aux messages sources."""
    go_to = Signal(str, int)
    open_settings = Signal()

    def __init__(self, settings: AppSettings, db_path: Path, conversations: list[tuple[str, str]],
                 current: str | None = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Assistant local — Telegramor")
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self.settings, self.db_path = settings, db_path
        self.answer: AssistantAnswer | None = None
        self._thread = self._worker = None
        self.question = QLineEdit(placeholderText="Ex. « Quelles décisions avons-nous prises pour le voyage ? »")
        self.question.returnPressed.connect(self.ask)
        self.scope = QComboBox()
        self.scope.addItem("Toute la bibliothèque", None)
        for cid, name in conversations:
            self.scope.addItem(name, cid)
        self.scope.setCurrentIndex(max(0, self.scope.findData(current)))
        self.scope.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.scope.setMinimumContentsLength(20)
        self.scope.currentIndexChanged.connect(self._update_buttons)
        self.date_from = OptionalDate("Depuis le")
        self.date_to = OptionalDate("Jusqu'au")
        self.ask_btn = QPushButton("Demander")
        self.ask_btn.setProperty("variant", "primary")
        icons.bind(self.ask_btn, "search", "surface", 16, "surface", "surface")
        self.ask_btn.clicked.connect(self.ask)
        self.sum_btn = QPushButton("Résumer la conversation")
        icons.bind(self.sum_btn, "file-text", "muted", 16)
        self.sum_btn.setToolTip("Résume la conversation choisie (ou la période), en se concentrant sur la "
                                "question si elle est saisie")
        self.sum_btn.clicked.connect(self.summarize)
        settings_btn = QPushButton("Réglages…")
        icons.bind(settings_btn, "filters", "muted", 16)
        settings_btn.clicked.connect(self.open_settings)
        row1 = QHBoxLayout()
        row1.addWidget(self.question, 1)
        row1.addWidget(self.ask_btn)
        row2 = QHBoxLayout()
        row2.addWidget(self.scope)
        row2.addWidget(self.date_from)
        row2.addWidget(self.date_to)
        row2.addStretch(1)
        row2.addWidget(self.sum_btn)
        row2.addWidget(settings_btn)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.hide()
        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        self.view.anchorClicked.connect(self._anchor)
        self.footer = QLabel()
        self.footer.setWordWrap(True)
        self.footer.setProperty("role", "caption")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 16)
        lay.setSpacing(10)
        lay.addWidget(dialog_header("Assistant local", "Réponses fondées sur vos messages, avec leurs sources — "
                                    "calculées par Ollama sur cet ordinateur", "chat"))
        lay.addLayout(row1)
        lay.addLayout(row2)
        lay.addWidget(self.bar)
        lay.addWidget(self.view, 1)
        lay.addWidget(self.footer)
        self.resize(940, 720)
        self._intro()
        self._update_buttons()

    def _intro(self) -> None:
        t = design.current()
        ready = self.settings.ai_enabled and self.settings.ai_chat_model
        self.view.setHtml(
            "<p>Posez une question sur vos conversations, ou demandez le résumé d'une conversation ou d'une "
            "période. Telegramor choisit d'abord les messages pertinents sur cet ordinateur, puis le modèle "
            "local rédige une réponse <b>qui cite ses sources</b> : cliquez sur un numéro pour ouvrir le "
            "message.</p><p style='color:%s'>Le modèle peut se tromper : vérifiez toujours les messages cités. "
            "Les phrases « Interprétation : » sont des déductions, pas des faits écrits.</p>%s"
            % (t.muted, "" if ready else f"<p style='color:{t.warning}'>L'IA locale n'est pas activée ou aucun "
               "modèle n'est choisi : ouvrez les <b>Réglages…</b>.</p>"))

    def _update_buttons(self) -> None:
        ready = bool(self.settings.ai_enabled and self.settings.ai_chat_model)
        busy = self._thread is not None and self._thread.isRunning()
        self.ask_btn.setEnabled(ready and not busy)
        self.sum_btn.setEnabled(ready and not busy and self.scope.currentData() is not None)

    def settings_changed(self) -> None:
        self._intro()
        self._update_buttons()

    # ------------------------------------------------------------------ #
    def _start(self, job) -> None:
        self.bar.show()
        self.view.setHtml(f"<p style='color:{design.current().muted}'>Le modèle local rédige la réponse… "
                          "(cela peut prendre de quelques secondes à quelques minutes selon l'ordinateur)</p>")
        s = self.settings
        client_url, chat, embed = s.ai_url, s.ai_chat_model, s.ai_embed_model

        def run(db, repo, tick):
            from database.search_engine import SearchEngine
            client = OllamaClient(client_url, timeout=600)
            engine = SearchEngine(db)
            if embed:
                engine.semantic = OllamaSemanticProvider(db, client, embed)
            return job(Assistant(db, repo, client, chat, engine))

        self._thread, self._worker = run_in_thread(self, self.db_path, run, lambda *a: None, self._done, self._failed)
        self._update_buttons()

    def ask(self) -> None:
        q = self.question.text().strip()
        if not q or not self.ask_btn.isEnabled():
            return
        conv, a, b = self.scope.currentData(), self.date_from.value(), self.date_to.value()
        self._start(lambda asst: asst.ask(q, conv, a, b))

    def summarize(self) -> None:
        conv = self.scope.currentData()
        if conv is None:
            return
        topic, a, b = self.question.text().strip(), self.date_from.value(), self.date_to.value()
        self._start(lambda asst: asst.summarize(conv, a, b, topic))

    def _failed(self, msg: str) -> None:
        self.bar.hide()
        t = design.current()
        self.view.setHtml(f"<p style='color:{t.danger}'>{escape(msg)}</p><pre>{escape(INSTALL_HINT)}</pre>")
        self._thread = None
        self._update_buttons()

    def _done(self, ans: AssistantAnswer) -> None:
        self.bar.hide()
        self._thread = None
        self._update_buttons()
        self.show_answer(ans)

    def show_answer(self, ans: AssistantAnswer) -> None:
        self.answer = ans
        t = design.current()
        valid = set(ans.cited)

        def link(m: re.Match) -> str:
            nums = [int(x) for x in re.split(r"\s*[,;]\s*", m.group(1))]
            return "".join(f"<a href='src:{n}' style='color:{t.accent_text}; text-decoration:none'>[{n}]</a>"
                           if n in valid else f"<span style='color:{t.danger}'>[{n}?]</span>" for n in nums)

        body = re.sub(r"\[(\d+(?:\s*[,;]\s*\d+)*)\]", link, escape(ans.text)).replace("\n", "<br>")
        parts = [f"<div style='line-height:150%'>{body}</div>"]
        if ans.invalid:
            parts.append(f"<p style='color:{t.danger}'>⚠ Citation(s) sans extrait correspondant : "
                         f"{', '.join(map(str, ans.invalid))} — à ne pas prendre en compte.</p>")
        if ans.insufficient:
            parts.append(f"<p style='color:{t.warning}'>Information insuffisante dans les messages trouvés.</p>")
        if ans.sources:
            parts.append(f"<h4 style='margin-top:18px'>Messages transmis au modèle ({len(ans.sources)})</h4>")
            for s in ans.sources:
                dt = parse_iso(s.date_local)
                when = dt.strftime("%d/%m/%Y %H:%M") if dt else ""
                weight = "font-weight:600;" if s.n in valid else ""
                parts.append(
                    f"<p style='margin:3px 0; {weight}'><a href='src:{s.n}' style='color:{t.accent_text}; "
                    f"text-decoration:none'>[{s.n}]</a> <span style='color:{t.muted}'>{escape(when)} · "
                    f"{escape(s.conversation_name)} · {escape(s.sender or '—')}</span><br>"
                    f"{escape(s.text[:300])}</p>")
        self.view.setHtml("".join(parts))
        extra = f" · {ans.truncated} message(s) non transmis (conversation longue, échantillon régulier)" \
            if ans.truncated else ""
        self.footer.setText(f"Réponse générée localement par {ans.model} · sélection : {ans.retrieval}{extra}. "
                            "Vérifiez les messages cités ; aucune donnée n'a quitté le serveur Ollama configuré.")

    def _anchor(self, url: QUrl) -> None:
        s = url.toString()
        if s.startswith("src:") and self.answer:
            n = int(s[4:])
            src = next((x for x in self.answer.sources if x.n == n), None)
            if src is not None:
                self.go_to.emit(src.conversation_id, src.seq)

