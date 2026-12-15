"""Protection par mot de passe : déverrouillage, écran de verrouillage, réglages."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QVBoxLayout,
)

from app import design
from services import vault
from ui.components import dialog_header

LIMITS = ("Un mot de passe oublié ne peut pas être récupéré : sans lui, la bibliothèque et ses sauvegardes "
          "chiffrées sont définitivement illisibles. Vos exports Telegram d'origine ne sont pas modifiés ni "
          "chiffrés : protégez-les de votre côté (dossier chiffré, disque chiffré).")


def _password(placeholder: str = "") -> QLineEdit:
    e = QLineEdit()
    e.setEchoMode(QLineEdit.Password)
    e.setPlaceholderText(placeholder)
    e.setMinimumWidth(280)
    return e


def _error_label() -> QLabel:
    lbl = QLabel()
    lbl.setWordWrap(True)
    lbl.setStyleSheet(f"color: {design.current().danger}")
    return lbl


class UnlockDialog(QDialog):
    """Au démarrage : mot de passe de la bibliothèque protégée."""

    def __init__(self, db_path: Path, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Telegramor — bibliothèque protégée")
        self.db_path = Path(db_path)
        self.vault: vault.Vault | None = None
        self.password = _password("Mot de passe")
        self.password.returnPressed.connect(self.try_unlock)
        self.error = _error_label()
        ok = QPushButton("Déverrouiller")
        ok.setProperty("variant", "primary")
        ok.setDefault(True)
        ok.clicked.connect(self.try_unlock)
        quit_btn = QPushButton("Quitter")
        quit_btn.clicked.connect(self.reject)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(quit_btn)
        row.addWidget(ok)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 16)
        lay.addWidget(dialog_header("Bibliothèque protégée", "Saisissez le mot de passe pour l'ouvrir", "shield"))
        lay.addWidget(self.password)
        lay.addWidget(self.error)
        lay.addLayout(row)
        self.resize(460, 220)

    def try_unlock(self) -> None:
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.vault = vault.Vault.open(self.db_path, self.password.text())
        except (vault.VaultError, OSError) as exc:
            QGuiApplication.restoreOverrideCursor()
            self.error.setText(str(exc))
            self.password.selectAll()
            self.password.setFocus()
            return
        QGuiApplication.restoreOverrideCursor()
        self.accept()


class LockDialog(QDialog):
    """Écran de verrouillage (inactivité ou « Verrouiller maintenant »)."""
    quit_requested = Signal()

    def __init__(self, v: vault.Vault, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Telegramor — verrouillé")
        self.setWindowFlag(Qt.WindowCloseButtonHint, False)
        self.vault = v
        self.password = _password("Mot de passe")
        self.password.returnPressed.connect(self.try_unlock)
        self.error = _error_label()
        ok = QPushButton("Déverrouiller")
        ok.setProperty("variant", "primary")
        ok.setDefault(True)
        ok.clicked.connect(self.try_unlock)
        quit_btn = QPushButton("Quitter Telegramor")
        quit_btn.clicked.connect(self._quit)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(quit_btn)
        row.addWidget(ok)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 16)
        lay.addWidget(dialog_header("Telegramor est verrouillé", "La bibliothèque a été rechiffrée", "shield"))
        lay.addWidget(self.password)
        lay.addWidget(self.error)
        lay.addLayout(row)
        self.resize(460, 220)

    def try_unlock(self) -> None:
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        ok = self.vault.check_password(self.password.text())
        QGuiApplication.restoreOverrideCursor()
        if ok:
            self.accept()
        else:
            self.error.setText("Mot de passe incorrect.")
            self.password.selectAll()

    def _quit(self) -> None:
        self.quit_requested.emit()
        self.done(2)

    def reject(self) -> None:  # Échap ne déverrouille pas
        pass


class ProtectionDialog(QDialog):
    """Activer, modifier ou retirer la protection ; délai de verrouillage automatique."""
    protect_requested = Signal(str)            # nouveau mot de passe (redémarrage)
    unprotect_requested = Signal()             # (redémarrage)
    password_changed = Signal(str)
    lock_requested = Signal()
    lock_delay_changed = Signal(int)

    def __init__(self, v: vault.Vault | None, lock_minutes: int, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Protection par mot de passe")
        self.vault = v
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 16)
        lay.setSpacing(10)
        protected = v is not None
        lay.addWidget(dialog_header("Protection par mot de passe",
                                    "Bibliothèque chiffrée (AES-256) sur le disque" if protected else
                                    "Chiffrer la bibliothèque, les notes et l'index", "shield"))
        if not vault.available():
            lbl = QLabel("Le chiffrement nécessite le paquet python3-cryptography :\n  sudo apt install "
                         "python3-cryptography")
            lbl.setWordWrap(True)
            lay.addWidget(lbl)
            close = QPushButton("Fermer")
            close.clicked.connect(self.close)
            lay.addWidget(close, 0, Qt.AlignRight)
            return
        self.error = _error_label()
        if not protected:
            intro = QLabel(
                "Une fois la protection activée, la bibliothèque (messages indexés, notes, favoris, collections, "
                "historique de recherche, index de l'IA) n'est plus stockée qu'<b>en version chiffrée</b> sur le "
                "disque. Le mot de passe est demandé à chaque ouverture, et Telegramor se verrouille après une "
                "période d'inactivité. Les sauvegardes créées ensuite sont chiffrées avec le même mot de "
                "passe.<br><br>Telegramor va redémarrer.")
            intro.setWordWrap(True)
            intro.setTextFormat(Qt.RichText)
            self.new1, self.new2 = _password(f"Au moins {vault.MIN_PASSWORD} caractères"), _password("Confirmation")
            form = QFormLayout()
            form.addRow("Mot de passe", self.new1)
            form.addRow("Confirmation", self.new2)
            limits = QLabel(LIMITS + " Les sauvegardes non chiffrées créées auparavant restent lisibles : "
                            "supprimez-les si nécessaire.")
            limits.setWordWrap(True)
            limits.setProperty("role", "caption")
            go = QPushButton("Activer la protection")
            go.setProperty("variant", "primary")
            go.clicked.connect(self._protect)
            lay.addWidget(intro)
            lay.addLayout(form)
            lay.addWidget(self.error)
            lay.addWidget(limits)
            row = QHBoxLayout()
            close = QPushButton("Annuler")
            close.clicked.connect(self.close)
            row.addStretch(1)
            row.addWidget(close)
            row.addWidget(go)
            lay.addStretch(1)
            lay.addLayout(row)
            self.resize(600, 460)
            return

        where = ("en mémoire vive" if v.in_memory else
                 "<b>sur le disque</b>, dans un dossier privé de votre compte (aucun dossier en mémoire vive "
                 "n'est disponible sur ce système)")
        state = QLabel(f"🔒 Protection active. Fichier chiffré : {v.path}<br>Pendant l'utilisation, une copie de "
                       f"travail déchiffrée est conservée {where}, puis effacée à la fermeture.")
        state.setWordWrap(True)
        state.setTextFormat(Qt.RichText)
        state.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.delay = QSpinBox(minimum=0, maximum=240, value=lock_minutes)
        self.delay.setSuffix(" min")
        self.delay.setSpecialValueText("jamais")
        self.delay.valueChanged.connect(self.lock_delay_changed)
        lock_now = QPushButton("Verrouiller maintenant")
        lock_now.clicked.connect(lambda: (self.close(), self.lock_requested.emit()))
        delay_row = QHBoxLayout()
        delay_row.addWidget(QLabel("Verrouillage après une inactivité de"))
        delay_row.addWidget(self.delay)
        delay_row.addStretch(1)
        delay_row.addWidget(lock_now)
        self.current = _password("Mot de passe actuel")
        self.new1, self.new2 = _password("Nouveau mot de passe"), _password("Confirmation")
        form = QFormLayout()
        form.addRow("Mot de passe actuel", self.current)
        form.addRow("Nouveau mot de passe", self.new1)
        form.addRow("Confirmation", self.new2)
        change = QPushButton("Changer le mot de passe")
        change.setProperty("variant", "primary")
        change.clicked.connect(self._change)
        remove = QPushButton("Retirer la protection…")
        remove.clicked.connect(self._unprotect)
        close = QPushButton("Fermer")
        close.clicked.connect(self.close)
        row = QHBoxLayout()
        row.addWidget(remove)
        row.addStretch(1)
        row.addWidget(close)
        row.addWidget(change)
        limits = QLabel(LIMITS)
        limits.setWordWrap(True)
        limits.setProperty("role", "caption")
        lay.addWidget(state)
        lay.addLayout(delay_row)
        lay.addSpacing(6)
        lay.addLayout(form)
        lay.addWidget(self.error)
        lay.addWidget(limits)
        lay.addStretch(1)
        lay.addLayout(row)
        self.resize(640, 480)

    def _new_password(self) -> str | None:
        a, b = self.new1.text(), self.new2.text()
        if a != b:
            self.error.setText("Les deux mots de passe ne correspondent pas.")
            return None
        err = vault.check_password_strength(a)
        if err:
            self.error.setText(err)
            return None
        return a

    def _protect(self) -> None:
        pw = self._new_password()
        if pw is None:
            return
        if QMessageBox.question(self, "Activer la protection",
                                "Avez-vous noté ce mot de passe en lieu sûr ? Il ne pourra pas être récupéré.\n\n"
                                "Telegramor va chiffrer la bibliothèque puis redémarrer.") != QMessageBox.Yes:
            return
        self.close()
        self.protect_requested.emit(pw)

    def _check_current(self) -> bool:
        QGuiApplication.setOverrideCursor(Qt.WaitCursor)
        ok = self.vault.check_password(self.current.text())
        QGuiApplication.restoreOverrideCursor()
        if not ok:
            self.error.setText("Mot de passe actuel incorrect.")
        return ok

    def _change(self) -> None:
        if not self._check_current():
            return
        pw = self._new_password()
        if pw is None:
            return
        self.password_changed.emit(pw)
        self.current.clear()
        self.new1.clear()
        self.new2.clear()
        self.error.setStyleSheet(f"color: {design.current().success}")
        self.error.setText("Mot de passe modifié. Les sauvegardes chiffrées existantes gardent l'ancien.")

    def _unprotect(self) -> None:
        if not self._check_current():
            return
        if QMessageBox.question(self, "Retirer la protection",
                                "La bibliothèque sera de nouveau enregistrée en clair sur le disque, puis "
                                "Telegramor redémarrera. Continuer ?") != QMessageBox.Yes:
            return
        self.close()
        self.unprotect_requested.emit()
