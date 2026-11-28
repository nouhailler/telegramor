"""Liens, adresses e-mail, numéros et documents partagés dans les conversations."""

from __future__ import annotations

import csv
from html import escape
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox, QProgressBar, QPushButton,
    QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

from database.db_manager import Database
from database.repositories import LibraryRepository
from services import entities as ent
from services.media_service import human_size, open_with_system
from ui.advanced_search import OptionalDate
from ui.components import dialog_header
from ui.formatting import parse_iso
from ui.tools_dialogs import run_in_thread

TABS = [(ent.URL, "Liens"), (ent.EMAIL, "Adresses e-mail"), (ent.PHONE, "Numéros"), ("doc", "Documents")]
ROLE = Qt.UserRole


def _date(s: str | None) -> str:
    d = parse_iso(s)
    return d.strftime("%d/%m/%Y") if d else ""


class EntitiesWindow(QDialog):
    go_to = Signal(str, int)

    def __init__(self, db_path: Path, conversations: list[tuple[str, str]], current: str | None = None,
                 parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Liens, contacts et documents — Telegramor")
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self.db_path = db_path
        self.db = Database(db_path)
        self.svc = ent.EntityService(self.db)
        self.repo = LibraryRepository(self.db)
        self._thread = self._worker = None
        self.search = QLineEdit(placeholderText="Filtrer (domaine, adresse, numéro, nom de fichier…)")
        self.search.setClearButtonEnabled(True)
        self._debounce = QTimer(self, singleShot=True, interval=250)
        self._debounce.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda *_: self._debounce.start())
        self.scope = QComboBox()
        self.scope.addItem("Toutes les conversations", None)
        for cid, name in conversations:
            self.scope.addItem(name, cid)
        self.scope.setCurrentIndex(max(0, self.scope.findData(current)))
        self.scope.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.scope.setMinimumContentsLength(18)
        self.scope.currentIndexChanged.connect(self.refresh)
        self.date_from = OptionalDate("Depuis le")
        self.date_to = OptionalDate("Jusqu'au")
        for d in (self.date_from, self.date_to):
            d.changed.connect(self.refresh)
        export = QPushButton("Exporter en CSV…")
        export.clicked.connect(self.export_csv)
        filters = QHBoxLayout()
        filters.addWidget(self.search, 1)
        filters.addWidget(self.scope)
        filters.addWidget(self.date_from)
        filters.addWidget(self.date_to)
        filters.addWidget(export)

        self.tabs = QTabWidget()
        self.trees: dict[str, QTreeWidget] = {}
        for key, label in TABS:
            tree = QTreeWidget()
            if key == "doc":
                tree.setHeaderLabels(["Fichier", "Taille", "Date", "Conversation", "Expéditeur"])
                tree.setRootIsDecorated(False)
            else:
                tree.setHeaderLabels(["Valeur", "Domaine" if key == ent.URL else "", "Messages", "Première",
                                      "Dernière", "Conversations"])
                if key != ent.URL:
                    tree.setColumnHidden(1, True)
                tree.itemExpanded.connect(self._expand)
            tree.setUniformRowHeights(True)
            tree.setColumnWidth(0, 360)
            tree.itemDoubleClicked.connect(self._activate)
            tree.setContextMenuPolicy(Qt.CustomContextMenu)
            tree.customContextMenuRequested.connect(lambda pos, t=tree, k=key: self._menu(t, k, pos))
            self.trees[key] = tree
            self.tabs.addTab(tree, label)
        self.tabs.currentChanged.connect(lambda *_: self.refresh())
        self.bar = QProgressBar()
        self.bar.hide()
        self.status = QLabel()
        self.status.setProperty("role", "caption")
        self.status.setWordWrap(True)
        close = QPushButton("Fermer")
        close.clicked.connect(self.close)
        bottom = QHBoxLayout()
        bottom.addWidget(self.status, 1)
        bottom.addWidget(close)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 16)
        lay.addWidget(dialog_header("Liens, contacts et documents",
                                    "Relevés sur cet ordinateur dans vos messages — double-cliquez pour ouvrir le "
                                    "message", "link"))
        lay.addLayout(filters)
        lay.addWidget(self.bar)
        lay.addWidget(self.tabs, 1)
        lay.addLayout(bottom)
        self.resize(1100, 720)
        if self.svc.pending_count():
            self.scan()
        else:
            self.refresh()

    # ------------------------------------------------------------------ #
    def scan(self) -> None:
        self.bar.show()
        self.bar.setRange(0, 0)
        self.status.setText("Analyse des messages…")

        def job(db, repo, tick):
            return ent.EntityService(db).ensure_scanned(lambda i, n: tick("Analyse", i, n))

        def progress(_l, i, n):
            self.bar.setRange(0, max(n, 1))
            self.bar.setValue(i)

        def done(_n):
            self.bar.hide()
            self._thread = None
            self.refresh()

        def failed(msg):
            self.bar.hide()
            self._thread = None
            self.status.setText(f"Analyse impossible : {msg}")

        self._thread, self._worker = run_in_thread(self, self.db_path, job, progress, done, failed)

    def _filters(self) -> tuple:
        return self.scope.currentData(), self.date_from.value(), self.date_to.value()

    def current_key(self) -> str:
        return TABS[self.tabs.currentIndex()][0]

    def refresh(self) -> None:
        conv, a, b = self._filters()
        counts = self.svc.counts(conv, a, b)
        for i, (key, label) in enumerate(TABS):
            if key != "doc":
                self.tabs.setTabText(i, f"{label} ({counts[key]})")
        key = self.current_key()
        tree = self.trees[key]
        tree.clear()
        if key == "doc":
            docs = self.svc.documents(conv, a, b, self.search.text())
            for d in docs:
                it = QTreeWidgetItem([d.name, human_size(d.size) if d.size else "", _date(d.date_local),
                                      d.conversation_name, d.sender or ""])
                it.setData(0, ROLE, ("doc", d))
                if d.not_included:
                    it.setToolTip(0, "Non inclus dans l'export")
                tree.addTopLevelItem(it)
            self.status.setText(f"{len(docs)} document(s). Double-clic : ouvrir le message ; clic droit : ouvrir "
                                "le fichier.")
            return
        groups = self.svc.groups(key, conv, a, b, self.search.text())
        for g in groups:
            it = QTreeWidgetItem([g.display, g.domain, str(g.count), _date(g.first_date), _date(g.last_date),
                                  ", ".join(g.conversations)])
            it.setData(0, ROLE, ("group", g))
            it.setChildIndicatorPolicy(QTreeWidgetItem.ShowIndicator)
            it.setTextAlignment(2, Qt.AlignRight | Qt.AlignVCenter)
            tree.addTopLevelItem(it)
        self.status.setText(f"{len(groups)} valeur(s) distincte(s). Dépliez une ligne pour voir les messages ; "
                            "double-clic sur un message pour l'ouvrir. Les liens ne sont jamais ouverts "
                            "automatiquement.")

    def _expand(self, item: QTreeWidgetItem) -> None:
        kind, data = item.data(0, ROLE)
        if kind != "group" or item.childCount():
            return
        conv, a, b = self._filters()
        for o in self.svc.occurrences(data.kind, data.normalized, conv, a, b):
            snippet = " ".join(o.text.split())[:160]
            child = QTreeWidgetItem([f"{_date(o.date_local)} · {o.sender or '—'} : {snippet}", "", "", "", "",
                                     o.conversation_name])
            child.setData(0, ROLE, ("occ", o))
            child.setToolTip(0, escape(o.text[:800]))
            item.addChild(child)

    def _activate(self, item: QTreeWidgetItem, _col: int) -> None:
        kind, data = item.data(0, ROLE)
        if kind in ("occ", "doc"):
            self.go_to.emit(data.conversation_id, data.seq)

    def _menu(self, tree: QTreeWidget, key: str, pos) -> None:
        item = tree.itemAt(pos)
        if item is None:
            return
        kind, data = item.data(0, ROLE)
        m = QMenu(self)
        if kind == "group":
            m.addAction("Copier", lambda: QGuiApplication.clipboard().setText(
                data.display if data.kind == ent.PHONE else data.value))
            if data.kind == ent.URL:
                m.addAction("Ouvrir dans le navigateur…", lambda: self._open_url(data.value))
        elif kind == "occ":
            m.addAction("Ouvrir le message", lambda: self.go_to.emit(data.conversation_id, data.seq))
        elif kind == "doc":
            m.addAction("Ouvrir le message", lambda: self.go_to.emit(data.conversation_id, data.seq))
            path = self.repo.resolve_path(data.archive_id, data.source_file, data.file_path)
            act = m.addAction("Ouvrir le fichier", lambda: open_with_system(path))
            act.setEnabled(bool(path and path.is_file()))
        m.exec(tree.viewport().mapToGlobal(pos))

    def _open_url(self, url: str) -> None:
        full = url if "://" in url else "https://" + url
        if QMessageBox.question(self, "Ouvrir le lien", f"Ouvrir ce lien dans le navigateur ?\n\n{full}\n\n"
                                "Le site visité saura qu'il a été consulté.") == QMessageBox.Yes:
            QDesktopServices.openUrl(QUrl(full))

    def export_csv(self) -> None:
        key = self.current_key()
        name = dict(TABS)[key].lower().replace(" ", "-")
        path, _ = QFileDialog.getSaveFileName(self, "Exporter", str(Path.home() / f"telegramor-{name}.csv"),
                                              "CSV (*.csv)")
        if not path:
            return
        conv, a, b = self._filters()
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            if key == "doc":
                w.writerow(["Fichier", "Taille (octets)", "Date", "Conversation", "Expéditeur"])
                for d in self.svc.documents(conv, a, b, self.search.text()):
                    w.writerow([d.name, d.size or "", d.date_local or "", d.conversation_name, d.sender or ""])
            else:
                w.writerow(["Valeur", "Forme normalisée", "Messages", "Première date", "Dernière date",
                            "Conversations"])
                for g in self.svc.groups(key, conv, a, b, self.search.text()):
                    w.writerow([g.display, g.normalized, g.count, g.first_date or "", g.last_date or "",
                                ", ".join(g.conversations)])
        self.status.setText(f"Exporté : {path}")
        self.exported = path

    def closeEvent(self, e) -> None:  # noqa: N802
        if self._thread is not None and self._thread.isRunning():
            self._worker.cancelled = True
            self._thread.quit()
            self._thread.wait(10000)
        self.db.close()
        super().closeEvent(e)
