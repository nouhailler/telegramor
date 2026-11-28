"""Constitution d'un dossier de preuve (messages + pièces + empreintes)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPushButton, QVBoxLayout,
)

from database.repositories import LibraryRepository
from services import conversation_export as cx
from services import evidence
from services.media_export import safe_name
from services.personal_data import PersonalData
from ui.advanced_search import OptionalDate
from ui.components import dialog_header


class EvidenceDialog(QDialog):
    def __init__(self, repo: LibraryRepository, personal: PersonalData, app_version: str,
                 conversations: list[tuple[str, str]], current: str | None = None, vault=None,
                 parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Dossier de preuve")
        self.repo, self.personal, self.app_version, self.vault = repo, personal, app_version, vault
        self.conv_names = dict(conversations)
        self.outcome: evidence.EvidenceOutcome | None = None
        self.source = QComboBox()
        for cid, name in conversations:
            self.source.addItem(f"Conversation : {name}", f"conv:{cid}")
        self.source.addItem("Mes favoris", "fav:")
        for c in personal.collections():
            self.source.addItem(f"Collection : {c.name}", f"coll:{c.id}")
        i = self.source.findData(f"conv:{current}")
        self.source.setCurrentIndex(max(0, i))
        self.source.currentIndexChanged.connect(self._update)
        self.date_from = OptionalDate("Depuis le")
        self.date_to = OptionalDate("Jusqu'au")
        dates = QHBoxLayout()
        dates.addWidget(self.date_from)
        dates.addWidget(self.date_to)
        dates.addStretch(1)
        self.title = QLineEdit()
        self.purpose = QLineEdit(placeholderText="Facultatif : objet du dossier (ex. « litige locatif »)")
        self.author = QLineEdit(placeholderText="Facultatif : nom de la personne qui constitue le dossier")
        self.pieces = QCheckBox("Inclure les pièces jointes (copies exactes)")
        self.pieces.setChecked(True)
        form = QFormLayout()
        form.addRow("Messages", self.source)
        form.addRow("Période", dates)
        form.addRow("Titre", self.title)
        form.addRow("Objet", self.purpose)
        form.addRow("Constitué par", self.author)
        form.addRow("", self.pieces)
        self.count = QLabel()
        self.count.setProperty("role", "caption")
        info = QLabel("Le dossier (archive ZIP) réunit les messages, les pièces jointes copiées à l'identique, un "
                      "manifeste de provenance et les empreintes SHA-256 de chaque fichier, ainsi qu'un contrôle "
                      "des fichiers d'origine depuis leur importation. Il permet de prouver que son contenu n'a pas "
                      "été modifié depuis sa constitution ; ce n'est pas un horodatage certifié. Les notes "
                      "personnelles ne sont jamais incluses.")
        info.setWordWrap(True)
        info.setProperty("role", "caption")
        go = QPushButton("Constituer le dossier…")
        go.setProperty("variant", "primary")
        go.clicked.connect(self.build)
        close = QPushButton("Fermer")
        close.clicked.connect(self.close)
        row = QHBoxLayout()
        row.addWidget(self.count, 1)
        row.addWidget(close)
        row.addWidget(go)
        self.go = go
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 16)
        lay.addWidget(dialog_header("Dossier de preuve", "Messages, pièces et empreintes SHA-256 vérifiables",
                                    "shield"))
        lay.addLayout(form)
        lay.addWidget(info)
        lay.addStretch(1)
        lay.addLayout(row)
        self.resize(680, 440)
        for d in (self.date_from, self.date_to):
            d.changed.connect(self._update)
        self._update()

    def messages(self):
        kind, _, ref = (self.source.currentData() or "fav:").partition(":")
        a, b = self.date_from.value(), self.date_to.value()
        if kind == "conv":
            return cx.gather_conversation(self.repo, ref, a, b)
        items = self.personal.favorites() if kind == "fav" else self.personal.collection_items(int(ref))
        msgs = cx.gather_keys(self.repo, [(it.conversation_id, it.message_id) for it in items])
        return [m for m in msgs if (not a or (m.day or "") >= a) and (not b or (m.day or "9999") <= b)]

    def _update(self) -> None:
        label = self.source.currentText().split(" : ", 1)[-1]
        self.title.setText(f"Dossier — {label}")
        n = len(self.messages())
        self.count.setText(f"{n} message(s) sélectionné(s)")
        self.go.setEnabled(n > 0)

    def build(self) -> None:
        msgs = self.messages()
        if not msgs:
            return
        title = self.title.text().strip() or "Dossier de preuve"
        base = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        name = f"{safe_name(title)}-{datetime.now():%Y%m%d-%H%M}.zip"
        path, _ = QFileDialog.getSaveFileName(self, "Enregistrer le dossier", str(Path(base) / name), "ZIP (*.zip)")
        if not path:
            return
        path = Path(path if path.endswith(".zip") else path + ".zip")
        tmp_base = None
        if self.vault is not None:
            from services.vault import secure_dir
            tmp_base = str(secure_dir()[0])
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            out = evidence.build_evidence(self.repo, msgs, path, title, self.app_version, self.purpose.text().strip(),
                                          self.author.text().strip(), self.conv_names, self.pieces.isChecked(),
                                          tmp_base=tmp_base)
        except Exception as exc:
            QGuiApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Dossier de preuve", f"Le dossier n'a pas pu être constitué :\n{exc}")
            return
        QGuiApplication.restoreOverrideCursor()
        self.outcome = out
        warn = ""
        if out.sources_changed:
            warn += f"\n\n⚠ Fichiers de l'export modifiés depuis l'importation : {', '.join(out.sources_changed)}"
        if out.sources_missing:
            warn += f"\n\n⚠ Fichiers de l'export introuvables : {', '.join(out.sources_missing)}"
        box = QMessageBox(QMessageBox.Information, "Dossier constitué",
                          f"{out.messages} message(s), {out.pieces} pièce(s) jointe(s).\n\nFichier : {path}\n\n"
                          f"Empreinte SHA-256 du dossier (à conserver ou à faire horodater) :\n{out.sha256}{warn}",
                          QMessageBox.Ok, self)
        copy = box.addButton("Copier l'empreinte", QMessageBox.ActionRole)
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(out.sha256))
        box.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.exec()
