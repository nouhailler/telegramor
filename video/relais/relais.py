#!/usr/bin/env python3
"""Relais de capture : lance la VRAIE application Telegramor hors écran, avec une bibliothèque
fictive, et l'expose dans une page web locale que video-studio pilote et filme.

    .venv/bin/python video/relais/relais.py --port 47613

Aucun fichier de l'application n'est modifié. Les données vivent dans un dossier temporaire
(supprimé à la fin) : la bibliothèque et les réglages de l'utilisateur ne sont jamais lus.
Les barres de titre des boîtes de dialogue, fournies d'ordinaire par le bureau, sont dessinées ici.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

ICI = Path(__file__).resolve().parent
RACINE = ICI.parent.parent
L, H, ECHELLE, BARRE = 1280, 800, 1.5, 34     # taille logique de l'écran, échelle, barre de titre
DEMO = Path(tempfile.gettempdir()) / "telegramor-demo"


def isoler() -> None:
    """Avant tout import de Qt : dossiers personnels et écran propres à la démonstration."""
    shutil.rmtree(DEMO, ignore_errors=True)
    for d in ("Documents", "Images", ".run"):
        (DEMO / d).mkdir(parents=True, mode=0o700)
    ecran = DEMO / ".run" / "ecran.json"
    ecran.write_text(json.dumps({"screens": [{"name": "demo", "x": 0, "y": 0, "width": int(L * ECHELLE),
                                              "height": int(H * ECHELLE), "logicalDpi": 96, "logicalBaseDpi": 96,
                                              "dpr": 1}]}))
    os.environ.update(
        HOME=str(DEMO), XDG_DATA_HOME=str(DEMO / ".local/share"), XDG_CONFIG_HOME=str(DEMO / ".config"),
        XDG_CACHE_HOME=str(DEMO / ".cache"), XDG_RUNTIME_DIR=str(DEMO / ".run"), LANG="fr_FR.UTF-8", LC_ALL="fr_FR.UTF-8",
        QT_QPA_PLATFORM=f"offscreen:configfile={ecran}", QT_SCALE_FACTOR=str(ECHELLE), QT_QPA_PLATFORMTHEME="")
    for k in ("TAE_DB", "XDG_CURRENT_DESKTOP"):
        os.environ.pop(k, None)
    sys.path[:0] = [str(RACINE), str(ICI)]


def preparer_bibliotheque() -> tuple[Path, str]:
    """Importe les exports fictifs et pose réglages et données personnelles de départ."""
    from app.main_window import APP_VERSION
    from app.settings import AppSettings
    from database.db_manager import Database, default_db_path
    from database.repositories import LibraryRepository
    from importer.import_manager import import_path
    from services.personal_data import PersonalData
    import donnees
    prets, a_importer = donnees.creer_exports(DEMO / "Documents")
    chemin = default_db_path()
    assert DEMO in chemin.parents, chemin
    chemin.parent.mkdir(parents=True, exist_ok=True)
    db = Database(chemin)
    repo = LibraryRepository(db)
    for e in prets:
        repo.save_import(import_path(e), e)
    convs = {c.name: c for c in repo.list_conversations()}
    voyage, jardin, famille = (convs[n] for n in ("Voyage en Italie", "Jardin partagé des Tilleuls", "Famille Roy"))

    def mid(conv, extrait: str) -> int:
        return db.conn.execute("SELECT message_id FROM messages WHERE conversation_id = ? AND text LIKE ? "
                               "ORDER BY date_local DESC LIMIT 1", (conv.id, f"%{extrait}%")).fetchone()[0]

    pd = PersonalData(db)
    pd.toggle_favorite(famille.id, mid(famille, "recette de la tarte"))
    pd.set_note(famille.id, mid(famille, "recette de la tarte"), "Recopier la recette dans le carnet")
    pd.toggle_favorite(voyage.id, mid(voyage, "trattoria"))
    pd.toggle_favorite(jardin.id, mid(jardin, "planning de septembre"))
    album = pd.create_collection("Album Italie", "Les moments à garder pour l'album photo")
    for t in ("Premier matin", "Coucher de soleil", "Les voiliers", "Dernière balade"):
        pd.add_to_collection(album, voyage.id, mid(voyage, t))
    admin = pd.create_collection("Documents importants", "Billets, contrats et réservations")
    for t in ("Voici les billets", "Le contrat de location"):
        pd.add_to_collection(admin, voyage.id, mid(voyage, t))

    s = AppSettings()
    s.deps_notified = APP_VERSION
    s.owner_name = donnees.MOI
    s.last_import_dir = str(a_importer.parent)
    s.last_conversation = famille.id
    s.set_last_seq(voyage.id, repo.seq_of_message(voyage.id, mid(voyage, "confirmé la réservation de l'app")))
    # Lecture laissée en cours dans le jardin partagé
    rows = repo.messages_before(jardin.id, jardin.message_count * 10, 30)
    lus = [r for r in rows if r.kind == "default"]
    pd.set_read_marker(jardin.id, lus[-8].message_id)
    s.set_last_seq(jardin.id, lus[-11].seq)
    s.s.sync()
    db.close()
    return chemin, a_importer.name


class Relais:
    """Compose l'écran (fenêtre principale, boîtes de dialogue, menus) et rejoue clics et saisie."""

    def __init__(self, app, a_importer: str) -> None:
        self.app, self.a_importer = app, a_importer
        self.pile: list = []                    # fenêtres visibles, de bas en haut
        self.precedent = self.cibles_prec = None
        self.version = 0
        self.image = b""
        self.etat = "{}"
        self.cond = threading.Condition()
        self.anim = None
        self.attente = 0

    # -- Fenêtres ------------------------------------------------------- #
    def _empiler(self) -> None:
        from PySide6.QtCore import Qt
        vis = [w for w in self.app.topLevelWidgets() if w.isVisible() and w.windowType() != Qt.ToolTip]
        self.pile = [w for w in self.pile if w in vis]
        for w in sorted((w for w in vis if w not in self.pile), key=lambda w: w is not self.win):
            if w is self.win:
                w.move(0, 0)
                w.resize(L, H)
            elif w.windowType() != Qt.Popup:
                if type(w).__name__ == "QFileDialog":
                    w.resize(860, 520)
                w.resize(min(w.width(), L - 100), min(w.height(), H - BARRE - 30))
            self.pile.append(w)
        for w in self.pile:                     # centrage (fait d'ordinaire par le bureau)
            g = self._cadre(w)
            centre = ((L - g.width()) // 2, (H - g.height() + BARRE) // 2)
            if w is not self.win and w.windowType() != Qt.Popup and (w.x(), w.y()) != centre:
                w.move(*centre)

    @property
    def win(self):
        from app.main_window import MainWindow
        return next(w for w in self.app.topLevelWidgets() if isinstance(w, MainWindow))

    @staticmethod
    def _reduction(w) -> float:
        """Boîte incompressible plus haute que l'écran (raccourcis clavier) : affichée réduite."""
        return min(1.0, (H - BARRE - 16) / w.height())

    def _cadre(self, w):
        """Place occupée à l'écran par la fenêtre (hors barre de titre)."""
        from PySide6.QtCore import QRect, QSize
        f = 1.0 if w is self.win else self._reduction(w)
        return QRect(w.pos(), QSize(round(w.width() * f), round(w.height() * f)))

    def composer(self):
        from PySide6.QtCore import QRectF, Qt
        from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath
        from app import design
        t = design.current()
        im = QImage(int(L * ECHELLE), int(H * ECHELLE), QImage.Format_RGB32)
        im.setDevicePixelRatio(ECHELLE)
        im.fill(QColor(t.surface))
        p = QPainter(im)
        p.setRenderHint(QPainter.Antialiasing)
        for w in self.pile:
            g = self._cadre(w)
            if w is not self.win:
                cadre = QRectF(g)
                if w.windowType() != Qt.Popup:
                    cadre.setTop(cadre.top() - BARRE)
                    p.fillRect(0, 0, L, H, QColor(10, 20, 35, 80))
                p.setPen(Qt.NoPen)
                for k in range(10, 0, -2):        # ombre portée
                    p.setBrush(QColor(0, 0, 0, 12))
                    p.drawRoundedRect(cadre.adjusted(-k, -k + 3, k, k + 3), 10 + k, 10 + k)
                if w.windowType() != Qt.Popup:
                    forme = QPainterPath()
                    forme.addRoundedRect(cadre, 9, 9)
                    p.fillPath(forme, QColor(t.panel))
                    p.setPen(QColor(t.muted))
                    f = self.app.font()
                    f.setBold(True)
                    p.setFont(f)
                    titre = w.windowTitle().split(" — ")[0] or "Telegramor"
                    p.drawText(QRectF(cadre.left(), cadre.top(), cadre.width(), BARRE), Qt.AlignCenter, titre)
                    x = self._croix(w)
                    p.drawLine(x.left() + 9, x.top() + 9, x.right() - 9, x.bottom() - 9)
                    p.drawLine(x.left() + 9, x.bottom() - 9, x.right() - 9, x.top() + 9)
            p.setRenderHint(QPainter.SmoothPixmapTransform, g.size() != w.size())
            p.drawPixmap(g, w.grab())
        p.end()
        return im

    def _croix(self, w):
        from PySide6.QtCore import QRect
        return QRect(w.x() + self._cadre(w).width() - 34, w.y() - BARRE + 3, 28, 28)

    # -- Cibles --------------------------------------------------------- #
    def trouver(self, ident: str):
        """(widget, rectangle dans ce widget) de la cible, ou None si elle n'est pas à l'écran."""
        from PySide6.QtCore import QPoint, QRect, Qt
        from PySide6.QtWidgets import (QAbstractItemView, QDialogButtonBox, QFrame, QLabel, QLineEdit, QMenu,
                                       QPushButton, QTabBar, QTreeView)
        from ui.message_widgets import AsyncImage, MessageBubbleRow
        win, haut = self.win, self.pile[-1]
        mv = win.message_view

        def entier(w):
            return (w, w.rect()) if w is not None else None

        def union(a, *autres):
            """Rectangle englobant, exprimé dans la fenêtre."""
            f = a.window()
            r = QRect(a.mapTo(f, QPoint(0, 0)), a.size())
            for b in autres:
                r = r.united(QRect(b.mapTo(f, QPoint(0, 0)), b.size()))
            return f, r

        def ligne(vue, texte: str, col: int = 0):
            m = vue.model()
            for i in range(m.rowCount(vue.rootIndex())):
                ix = m.index(i, col, vue.rootIndex())
                if texte in str(ix.data() or getattr(ix.data(Qt.UserRole), "name", "")):
                    r = vue.visualRect(ix)
                    return (vue.viewport(), r.intersected(vue.viewport().rect())) if r.height() else None
            return None

        def bouton(texte: str):
            return entier(next((b for b in haut.findChildren(QPushButton)
                                if b.isVisible() and b.text().replace("&", "").startswith(texte)), None))

        def dans_vue(w) -> bool:
            vp = mv.area.viewport()
            return vp.rect().contains(QRect(w.mapTo(vp, QPoint(0, 0)), w.size()))

        def bulles():
            return [r for r in mv.rows if isinstance(r, MessageBubbleRow) and dans_vue(r.bubble)]

        def action(texte: str):
            if isinstance(haut, QMenu):
                for a in haut.actions():
                    if texte in a.text().replace("&", ""):
                        return haut, haut.actionGeometry(a)
            return None

        def onglet(barre: QTabBar, texte: str):
            return next(((barre, barre.tabRect(i)) for i in range(barre.count()) if barre.tabText(i).startswith(texte)), None)

        if ident.startswith("nav-"):
            lib = {"nav-archives": "Archives", "nav-galerie": "Galerie", "nav-chronologie": "Chronologie",
                   "nav-statistiques": "Statistiques", "nav-espace": "Mon espace", "nav-aide": "Aide",
                   "nav-decouvrir": "Découvrir"}[ident]
            from PySide6.QtWidgets import QToolButton
            return entier(next(b for b in win.nav.findChildren(QToolButton) if b.text() == lib))
        if ident == "fenetre-fermer":
            return None                             # traité à part : la barre de titre est dessinée par le relais
        gal, stat, perso = getattr(win, "_gallery", None), getattr(win, "_statistics", None), win._personal_window
        if ident.startswith("galerie-"):
            if haut is not gal:
                return None
            return {"grille": lambda: entier(gal.grid if gal.grid.isVisible() else None),
                    "filtres": lambda: entier(gal.conv.parentWidget()),
                    "fichiers": lambda: onglet(gal.tabs, "Fichiers"), "liens": lambda: onglet(gal.tabs, "Liens"),
                    "photos": lambda: onglet(gal.tabs, "Photos"),
                    "copier": lambda: entier(gal.copy_all_btn)}[ident[8:]]()
        if ident.startswith("stats-"):
            if haut is not stat:
                return None
            if ident == "stats-comparer":
                return bouton("Comparer")
            if ident == "stats-mois":
                return entier(stat.month_section)
            if ident == "stats-rythme":
                return entier(stat.heat.parentWidget())
            cartes = [stat.tiles.itemAt(i).widget() for i in range(stat.tiles.count())]
            return union(*cartes) if cartes else None
        if ident.startswith("espace-"):
            if perso is None or haut is not perso:
                return None
            if ident == "espace-favoris":
                return entier(perso.fav_table if perso.fav_table.isVisible() else None)
            if ident == "espace-onglet-collections":
                return onglet(perso.tabs.tabBar(), "Collections")
            return union(perso.coll_list, perso.item_table) if perso.coll_list.isVisible() else None

        def importer_dossier():
            for vue in haut.findChildren(QAbstractItemView):
                if vue.isVisible() and vue.objectName() in ("listView", "treeView"):
                    return ligne(vue, self.a_importer)
            return None

        def choisir():
            bb = haut.findChild(QDialogButtonBox)
            if bb is None or haut.findChild(QTreeView, "treeView") is None:
                return None
            return entier(next((b for b in bb.buttons() if bb.buttonRole(b) == QDialogButtonBox.AcceptRole), None))

        def mois():
            t = win.info_panel.timeline
            an = t.topLevelItem(0)
            for i in range(an.childCount() if an else 0):
                if an.child(i).text(0) == "Juillet":
                    r = t.visualItemRect(an.child(i)).intersected(t.viewport().rect())
                    r.setWidth(t.viewport().width() - r.left())
                    return (t.viewport(), r) if t.isVisible() and r.height() > 10 else None
            return None

        def citation():
            q = [f for r in bulles() for f in r.findChildren(QFrame, "Quote")]
            return entier(q[-1] if q else None)

        def photo():
            q = [f for r in bulles() for f in r.findChildren(AsyncImage)]
            return entier(q[-1] if q else None)

        def choisie():
            """Message mis en favori et annoté pendant le chapitre « Mon espace »."""
            q = [r for r in bulles() if "Premier matin" in (r.msg.text or "")]
            return entier(q[0].bubble if q else None)

        def suivante():
            from PySide6.QtWidgets import QToolButton
            from ui.media_viewer import ImageViewer
            if not isinstance(haut, ImageViewer):
                return None
            return entier(next(b for b in haut.findChildren(QToolButton) if b.toolTip().startswith("Suivante")))

        def de_type(classe: str, f):
            return f() if type(haut).__name__ == classe else None

        sp, mb = win.search_panel, win.menuBar()
        table = {
            "barre-laterale": lambda: entier(win.nav), "liste-conversations": lambda: entier(win.conv_list),
            "zone-messages": lambda: entier(mv), "panneau-infos": lambda: entier(win.info_panel),
            "btn-importer": lambda: entier(next(b for b in win.topbar.findChildren(QPushButton) if b.text() == "Importer")),
            "dossier-export": importer_dossier, "dossier-choisir": choisir,
            "rapport-import": lambda: de_type("ReportDialog", lambda: entier(haut)),
            "archives-table": lambda: entier(win.library_dialog.table) if win.library_dialog else None,
            "archives-actions": lambda: union(win.library_dialog.b_reindex, win.library_dialog.b_update,
                                              win.library_dialog.b_verify) if win.library_dialog else None,
            "conv-voyage": lambda: ligne(win.conv_list.view, "Voyage en Italie"),
            "conv-jardin": lambda: ligne(win.conv_list.view, "Jardin partagé"),
            "date-affichee": lambda: entier(mv.date_badge), "message-citation": citation, "message-photo": photo,
            "btn-retour": lambda: entier(mv.back_btn), "photo-suivante": suivante,
            "recherche": lambda: entier(win.search_field), "resultats": lambda: entier(sp.view),
            "resultat-1": lambda: (sp.view.viewport(), sp.view.visualRect(sp.model.index(0, 0))) if sp.model.hits else None,
            "btn-filtres": lambda: entier(win.adv_btn), "filtres-panneau": lambda: entier(sp.filters_area),
            "recherche-fermer": lambda: entier(next((b for b in sp.findChildren(type(sp.more_btn))
                                                     if "Fermer" in b.toolTip()), None)),
            "copie-options": lambda: de_type("ExportDialog", lambda: entier(haut)),
            "chronologie": lambda: entier(win.info_panel.timeline), "chronologie-mois": mois,
            "comparaison-table": lambda: de_type("CompareDialog", lambda: entier(haut.table)),
            "message-menu": choisie, "menu-favori": lambda: action("Ajouter aux favoris"),
            "menu-note": lambda: action("Ajouter une note"),
            "note-texte": lambda: de_type("NoteDialog", lambda: entier(haut.edit)),
            "note-enregistrer": lambda: de_type("NoteDialog", lambda: bouton("Enregistrer")),
            "ma-note": lambda: entier(next((n for r in bulles() for n in r.findChildren(QFrame, "PersonalNote")), None)),
            "repere-lecture": lambda: entier(next((m for r in mv.rows for m in r.findChildren(type(r).__mro__[1], "ReadMarker")
                                                   if dans_vue(m)), None) or
                                             next((m for m in mv.container.findChildren(type(mv.container), "ReadMarker")
                                                   if dans_vue(m)), None)),
            "menu-fichier": lambda: (mb, mb.actionGeometry(mb.actions()[0])),
            "menu-exporter": lambda: action("Exporter la conversation"),
            "export-format": lambda: de_type("ConversationExportDialog", lambda: entier(haut.fmt)),
            "export-apercu": lambda: de_type("ConversationExportDialog", lambda: entier(haut.preview.parentWidget())),
            "menu-sauvegarde": lambda: action("Sauvegarde et restauration"),
            "sauvegarde-contenu": lambda: de_type("BackupDialog", lambda: entier(haut)),
            "menu-protection": lambda: action("Protection par mot de passe"),
            "protection-formulaire": lambda: de_type("ProtectionDialog",
                                                     lambda: union(*[e for e in haut.findChildren(QLineEdit) if e.isVisible()])),
            "btn-theme": lambda: entier(win.theme_btn),
            "raccourcis": lambda: de_type("QMessageBox", lambda: entier(haut.findChild(QLabel, "qt_msgbox_label"))),
            "presentation": lambda: entier(win.landing) if win.landing else None,
        }
        return table[ident]()

    def cibles(self) -> dict:
        from PySide6.QtCore import QPoint, Qt
        haut = self.pile[-1]
        out = {}
        for ident in IDENTS:
            r = self.trouver(ident)
            if r is None or not r[0].isVisible() or r[0].window() is not haut or r[1].isEmpty():
                continue
            f = 1.0 if haut is self.win else self._reduction(haut)
            o = r[0].mapTo(haut, r[1].topLeft()) * f + haut.pos()
            out[ident] = [o.x(), o.y(), round(r[1].width() * f), round(r[1].height() * f)]
        if haut is not self.win and haut.windowType() != Qt.Popup:
            x = self._croix(haut)
            out["fenetre-fermer"] = [x.x(), x.y(), x.width(), x.height()]
        return out

    # -- Boucle d'image -------------------------------------------------- #
    def tic(self) -> None:
        from PySide6.QtCore import QBuffer, QIODevice
        # Pendant un saut vers un message, laisser l'application finir sa mise en page
        if self.win.message_view._pending_scroll is not None and self.attente < 8:
            self.attente += 1
            return
        self.attente = 0
        self._empiler()
        if not self.pile:
            return
        im, cibles = self.composer(), self.cibles()
        if im == self.precedent and cibles == self.cibles_prec:
            return
        self.precedent, self.cibles_prec = im, cibles
        b = QBuffer()
        b.open(QIODevice.WriteOnly)
        im.save(b, "PNG", 100)                  # sans compression : rapide et sans perte
        with self.cond:
            self.version += 1
            self.image = bytes(b.data())
            self.etat = json.dumps({"v": self.version, "cibles": cibles})
            self.cond.notify_all()

    # -- Actions ---------------------------------------------------------- #
    def clic(self, ident: str) -> None:
        from PySide6.QtCore import QEvent, QPointF, Qt, QTimer
        from PySide6.QtGui import QContextMenuEvent, QKeyEvent, QMouseEvent
        from PySide6.QtWidgets import QMenu
        if ident == "fenetre-fermer":
            w = self.pile[-1]
            w.close()
            if type(w).__name__ in ("GalleryWindow", "StatisticsWindow"):
                w.deleteLater()                 # sinon recolorée, invisible, au changement de thème (lent)
                setattr(self.win, "_gallery" if type(w).__name__ == "GalleryWindow" else "_statistics", None)
            return
        r = self.trouver(ident)
        if r is None:
            print(f"clic ignoré : {ident} absent", file=sys.stderr, flush=True)
            return
        w, pos = r[0], r[1].center()
        if ident == "message-menu":             # clic droit
            self.app.sendEvent(w, QContextMenuEvent(QContextMenuEvent.Mouse, pos, w.mapToGlobal(pos)))
            return
        if ident == "chronologie-mois":
            pos.setX(r[1].left() + 30)
        if isinstance(w, QMenu):                # entrée de menu : mise en évidence puis validée
            w.setActiveAction(w.actionAt(pos))
            QTimer.singleShot(250, lambda: self.app.sendEvent(
                w, QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier)))
            return
        enfant = w.childAt(pos)
        if enfant is not None and not enfant.testAttribute(Qt.WA_TransparentForMouseEvents) \
                and ident not in ("message-citation",):
            pos, w = enfant.mapFrom(w, pos), enfant
        g = QPointF(w.mapToGlobal(pos))
        for typ, b, bs in ((QEvent.MouseMove, Qt.NoButton, Qt.NoButton), (QEvent.MouseButtonPress, Qt.LeftButton, Qt.LeftButton),
                           (QEvent.MouseButtonRelease, Qt.LeftButton, Qt.NoButton)):
            self.app.sendEvent(w, QMouseEvent(typ, QPointF(pos), g, b, bs, Qt.NoModifier))

    def saisie(self, ident: str, texte: str) -> None:
        from PySide6.QtCore import QEvent, Qt
        from PySide6.QtGui import QKeyEvent
        r = self.trouver(ident)
        if r is None:
            return
        w = r[0]
        actuel = w.text() if hasattr(w, "text") else w.toPlainText()
        w.setFocus()
        if not texte.startswith(actuel):
            w.selectAll()
            ajout = texte
        else:
            ajout = texte[len(actuel):]
        for c in ajout:                          # vraies frappes au clavier
            self.app.sendEvent(w, QKeyEvent(QEvent.KeyPress, 0, Qt.NoModifier, c))
            self.app.sendEvent(w, QKeyEvent(QEvent.KeyRelease, 0, Qt.NoModifier, c))

    def montrer(self, ident: str) -> None:
        """Fait défiler statistiques et chronologie jusqu'à la cible (les autres sont déjà visibles)."""
        from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation
        if ident == "chronologie":
            t = self.win.info_panel.timeline
            an = t.topLevelItem(0)
            t.scrollToItem(next(an.child(i) for i in range(an.childCount()) if an.child(i).text(0) == "Juillet"),
                           t.ScrollHint.PositionAtCenter)
            return
        from PySide6.QtWidgets import QScrollArea
        if not ident.startswith("stats-") or ident == "stats-comparer" or self.trouver(ident) is None:
            return
        w, r = self.trouver(ident)
        zone = self.win._statistics.findChild(QScrollArea)
        y = w.mapTo(zone.widget(), r.topLeft()).y() if w is not zone.window() else 0
        sb = zone.verticalScrollBar()
        but = max(0, min(sb.maximum(), y - (zone.viewport().height() - r.height()) // 2))
        if abs(but - sb.value()) < 4:
            return
        self.anim = QPropertyAnimation(sb, b"value")
        self.anim.setDuration(500)
        self.anim.setStartValue(sb.value())
        self.anim.setEndValue(but)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.start()


IDENTS = [i for i in re.findall(r'data-demo-id="([^"]+)"', (ICI / "index.html").read_text(encoding="utf-8"))
          if i != "fenetre-fermer"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=47613)
    args = ap.parse_args()
    isoler()
    from PySide6.QtCore import QObject, Qt, QTimer, Signal
    from PySide6.QtWidgets import QApplication
    app = QApplication(["telegramor"])
    app.setCursorFlashTime(0)                    # curseur de texte fixe : image stable au repos
    from app.main_window import run_gui
    import ui.message_view
    ui.message_view.SETTLE_MS = 900              # rendu hors écran plus lent : laisser la position se stabiliser
    chemin, a_importer = preparer_bibliotheque()
    relais = Relais(app, a_importer)

    class Pont(QObject):
        appel = Signal(object)
    pont = Pont()
    # singleShot : une boîte modale ouverte par un clic ne doit pas bloquer la file des appels
    pont.appel.connect(lambda f: QTimer.singleShot(0, f), Qt.QueuedConnection)

    class Http(BaseHTTPRequestHandler):
        def log_message(self, *_a) -> None:
            pass

        def _rep(self, code: int, typ: str = "text/plain", corps: bytes = b"", **h) -> None:
            self.send_response(code)
            self.send_header("content-type", typ)
            self.send_header("content-length", str(len(corps)))
            self.send_header("cache-control", "no-store")
            for k, v in h.items():
                self.send_header(k.replace("_", "-"), v)
            self.end_headers()
            try:
                self.wfile.write(corps)
            except ConnectionError:                # page fermée pendant l'envoi
                pass

        def do_GET(self) -> None:  # noqa: N802
            u = urlparse(self.path)
            if u.path == "/image":
                v = int(parse_qs(u.query).get("v", ["-1"])[0])
                with relais.cond:
                    relais.cond.wait_for(lambda: relais.version > 0 and relais.version != v, 2)
                    nouveau = relais.version > 0 and relais.version != v
                    img, etat = relais.image, relais.etat
                self._rep(200, "image/png", img, x_etat=etat) if nouveau else self._rep(204)
            elif u.path == "/":
                self._rep(200, "text/html; charset=utf-8", (ICI / "index.html").read_bytes())
            else:
                self._rep(404)

        def do_POST(self) -> None:  # noqa: N802
            corps = self.rfile.read(int(self.headers.get("content-length") or 0)).decode()
            _, quoi, ident = unquote(self.path).split("/", 2)
            f = {"clic": lambda: relais.clic(ident), "saisie": lambda: relais.saisie(ident, corps),
                 "montrer": lambda: relais.montrer(ident)}[quoi]
            pont.appel.emit(f)
            if quoi == "montrer":                # répondre une fois le défilement terminé
                time.sleep(0.6)
            self._rep(200)

    minuteur = QTimer(interval=50)
    minuteur.timeout.connect(relais.tic)

    def demarrer() -> None:
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", args.port), Http)
        except OSError as exc:
            print(f"Port {args.port} indisponible : {exc}", file=sys.stderr, flush=True)
            app.exit(1)
            return
        minuteur.start()
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()

    QTimer.singleShot(600, demarrer)
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, lambda *_: app.quit())
    try:
        return run_gui(["telegramor"], chemin)
    finally:
        shutil.rmtree(DEMO, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
