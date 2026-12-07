"""Fenêtre principale : liste des conversations | messages | informations."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QLoggingCategory, QSize, Qt, QThread, QTimer, Slot
from PySide6.QtGui import QAction, QFontDatabase, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QDialog, QDialogButtonBox, QFileDialog, QFrame, QHBoxLayout, QInputDialog,
    QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QProgressDialog, QPushButton, QSizePolicy,
    QSplitter, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

from database.db_manager import Database
from database.repositories import LibraryRepository
from database.search_engine import SearchEngine
from services.indexing_service import ImportWorker, start_import
from services.media_service import MULTIMEDIA_AVAILABLE
from services.personal_data import PersonalData
from ui.archive_library import ArchiveLibraryDialog
from ui.conversation_list import ConversationList
from ui.gallery_window import GalleryWindow
from ui.statistics_window import StatisticsWindow
from ui.formatting import day_long, plural
from ui.global_search import GlobalSearchPanel
from ui.information_panel import InformationPanel
from ui.media_viewer import ImageViewer, play_video
from ui.message_view import MessageView
from ui.components import ElidedLabel, dialog_header

from . import design, icons
from .settings import ZOOM_STEPS, AppSettings
from .styles import apply_theme, theme_for

APP_NAME = "Telegram Archive Explorer"
APP_VERSION = "1.6"
ICON_PATH = Path(__file__).parent / "resources" / "icon.svg"


class ReportDialog(QDialog):
    def __init__(self, text: str, parent=None, title: str = "Rapport d'importation") -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        view = QPlainTextEdit(text, readOnly=True)
        view.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        view.setLineWrapMode(QPlainTextEdit.NoWrap)
        bb = QDialogButtonBox()
        close = bb.addButton("Fermer", QDialogButtonBox.RejectRole)
        close.setProperty("variant", "primary")
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(14)
        lay.addWidget(dialog_header(title, "Contrôle complet de la lecture de l'export", "file-text"))
        lay.addWidget(view, 1)
        lay.addWidget(bb)
        self.resize(860, 640)


class Welcome(QWidget):
    def __init__(self, on_import_dir, on_import_files, parent=None, on_discover=None) -> None:
        super().__init__(parent)
        self.setObjectName("Welcome")
        logo = QLabel(alignment=Qt.AlignCenter)
        logo.setPixmap(QIcon(str(ICON_PATH)).pixmap(QSize(88, 88)))
        title = QLabel("Bienvenue dans Telegramor", alignment=Qt.AlignCenter)
        title.setProperty("role", "title")
        text = QLabel("Votre bibliothèque est vide. Importez un export Telegram Desktop au format HTML "
                      "(dossier « ChatExport_… » contenant messages.html) pour parcourir, rechercher "
                      "et explorer vos conversations.", alignment=Qt.AlignCenter)
        text.setWordWrap(True)
        text.setMaximumWidth(520)
        b1 = QPushButton("Importer un dossier d'export…")
        b1.setProperty("variant", "primary")
        icons.bind(b1, "import", "surface", 16, "surface", "surface")
        b1.clicked.connect(on_import_dir)
        b2 = QPushButton("Importer des fichiers HTML…")
        icons.bind(b2, "file-text", "muted", 16)
        b2.clicked.connect(on_import_files)
        note = QLabel("Les fichiers d'origine ne sont jamais modifiés ; tout reste sur cet ordinateur.",
                      alignment=Qt.AlignCenter)
        note.setProperty("role", "caption")
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(b1)
        buttons.addWidget(b2)
        buttons.addStretch(1)
        lay = QVBoxLayout(self)
        lay.addStretch(1)
        lay.addWidget(logo)
        lay.addSpacing(10)
        lay.addWidget(title)
        lay.addWidget(text, 0, Qt.AlignHCenter)
        lay.addSpacing(18)
        lay.addLayout(buttons)
        lay.addSpacing(10)
        lay.addWidget(note)
        if on_discover is not None:
            self.discover_btn = QPushButton("Découvrir Telegramor")
            self.discover_btn.setProperty("variant", "ghost")
            icons.bind(self.discover_btn, "compass", "accent", 16)
            self.discover_btn.clicked.connect(on_discover)
            lay.addSpacing(6)
            lay.addWidget(self.discover_btn, 0, Qt.AlignHCenter)
        lay.addStretch(2)


class NavRail(QFrame):
    """Barre latérale : sections principales de Telegramor."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("NavRail")
        self.setFixedWidth(design.NAV_WIDTH)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(6, 12, 6, 12)
        self.lay.setSpacing(4)
        logo = QLabel(objectName="NavLogo", alignment=Qt.AlignCenter)
        logo.setPixmap(QIcon(str(ICON_PATH)).pixmap(QSize(38, 38)))
        logo.setToolTip(f"{APP_NAME} {APP_VERSION}")
        self.lay.addWidget(logo)
        self.lay.addSpacing(14)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)

    def add(self, key: str, label: str, icon_name: str, tip: str, slot, checkable: bool = False,
            bottom: bool = False) -> QToolButton:
        b = QToolButton(text=label, toolTip=tip)
        b.setObjectName(f"Nav_{key}")
        b.setAccessibleName(label)
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        b.setFixedSize(design.NAV_WIDTH - 12, 60)
        b.setCursor(Qt.PointingHandCursor)
        b.setCheckable(checkable)
        if checkable:
            self.group.addButton(b)
        icons.bind(b, icon_name, "muted", 22, "text", "accent")
        b.clicked.connect(lambda *_: slot())
        if bottom and not getattr(self, "_stretched", False):
            self.lay.addStretch(1)
            self._stretched = True
        self.lay.addWidget(b, 0, Qt.AlignHCenter)
        return b


class MainWindow(QMainWindow):
    def __init__(self, db_path: Path | None = None, settings: AppSettings | None = None, vault=None) -> None:
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.settings = settings or AppSettings()
        self.vault = vault                      # bibliothèque protégée ouverte (services.vault.Vault)
        self.db = Database(vault.working if vault is not None else db_path)
        self.library_path = vault.db_path if vault is not None else Path(self.db.path)
        self.repo = LibraryRepository(self.db)
        self.personal = PersonalData(self.db)
        self.theme = theme_for(self.settings.dark_mode)
        apply_theme(QApplication.instance(), self.theme)
        self._import_thread: QThread | None = None
        self._import_worker: ImportWorker | None = None
        self._import_dialog: QProgressDialog | None = None
        self.last_import_reports: list = []

        # --- Zones ---------------------------------------------------------
        self.engine = SearchEngine(self.db)
        self.conv_list = ConversationList()
        self.search_panel = GlobalSearchPanel(self.engine, self.theme)
        self.left = QStackedWidget()
        self.left.addWidget(self.conv_list)
        self.left.addWidget(self.search_panel)
        self.message_view = MessageView(self.repo, self.theme, self.engine)
        self.message_view.zoom = self.settings.zoom
        self.message_view.internal_video = self.settings.internal_video_player
        self.message_view.personal = self.personal
        self.search_panel.personal = self.personal
        self.info_panel = InformationPanel(self.repo)
        self.info_panel.settings = self.settings

        self.center = QStackedWidget()
        self.welcome = Welcome(self.import_directory, self.import_files, on_discover=self.show_presentation)
        self.center.addWidget(self.message_view)
        self.center.addWidget(self.welcome)

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.addWidget(self.left)
        self.splitter.addWidget(self.center)
        self.splitter.addWidget(self.info_panel)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 0)
        self.splitter.setSizes([330, 760, 310])
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(1)

        # Barre latérale | (barre du haut / zones de travail)
        self.nav = NavRail()
        self.topbar = QFrame(objectName="TopBar")
        self.topbar.setFixedHeight(design.TOPBAR_HEIGHT)
        work = QWidget()
        wl = QVBoxLayout(work)
        wl.setContentsMargins(0, 0, 0, 0)
        wl.setSpacing(0)
        wl.addWidget(self.topbar)
        wl.addWidget(self.splitter, 1)
        central = QWidget()
        cl = QHBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(self.nav)
        cl.addWidget(work, 1)
        # Racine : interface principale | page de présentation (créée à la première ouverture,
        # pour ne pas ralentir le démarrage). Basculer de l'une à l'autre ne détruit rien :
        # conversation ouverte, position, recherche et bibliothèque sont conservées.
        self.root_stack = QStackedWidget()
        self.root_stack.addWidget(central)
        self.main_page = central
        self.landing = None
        self.setCentralWidget(self.root_stack)
        self.setMinimumSize(980, 640)
        self._info_auto_hidden = False

        # --- Signaux -------------------------------------------------------
        self.conv_list.conversation_selected.connect(self.open_conversation)
        self.conv_list.sort_changed.connect(lambda m: setattr(self.settings, "conversation_sort", m))
        self.conv_list.archive_filter_changed.connect(self._on_archive_filter)
        self.archive_filter: int | None = None
        self.library_dialog: ArchiveLibraryDialog | None = None
        self.message_view.position_changed.connect(self._save_position)
        self.message_view.toggle_info_panel.connect(self.toggle_info_panel)
        self.info_panel.jump_requested.connect(lambda seq: self.message_view.jump_to_seq(seq))
        self.info_panel.open_media.connect(self._open_media)
        self.info_panel.day_requested.connect(self.message_view.go_to_day)
        self.message_view.day_changed.connect(self.info_panel.timeline.select_day)
        self.info_panel.timeline.set_accent(self.theme.accent)

        self.search_panel.hit_selected.connect(self.open_search_hit)
        self.search_panel.text_applied.connect(lambda t: self.search_field.setText(t))
        self.search_panel.export_requested.connect(self.export_search_results)
        self.message_view.personal_action.connect(self._on_personal_action)
        self.search_panel.closed.connect(self.close_search)
        self.message_view.advanced_search_requested.connect(self.advanced_search_in)
        self._build_search_bar()
        self._build_menus()
        self._build_nav()
        self.statusBar()

        geom, split = self.settings.window_state()
        if geom is not None:
            self.restoreGeometry(geom)
        else:
            self.resize(1380, 860)
        if split is not None:
            self.splitter.restoreState(split)
        self.conv_list.set_sort_mode(self.settings.conversation_sort)
        self._set_info_visible(self.settings.info_panel_visible)

        self.repo.backfill_file_hashes()       # archives importées avant la v2 du schéma
        self.refresh_library(restore=True)
        self._warn_missing_archives()
        self._personal_window = None
        self._update_thread = None
        self._assistant = None
        self.setup_ai()
        self._setup_security()
        QTimer.singleShot(1500, self._startup_checks)

    # ================================================================== #
    # Menus
    # ================================================================== #

    def _build_search_bar(self) -> None:
        """Barre du haut : section active, recherche globale (fonction centrale) et actions."""
        bar = self.topbar
        self.section_title = ElidedLabel("Conversations", objectName="TopBarTitle")
        self.section_sub = ElidedLabel(objectName="TopBarSubtitle")
        for lbl in (self.section_title, self.section_sub):
            lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addStretch(1)
        titles.addWidget(self.section_title)
        titles.addWidget(self.section_sub)
        titles.addStretch(1)
        title_box = QWidget()
        title_box.setLayout(titles)
        title_box.setFixedWidth(design.CONV_LIST_MIN - 24)

        self.search_field = QLineEdit(placeholderText="Rechercher dans toutes les conversations…")
        self.search_field.setObjectName("GlobalSearch")
        self.search_field.setAccessibleName("Recherche globale")
        self.search_field.setToolTip("Recherche plein texte dans toutes les conversations et archives (Ctrl+Maj+F)")
        self._search_icon = self.search_field.addAction(QIcon(), QLineEdit.LeadingPosition)
        self.search_field.setClearButtonEnabled(True)
        self.search_field.setMinimumWidth(300)
        self.search_field.setMaximumWidth(720)
        self.search_field.textEdited.connect(self._on_search_text)
        self.search_field.returnPressed.connect(self._on_search_return)
        hint = self.shortcut_hint = QLabel("Ctrl+Maj+F", objectName="ShortcutHint")
        hint.setToolTip("Raccourci de la recherche globale")
        hint.setFixedHeight(22)
        hint.setAlignment(Qt.AlignCenter)
        adv = QToolButton(text="Filtres", toolTip="Recherche avancée : conversation, expéditeur, dates, type… "
                                                  "(Ctrl+Maj+A)")
        adv.setProperty("variant", "secondary")
        adv.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        icons.bind(adv, "filters", "muted", 16)
        adv.clicked.connect(self.open_advanced_search)
        self.adv_btn = adv
        imp = QPushButton("Importer")
        imp.setProperty("variant", "primary")
        imp.setToolTip("Importer un dossier d'export Telegram (Ctrl+O)")
        icons.bind(imp, "import", "surface", 16, "surface", "surface")
        imp.clicked.connect(self.import_directory)
        self.theme_btn = QToolButton(toolTip="Basculer entre thème clair et sombre (Ctrl+Maj+D)")
        self.theme_btn.setAccessibleName("Thème clair ou sombre")
        self.theme_btn.clicked.connect(lambda: self.act_dark.trigger())

        h = QHBoxLayout(bar)
        h.setContentsMargins(20, 0, 16, 0)
        h.setSpacing(10)
        h.addWidget(title_box)
        h.addSpacing(8)
        h.addWidget(self.search_field, 1)
        h.addWidget(hint, 0, Qt.AlignVCenter)
        h.addWidget(adv)
        h.addStretch(0)
        h.addSpacing(12)
        h.addWidget(self.theme_btn)
        h.addWidget(imp)
        self._retheme_topbar()
        for w in (self.search_field, self.search_panel):
            QShortcut(QKeySequence(Qt.Key_Escape), w, activated=self.close_search,
                      context=Qt.WidgetWithChildrenShortcut)

    def _retheme_topbar(self) -> None:
        t = design.current()
        self._search_icon.setIcon(icons.icon("search", t.muted, 18))
        icons.bind(self.theme_btn, "sun" if t.dark else "moon", "muted", 18)

    def _build_nav(self) -> None:
        n = self.nav
        self.nav_conversations = n.add("conversations", "Conversations", "chat",
                                       "Conversations (Ctrl+K pour chercher par nom)", self.show_conversations, True)
        self.nav_search = n.add("search", "Recherche", "search", "Recherche globale (Ctrl+Maj+F)",
                                self.show_global_search, True)
        n.add("gallery", "Galerie", "image", "Galerie multimédia (Ctrl+M)", self.open_gallery)
        n.add("stats", "Statistiques", "chart", "Statistiques (Ctrl+Maj+S)", self.open_statistics)
        n.add("timeline", "Chronologie", "timeline", "Chronologie : années, mois, jours (Ctrl+T)", self.show_timeline)
        n.add("personal", "Mon espace", "star", "Favoris, notes et collections (Ctrl+B)", self.open_personal)
        n.add("library", "Archives", "archive", "Bibliothèque des archives (Ctrl+L)", self.open_library)
        self.nav_discover = n.add("discover", "Découvrir", "compass", "Présentation de Telegramor",
                                  self.show_presentation, bottom=True)
        n.add("help", "Aide", "keyboard", "Raccourcis clavier (F1)", self.show_shortcuts)
        self.nav_conversations.setChecked(True)

    def show_conversations(self) -> None:
        self.close_search()
        self.conv_list.search.setFocus()

    def show_global_search(self) -> None:
        self.show_search_panel()
        self.focus_global_search()

    def _update_section(self) -> None:
        searching = self.left.currentWidget() is self.search_panel
        self.section_title.setText("Recherche" if searching else "Conversations")
        conv = self.message_view.conv
        self.section_sub.setText(conv.name if conv else "")
        (self.nav_search if searching else self.nav_conversations).setChecked(True)

    def _build_menus(self) -> None:
        mb = self.menuBar()
        m = mb.addMenu("&Fichier")
        self._add(m, "Importer un &dossier d'export…", self.import_directory, "Ctrl+O")
        self._add(m, "Importer des fichiers &HTML ou JSON…", self.import_files, "Ctrl+Shift+O")
        self._add(m, "&Bibliothèque des archives…", self.open_library, "Ctrl+L")
        self._add(m, "&Galerie multimédia…", self.open_gallery, "Ctrl+M")
        self._add(m, "&Statistiques…", self.open_statistics, "Ctrl+Shift+S")
        self._add(m, "&Mon espace : favoris, notes, collections…", self.open_personal, "Ctrl+B")
        m.addSeparator()
        self._add(m, "&Exporter la conversation…", self.export_conversation, "Ctrl+E")
        self._add(m, "Imprimer la conversation…", self.print_conversation, "Ctrl+P")
        self._add(m, "Dossier de &preuve…", self.open_evidence)
        m.addSeparator()
        self._add(m, "Sauvegarde et restauration…", self.open_backup)
        self._add(m, "Protection par mot de passe…", self.open_protection)
        self.act_lock = self._add(m, "&Verrouiller", self.lock, "Ctrl+Shift+L")
        self._add(m, "Diagnostic de la bibliothèque…", self.open_diagnostics)
        self._add(m, "Fichiers identiques…", self.open_duplicates)
        m.addSeparator()
        self._add(m, "&Quitter", self.close, QKeySequence.Quit)

        v = mb.addMenu("&Affichage")
        self.act_dark = self._add(v, "Mode &sombre", self.toggle_dark, "Ctrl+Shift+D", checkable=True)
        self.act_dark.setChecked(self.settings.dark_mode)
        self.act_info = self._add(v, "Panneau d'&informations", self.toggle_info_panel, "Ctrl+I", checkable=True)
        v.addSeparator()
        self._add(v, "Zoom a&vant", lambda: self.change_zoom(1), QKeySequence.ZoomIn)
        self._add(v, "Zoom a&rrière", lambda: self.change_zoom(-1), QKeySequence.ZoomOut)
        self._add(v, "Taille &normale", lambda: self.change_zoom(0), "Ctrl+0")
        v.addSeparator()
        self._add(v, "Mon &nom dans les conversations…", self.choose_owner)
        self.act_video = self._add(v, "Lire les vidéos dans l'application", self.toggle_video_player, checkable=True)
        self.act_video.setChecked(self.settings.internal_video_player and MULTIMEDIA_AVAILABLE)
        self.act_video.setEnabled(MULTIMEDIA_AVAILABLE)
        if not MULTIMEDIA_AVAILABLE:
            self.act_video.setToolTip("Installer python3-pyside6.qtmultimedia et python3-pyside6.qtmultimediawidgets")
            self.act_video.setText("Lire les vidéos dans l'application (Qt Multimedia absent)")

        g = mb.addMenu("&Aller")
        mv = self.message_view
        self._add(g, "Aller à une &date…", mv.choose_date, "Ctrl+G")
        self._add(g, "&Premier message", mv.go_first, "Ctrl+Home")
        self._add(g, "&Dernier message", mv.go_last, "Ctrl+End")
        self._add(g, "&Retour", mv.go_back, "Alt+Left")
        g.addSeparator()
        self._add(g, "Jour &précédent", lambda: mv.step_day(-1), "Ctrl+PgUp")
        self._add(g, "Jour &suivant", lambda: mv.step_day(1), "Ctrl+PgDown")
        self._add(g, "&Mois précédent", lambda: mv.step_day(-1, "month"), "Ctrl+Shift+PgUp")
        self._add(g, "Semaine pré&cédente", lambda: mv.step_day(-1, "week"), "Ctrl+Alt+PgUp")
        self._add(g, "Semaine sui&vante", lambda: mv.step_day(1, "week"), "Ctrl+Alt+PgDown")
        self._add(g, "M&ois suivant", lambda: mv.step_day(1, "month"), "Ctrl+Shift+PgDown")
        self._add(g, "Afficher la &chronologie", self.show_timeline, "Ctrl+T")
        g.addSeparator()
        self._add(g, "Reprendre la &lecture (premier message non consulté)", self.resume_reading, "Ctrl+R")
        self._add(g, "Réinitialiser la lecture de cette conversation", self.message_view.reset_reading)
        g.addSeparator()
        self._add(g, "Rechercher une &conversation", lambda: self.conv_list.search.setFocus(), "Ctrl+K")

        r = mb.addMenu("&Recherche")
        self._add(r, "Rechercher dans &toutes les conversations", self.focus_global_search, "Ctrl+Shift+F")
        self._add(r, "Rechercher dans cette &conversation", mv.open_find_bar, "Ctrl+F")
        self._add(r, "Recherche &avancée…", self.open_advanced_search, "Ctrl+Shift+A")
        self._add(r, "&Fermer la recherche", self.close_search)
        r.addSeparator()
        self._add(r, "Assistant &local (Ollama)…", self.open_assistant, "Ctrl+J")
        self._add(r, "IA locale : réglages et index…", self.open_ai_settings)
        r.addSeparator()
        self._add(r, "Texte des images et transcriptions…", self.open_media_text)
        self._add(r, "&Liens, contacts et documents…", self.open_entities, "Ctrl+Shift+K")

        h = mb.addMenu("Aid&e")
        self.act_presentation = self._add(h, "&Découvrir Telegramor (présentation)", self.show_presentation)
        self._add(h, "&Raccourcis clavier", self.show_shortcuts, "F1")
        self._add(h, "Composants installés…", self.open_dependencies)
        h.addSeparator()
        self._add(h, "Rechercher une mise à &jour…", lambda: self.check_updates(manual=True))
        self.act_auto_update = self._add(h, "Vérifier les mises à jour chaque semaine", self.toggle_auto_update,
                                         checkable=True)
        self.act_auto_update.setChecked(self.settings.auto_update_check)
        self.act_auto_update.setToolTip("Désactivé par défaut. Une requête vers GitHub au plus une fois par semaine, "
                                        "sans aucune donnée personnelle.")
        h.addSeparator()
        self._add(h, "À &propos", self.about)

    def _add(self, menu, text, slot, shortcut=None, checkable=False) -> QAction:
        a = QAction(text, self)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        a.setCheckable(checkable)
        a.triggered.connect(lambda *_: slot())
        menu.addAction(a)
        return a

    # ================================================================== #
    # Bibliothèque
    # ================================================================== #

    def refresh_library(self, restore: bool = False) -> None:
        archives = self.repo.list_archives()
        self.conv_list.set_archives([(a.id, a.name) for a in archives])
        if self.archive_filter is not None and all(a.id != self.archive_filter for a in archives):
            self.archive_filter = None
        convs = self.repo.list_conversations(self.archive_filter)
        self.conv_list.set_conversations(convs)
        if self.left.currentWidget() is self.search_panel:
            self._refresh_search_filters()
        stats = self.repo.library_stats()
        self.statusBar().showMessage(
            f"{plural(stats['archives'], 'archive')} · {plural(stats['conversations'], 'conversation')} · "
            f"{plural(stats['messages'], 'message')} · {plural(stats['medias'], 'média')}")
        self.message_view.owner = self.settings.owner_name or self.repo.detect_owner()
        if not convs and not archives:
            self.center.setCurrentWidget(self.welcome)
            self.info_panel.set_conversation(None)
            self.message_view.open_conversation(None)
            return
        self.center.setCurrentWidget(self.message_view)
        target = self.conv_list.current_id()
        if restore or target is None:
            target = self.settings.last_conversation if any(c.id == self.settings.last_conversation for c in convs) \
                else None
        if target is None:
            target = convs[0].id
        self.conv_list.select(target, emit=False)
        self.open_conversation(target)

    def _on_archive_filter(self, archive_id) -> None:
        self.archive_filter = archive_id
        self.refresh_library()

    def _warn_missing_archives(self) -> None:
        missing = [a.name for a in self.repo.list_archives() if not a.root_exists]
        if missing:
            self.statusBar().showMessage(
                f"⚠ {plural(len(missing), 'archive')} introuvable(s) ({', '.join(missing[:3])}) : "
                "les messages restent consultables, mais pas les médias. "
                "Fichier → Bibliothèque des archives → Localiser…", 20000)

    def show_timeline(self) -> None:
        self._set_info_visible(True)
        self.info_panel.tabs.setCurrentWidget(self.info_panel.timeline)

    def open_gallery(self) -> None:
        win = GalleryWindow(self.repo, self, self.settings)
        if self.message_view.conv:
            win.set_conversation(self.message_view.conv.id)
        win.go_to_message.connect(self._go_to_message)
        win.personal = self.personal
        win.show()
        self._gallery = win

    def open_statistics(self) -> None:
        win = StatisticsWindow(self.db, self.repo, self.theme, self, settings=self.settings)
        if self.message_view.conv:
            win.set_conversation(self.message_view.conv.id)
        win.go_to_day.connect(self._go_to_day)
        win.search_word.connect(lambda w: (self.search(w), self.raise_(), self.activateWindow()))
        win.show()
        self._statistics = win

    def _go_to_message(self, conv_id: str, seq: int) -> None:
        if self.message_view.conv and self.message_view.conv.id == conv_id:
            self.message_view.jump_to_seq(seq, highlight=True)
        else:
            self.conv_list.select(conv_id, emit=False)
            self.open_conversation(conv_id, seq=seq, highlight=True)
        self.raise_()
        self.activateWindow()

    def _go_to_day(self, conv_id: str, day: str) -> None:
        if not self.message_view.conv or self.message_view.conv.id != conv_id:
            self.conv_list.select(conv_id, emit=False)
            self.open_conversation(conv_id)
        self.message_view.go_to_day(day)
        self.raise_()
        self.activateWindow()

    def open_library(self) -> None:
        if self.library_dialog is None:
            dlg = self.library_dialog = ArchiveLibraryDialog(self.repo, self)
            dlg.import_requested.connect(self.import_directory)
            dlg.reindex_requested.connect(lambda src: self.run_import([src], ask=False))
            dlg.update_requested.connect(self.update_archive)
            dlg.library_changed.connect(self.refresh_library)
            dlg.show_report.connect(lambda title, text: ReportDialog(text, dlg, title).exec())
        self.library_dialog.refresh()
        self.library_dialog.show()
        self.library_dialog.raise_()

    def open_conversation(self, conv_id: str, seq: int | None = None, highlight: bool = False) -> None:
        if self.presentation_visible():       # une action de navigation rend la main à l'interface
            self.close_presentation()
        conv = self.repo.get_conversation(conv_id)
        if conv is None:
            return
        self.settings.last_conversation = conv_id
        if seq is None:
            seq = self.settings.last_seq(conv_id)
            align = "top"
        else:
            align = "center"
        self.message_view.open_conversation(conv, seq, highlight=highlight, align=align)
        self.info_panel.set_conversation(conv)
        self.setWindowTitle(f"{conv.name} — {APP_NAME}")
        self._update_section()

    def _save_position(self, conv_id: str, seq: int) -> None:
        bounds = self.message_view.bounds
        # En bas de conversation : ne rien mémoriser (réouverture sur les derniers messages)
        sb = self.message_view.area.verticalScrollBar()
        at_bottom = sb.maximum() - sb.value() < 40 and bounds and self.message_view.rows \
            and self.message_view.rows[-1].seq >= bounds[1]
        self.settings.set_last_seq(conv_id, None if at_bottom else seq)

    # ================================================================== #
    # Importation
    # ================================================================== #

    def import_directory(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Choisir un dossier d'export Telegram",
                                             self.settings.last_import_dir or str(Path.home()))
        if d:
            self.settings.last_import_dir = str(Path(d).parent)
            self.run_import([d])

    def import_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "Choisir des fichiers d'export (HTML ou JSON)",
                                                self.settings.last_import_dir or str(Path.home()),
                                                "Exports Telegram (*.html *.htm *.json)")
        if files:
            self.settings.last_import_dir = str(Path(files[0]).parent)
            self.run_import(files)

    def run_import(self, sources: list[str], ask: bool = True) -> None:
        if self._import_thread is not None:
            QMessageBox.information(self, APP_NAME, "Une importation est déjà en cours.")
            return
        known = {a.source_path for a in self.repo.list_archives()}
        again = [s for s in sources if str(Path(s).resolve()) in known]
        if ask and again and QMessageBox.question(
                self, "Réimporter ?",
                "Cette archive est déjà dans la bibliothèque :\n" + "\n".join(again)
                + "\n\nLa réimporter remplacera ses messages (sans créer de doublons). Continuer ?") \
                != QMessageBox.Yes:
            return
        self._import_dialog = dlg = QProgressDialog("Analyse de l'export…", "Annuler", 0, 0, self)
        dlg.setWindowTitle("Importation")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setMinimumWidth(480)
        self._import_thread, self._import_worker = start_import(sources, self.db.path, self)
        w = self._import_worker
        # Les signaux du thread d'importation doivent être reçus par des méthodes
        # de la fenêtre (objet du thread principal) : Qt les met alors en file
        # d'attente et les exécute dans le thread de l'interface.
        w.progress.connect(self._on_import_progress)
        w.finished.connect(self._on_import_finished)
        w.failed.connect(self._on_import_failed)
        # Annulation : simple drapeau, positionné directement (le thread est occupé)
        dlg.canceled.connect(w.cancel, Qt.DirectConnection)

    @Slot(int, int, str)
    def _on_import_progress(self, done: int, total: int, label: str) -> None:
        dlg = self._import_dialog
        if dlg is not None:
            dlg.setMaximum(total)
            dlg.setValue(done)
            dlg.setLabelText(label)

    def _end_import(self) -> None:
        if self._import_dialog is not None:
            self._import_dialog.close()
            self._import_dialog.deleteLater()
            self._import_dialog = None
        if self._import_thread is not None:
            self._import_thread.wait(5000)
        self._import_thread = None
        self._import_worker = None

    def update_archive(self, old_id: int, folder: str | None = None) -> None:
        """Mise à jour d'une archive avec un export plus récent des mêmes conversations."""
        old = self.repo.get_archive(old_id)
        if old is None:
            return
        if folder is None:
            folder = QFileDialog.getExistingDirectory(
                self, f"Export plus récent pour « {old.name} »", self.settings.last_import_dir or str(Path.home()))
        if not folder:
            return
        if str(Path(folder).resolve()) == old.source_path:
            self.run_import([folder], ask=False)           # même dossier : simple réindexation
            return
        self.settings.last_import_dir = str(Path(folder).parent)
        self._pending_update = (old_id, str(Path(folder).resolve()))
        self.run_import([folder], ask=False)

    def _finish_update(self) -> None:
        old_id, new_source = self._pending_update
        self._pending_update = None
        new = next((a for a in self.repo.list_archives() if a.source_path == new_source), None)
        old = self.repo.get_archive(old_id)
        if new is None or old is None:
            return
        cmp = self.repo.compare_archives(old_id, new.id)
        text = (f"Export plus récent ajouté : {cmp['only_new']} nouveau(x) message(s).\n"
                "Favoris, notes, collections, transcriptions et index sont conservés.")
        if cmp["only_old"]:
            QMessageBox.information(self, "Mise à jour", text + f"\n\n{cmp['only_old']} message(s) ne figurent "
                                    f"que dans l'ancien export « {old.name} » (supprimés depuis dans Telegram ?) : "
                                    "les deux archives sont conservées pour ne rien perdre.")
            return
        if QMessageBox.question(self, "Mise à jour", text + f"\n\nL'ancien export « {old.name} » ne contient aucun "
                                "message absent du nouveau. Le retirer de la bibliothèque ? (ses fichiers ne sont "
                                "pas supprimés)") == QMessageBox.Yes:
            self.repo.delete_archive(old_id)
            self.refresh_library()
            if self.library_dialog is not None and self.library_dialog.isVisible():
                self.library_dialog.refresh()

    @Slot(list)
    def _on_import_finished(self, reports: list) -> None:
        self._end_import()
        self.refresh_library()
        if self.library_dialog is not None and self.library_dialog.isVisible():
            self.library_dialog.refresh()
        self.last_import_reports = reports
        if reports:
            self.show_import_report("\n\n".join(r[1] for r in reports))
        if getattr(self, "_pending_update", None):
            self._finish_update()

    @Slot(str)
    def _on_import_failed(self, err: str) -> None:
        self._pending_update = None
        self._end_import()
        QMessageBox.critical(self, "Échec de l'importation", err[:3000])
        self.refresh_library()

    def show_import_report(self, text: str) -> None:
        ReportDialog(text, self).exec()

    # ================================================================== #
    # Affichage
    # ================================================================== #

    # ================================================================== #
    # Recherche
    # ================================================================== #

    def _refresh_search_filters(self) -> None:
        convs = self.repo.list_conversations()
        first = min((c.first_date for c in convs if c.first_date), default=None)
        last = max((c.last_date for c in convs if c.last_date), default=None)
        self.search_panel.filters.populate(
            [(c.id, c.name) for c in sorted(convs, key=lambda c: c.name.casefold())],
            [(a.id, a.name) for a in self.repo.list_archives()],
            self.engine.senders(), first, last)

    def show_search_panel(self) -> None:
        if self.presentation_visible():       # une action de navigation rend la main à l'interface
            self.close_presentation()
        if self.left.currentWidget() is not self.search_panel:
            self._refresh_search_filters()
            self.left.setCurrentWidget(self.search_panel)
        self._update_section()

    def focus_global_search(self) -> None:
        if self.presentation_visible():       # une action de navigation rend la main à l'interface
            self.close_presentation()
        self.search_field.setFocus()
        self.search_field.selectAll()

    def _on_search_text(self, text: str) -> None:
        if text.strip():
            self.show_search_panel()
        self.search_panel.set_text(text)

    def _on_search_return(self) -> None:
        self.show_search_panel()
        self.search_panel.set_text(self.search_field.text(), immediate=True)
        self.search_panel.focus_results()

    def open_advanced_search(self) -> None:
        self.show_search_panel()
        self.search_panel.filters_btn.setChecked(True)
        self.search_panel.set_text(self.search_field.text(), immediate=True)

    def advanced_search_in(self, text: str, conv_id: str) -> None:
        """Depuis la barre de recherche d'une conversation : recherche avancée filtrée sur elle."""
        self.search_field.setText(text)
        self.show_search_panel()
        self.search_panel.filters.set_conversation(conv_id)
        self.search_panel.filters_btn.setChecked(True)
        self.search_panel.set_text(text, immediate=True)

    def search(self, text: str) -> None:
        """Lance une recherche globale (utilisé aussi par les tests)."""
        self.search_field.setText(text)
        self.show_search_panel()
        self.search_panel.set_text(text, immediate=True)

    def open_search_hit(self, hit, terms: list[str]) -> None:
        """Ouvre la conversation du résultat, positionnée sur le message, surligné."""
        self.message_view.terms = list(terms)
        if self.message_view.conv is None or self.message_view.conv.id != hit.conversation_id:
            self.conv_list.select(hit.conversation_id, emit=False)
            self.open_conversation(hit.conversation_id, seq=hit.seq, highlight=True)
        else:
            self.message_view.reload()
            self.message_view.jump_to_seq(hit.seq, highlight=True)
        self.statusBar().showMessage(
            f"{hit.conversation_name} · {hit.sender or ''} · {day_long((hit.date_local or '')[:10] or None)}", 4000)

    def close_search(self) -> None:
        if self.left.currentWidget() is self.search_panel:
            self.left.setCurrentWidget(self.conv_list)
            current = self.message_view.conv
            if current:
                self.conv_list.select(current.id, emit=False)
        self.message_view.set_highlight_terms([])
        self._update_section()

    def toggle_dark(self) -> None:
        self.settings.dark_mode = self.act_dark.isChecked()
        self.theme = theme_for(self.settings.dark_mode)
        apply_theme(QApplication.instance(), self.theme)
        self.message_view.set_theme(self.theme)
        self.search_panel.set_theme(self.theme)
        self.info_panel.timeline.set_accent(self.theme.accent)
        self.info_panel.retheme()
        self.conv_list.retheme()
        self._retheme_topbar()
        if self.landing is not None:
            self.landing.retheme()
        for win in (getattr(self, "_gallery", None), getattr(self, "_statistics", None)):
            try:
                if win is not None and win.isVisible() and hasattr(win, "retheme"):
                    win.retheme(self.theme)
            except RuntimeError:
                pass

    def toggle_info_panel(self) -> None:
        self._info_auto_hidden = False
        show = not self.info_panel.isVisible()
        self._info_forced = show and self.width() < self.COMPACT_WIDTH
        if not show and self.width() < self.COMPACT_WIDTH:
            self._info_forced = False
        self._set_info_visible(show)

    COMPACT_WIDTH = 1180

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        # Fenêtre étroite : le panneau d'informations s'efface pour laisser la place
        # à la lecture (le réglage de l'utilisateur n'est pas modifié).
        narrow = self.width() < self.COMPACT_WIDTH
        self.shortcut_hint.setVisible(self.width() >= 1240)
        if narrow and not self.info_panel.isHidden() and not self._info_auto_hidden \
                and not getattr(self, "_info_forced", False):
            self._info_auto_hidden = True
            self.info_panel.hide()
            self.message_view.info_btn.setChecked(False)
        elif not narrow:
            self._info_forced = False
        if not narrow and self._info_auto_hidden:
            self._info_auto_hidden = False
            if self.settings.info_panel_visible:
                self.info_panel.show()
                self.message_view.info_btn.setChecked(True)

    def _set_info_visible(self, visible: bool) -> None:
        self.info_panel.setVisible(visible)
        self.settings.info_panel_visible = visible
        self.act_info.setChecked(visible)
        self.message_view.info_btn.setChecked(visible)

    def change_zoom(self, direction: int) -> None:
        z = self.settings.zoom
        if direction == 0:
            z = 100
        else:
            steps = list(ZOOM_STEPS)
            i = min(range(len(steps)), key=lambda k: abs(steps[k] - z))
            z = steps[max(0, min(len(steps) - 1, i + direction))]
        self.settings.zoom = z
        self.message_view.set_zoom(z)
        self.statusBar().showMessage(f"Zoom : {z} %", 2000)

    def toggle_video_player(self) -> None:
        self.settings.internal_video_player = self.act_video.isChecked()
        self.message_view.internal_video = self.act_video.isChecked()

    def choose_owner(self) -> None:
        names = sorted({r[0] for r in self.db.conn.execute(
            "SELECT DISTINCT name FROM participants")}, key=str.casefold)
        detected = self.repo.detect_owner()
        options = ["(aucun — tous les messages à gauche)"] + names
        current = self.settings.owner_name or detected
        idx = options.index(current) if current in options else 0
        name, ok = QInputDialog.getItem(
            self, "Mon nom", "Vos messages s'affichent à droite, sur fond bleu.\n"
            + (f"Détecté automatiquement : {detected}\n" if detected else "") + "Qui êtes-vous ?",
            options, idx, False)
        if ok:
            owner = None if name == options[0] else name
            self.settings.owner_name = owner or ""
            self.message_view.set_owner(owner)

    def _open_media(self, media) -> None:
        if media.media_type == "photo":
            items = self.repo.medias(self.message_view.conv.id, ("photo",))
            idx = next((i for i, m in enumerate(items) if m.id == media.id), 0)
            ImageViewer(items, idx, self).exec()
        elif media.file_available:
            play_video(media.abs_file, self, self.settings.internal_video_player)
        else:
            QMessageBox.information(self, APP_NAME, f"Fichier introuvable :\n{media.file_path}")

    def show_shortcuts(self) -> None:
        rows = [("Importer un dossier d'export", "Ctrl+O"), ("Bibliothèque des archives", "Ctrl+L"),
                ("Galerie multimédia", "Ctrl+M"),
                ("Galerie : copier la sélection vers un dossier", "Ctrl+Maj+C  (Ctrl/Maj + clic pour sélectionner)"),
                ("Statistiques", "Ctrl+Maj+S"),
                ("Rechercher dans toutes les conversations", "Ctrl+Maj+F"),
                ("Rechercher dans la conversation", "Ctrl+F  (Entrée / Maj+Entrée)"),
                ("Recherche avancée", "Ctrl+Maj+A"), ("Rechercher une conversation par nom", "Ctrl+K"),
                ("Aller à une date", "Ctrl+G"), ("Jour précédent / suivant", "Ctrl+PgPréc / Ctrl+PgSuiv"),
                ("Semaine précédente / suivante", "Ctrl+Alt+PgPréc / PgSuiv"),
                ("Mois précédent / suivant", "Ctrl+Maj+PgPréc / PgSuiv"), ("Chronologie", "Ctrl+T"),
                ("Premier / dernier message", "Ctrl+Début / Ctrl+Fin"), ("Revenir après un saut", "Alt+←"),
                ("Panneau d'informations", "Ctrl+I"), ("Zoom avant / arrière / normal", "Ctrl++ / Ctrl+− / Ctrl+0"),
                ("Mode sombre", "Ctrl+Maj+D"), ("Fermer la recherche, une visionneuse", "Échap"),
                ("Mon espace : favoris, notes, collections", "Ctrl+B"),
                ("Reprendre la lecture (premier message non consulté)", "Ctrl+R"),
                ("Exporter / imprimer la conversation", "Ctrl+E / Ctrl+P"),
                ("Favori, note, collection, fil de discussion", "clic droit sur un message"),
                ("Assistant local (Ollama, facultatif)", "Ctrl+J"),
                ("Liens, contacts et documents", "Ctrl+Maj+K"),
                ("Verrouiller (bibliothèque protégée par mot de passe)", "Ctrl+Maj+L")]
        html = "<table cellspacing='6'>" + "".join(
            f"<tr><td>{a}</td><td><b>{k}</b></td></tr>" for a, k in rows) + "</table>"
        box = QMessageBox(self)
        box.setWindowTitle("Raccourcis clavier")
        box.setTextFormat(Qt.RichText)
        box.setText(html)
        box.exec()

    # ================================================================== #
    # Page de présentation
    # ================================================================== #

    def show_presentation(self) -> None:
        if self.landing is None:
            from ui.landing_page import LandingPage
            self.landing = LandingPage(APP_VERSION)
            self.landing.close_requested.connect(self.close_presentation)
            self.root_stack.addWidget(self.landing)
        self.landing.reset()
        self.root_stack.setCurrentWidget(self.landing)
        self.landing.scroll.setFocus()

    def close_presentation(self) -> None:
        self.root_stack.setCurrentWidget(self.main_page)
        if self.message_view.conv is not None:
            self.message_view.setFocus()

    def presentation_visible(self) -> bool:
        return self.landing is not None and self.root_stack.currentWidget() is self.landing

    def about(self) -> None:
        QMessageBox.about(self, APP_NAME,
                          f"<b>{APP_NAME}</b> {APP_VERSION}<br>Bibliothèque personnelle de conversations Telegram."
                          "<br><br>"
                          "Fonctionnement 100 % local : aucune donnée n'est transmise. Seule la vérification "
                          "des mises à jour, facultative et désactivée par défaut, contacte GitHub.<br>"
                          f"Bibliothèque : <code>{self.db.path}</code>")

    # ================================================================== #
    # Données personnelles (favoris, notes, collections, lecture, fils)
    # ================================================================== #

    def _on_personal_action(self, action: str, msg) -> None:
        conv, mid = msg.conversation_id, msg.message_id
        if action == "favorite":
            on = self.personal.toggle_favorite(conv, mid)
            self.statusBar().showMessage("Ajouté aux favoris" if on else "Retiré des favoris", 3000)
        elif action == "note":
            from ui.personal_window import NoteDialog
            excerpt = (msg.text or msg.service_text or "").replace("\n", " ")[:160]
            dlg = NoteDialog(msg.note or "", f"{msg.sender or ''} · {day_long(msg.day) if msg.day else ''}\n"
                             f"« {excerpt} »", self)
            if dlg.exec() != QDialog.Accepted:
                return
            self.personal.set_note(conv, mid, dlg.text)
        elif action.startswith("collection:") or action == "new_collection":
            if action == "new_collection":
                name, ok = QInputDialog.getText(self, "Nouvelle collection", "Nom de la collection :")
                if not ok or not name.strip():
                    return
                try:
                    cid = self.personal.create_collection(name)
                except ValueError as exc:
                    QMessageBox.warning(self, "Nouvelle collection", str(exc))
                    return
            else:
                cid = int(action.split(":", 1)[1])
            added = self.personal.add_to_collection(cid, conv, mid)
            name = next((c.name for c in self.personal.collections() if c.id == cid), "")
            self.statusBar().showMessage(f"Ajouté à « {name} »" if added else f"Déjà dans « {name} »", 3000)
        elif action == "thread":
            self.show_thread(conv, mid)
            return
        elif action == "mark_read":
            self.message_view.mark_read_until(msg)
            self.statusBar().showMessage("Position de lecture enregistrée à ce message", 3000)
            return
        self.message_view.reload()
        self._refresh_personal_window()

    def show_thread(self, conv_id: str, message_id: int) -> None:
        from services.threads import build_thread
        from ui.personal_window import ThreadDialog
        try:
            thread = build_thread(self.db, conv_id, message_id)
        except ValueError as exc:
            QMessageBox.information(self, "Fil de discussion", str(exc))
            return
        conv = self.repo.get_conversation(conv_id)
        dlg = ThreadDialog(thread, conv.name if conv else "", self)
        dlg.go_to.connect(self._go_to_message)
        dlg.show()
        self._thread_dialog = dlg

    def resume_reading(self) -> None:
        if not self.message_view.resume_reading():
            self.statusBar().showMessage("Aucune position de lecture mémorisée pour cette conversation.", 4000)

    def open_personal(self) -> None:
        from ui.personal_window import PersonalWindow
        if self._personal_window is None:
            w = self._personal_window = PersonalWindow(self.personal, self.repo, self)
            w.go_to.connect(self._go_to_message)
            w.changed.connect(self.message_view.reload)
            w.export_requested.connect(self.export_keys)
        self._personal_window.refresh()
        self._personal_window.show()
        self._personal_window.raise_()

    def _refresh_personal_window(self) -> None:
        if self._personal_window is not None and self._personal_window.isVisible():
            self._personal_window.refresh()

    # ================================================================== #
    # Exports et impression
    # ================================================================== #

    def _conv_names(self) -> dict[str, str]:
        return {c.id: c.name for c in self.repo.list_conversations()}

    def export_conversation(self, mode: str = "export") -> None:
        from services import conversation_export as cx
        from ui.conversation_export_dialog import ConversationExportDialog
        conv = self.message_view.conv
        if conv is None:
            QMessageBox.information(self, APP_NAME, "Ouvrez d'abord une conversation.")
            return
        dlg = ConversationExportDialog(
            conv.name, lambda a, b: cx.gather_conversation(self.repo, conv.id, a, b), self, mode=mode,
            period=((conv.first_date or "")[:10] or None, (conv.last_date or "")[:10] or None),
            conv_names={conv.id: conv.name}, default_dir=self.settings.last_export_dir)
        dlg.exec()

    def print_conversation(self) -> None:
        self.export_conversation(mode="print")

    def export_keys(self, title: str, keys: list) -> None:
        from services import conversation_export as cx
        from ui.conversation_export_dialog import ConversationExportDialog
        msgs = cx.gather_keys(self.repo, keys)
        ConversationExportDialog(title, lambda a, b: msgs, self, conv_names=self._conv_names(),
                                 default_dir=self.settings.last_export_dir).exec()

    EXPORT_SEARCH_LIMIT = 5000

    def export_search_results(self, query) -> None:
        page = self.engine.search(query, 0, self.EXPORT_SEARCH_LIMIT)
        if page.total > self.EXPORT_SEARCH_LIMIT:
            QMessageBox.information(self, "Exporter les résultats",
                                    f"{page.total} résultats : seuls les {self.EXPORT_SEARCH_LIMIT} premiers "
                                    "(selon le tri choisi) seront exportés.")
        from services.personal_data import describe_query
        self.export_keys(f"Recherche : {describe_query(query)}",
                         [(h.conversation_id, h.message_id) for h in page.hits])

    # ================================================================== #
    # Maintenance : sauvegarde, diagnostic, doublons, composants, mises à jour
    # ================================================================== #

    def open_backup(self) -> None:
        from ui.tools_dialogs import BackupDialog
        dlg = BackupDialog(self.db, self.settings.file_path(), APP_VERSION, self, vault=self.vault)
        dlg.personal_restored.connect(lambda: (self.message_view.reload(), self._refresh_personal_window()))
        dlg.library_restore_requested.connect(lambda path: (self.restore_library(path), dlg.close()))
        dlg.exec()

    def restore_library(self, path: str) -> None:
        from services import backup
        if self.vault is not None:
            QMessageBox.information(self, "Restaurer la bibliothèque",
                                    "La bibliothèque est protégée par mot de passe. Retirez d'abord la protection "
                                    "(Fichier › Protection par mot de passe), restaurez, puis réactivez-la. Les "
                                    "données personnelles, elles, peuvent être restaurées directement.")
            return
        if QMessageBox.question(self, "Restaurer la bibliothèque",
                                "La bibliothèque actuelle va être remplacée par celle de la sauvegarde (elle est "
                                "conservée à côté), puis Telegramor redémarrera. Continuer ?") != QMessageBox.Yes:
            return
        db_path = Path(self.db.path)
        self.settings.sync()
        self.db.close()
        from services.vault import discard_if_temporary
        try:
            kept = backup.restore_library(Path(path), db_path, self.settings.file_path())
        except backup.BackupError as exc:
            discard_if_temporary(path)
            self.db = Database(db_path)                 # la bibliothèque d'origine est intacte
            QMessageBox.critical(self, "Restauration impossible", str(exc))
            self._restart()
            return
        discard_if_temporary(path)
        QMessageBox.information(self, "Restauration terminée",
                                f"Bibliothèque restaurée. L'ancienne est conservée ici :\n{kept}\n\n"
                                "Telegramor va redémarrer.")
        self._restart()

    def _restart(self) -> None:
        import sys
        from PySide6.QtCore import QProcess
        QProcess.startDetached(sys.executable, sys.argv)
        self._skip_save = True
        QApplication.instance().quit()

    def open_diagnostics(self) -> None:
        from ui.tools_dialogs import DiagnosticsDialog
        dlg = DiagnosticsDialog(Path(self.db.path), self)
        dlg.rebuild_index.connect(self.repo.rebuild_search_index)
        dlg.show()
        dlg.start()
        self._diagnostics = dlg

    def open_duplicates(self) -> None:
        from ui.tools_dialogs import DuplicatesDialog
        dlg = DuplicatesDialog(self.db, self.repo, self)
        dlg.go_to.connect(self._go_to_message)
        dlg.show()
        self._duplicates = dlg

    def open_dependencies(self) -> None:
        from ui.tools_dialogs import DependenciesDialog
        DependenciesDialog(self).exec()

    def toggle_auto_update(self) -> None:
        self.settings.auto_update_check = self.act_auto_update.isChecked()
        if self.settings.auto_update_check:
            self.check_updates(manual=False)

    def check_updates(self, manual: bool = True) -> None:
        from datetime import datetime
        from ui.tools_dialogs import check_updates_async, show_update_result
        if self._update_thread is not None and self._update_thread.isRunning():
            return
        self.settings.last_update_check = datetime.now().isoformat(timespec="seconds")

        def done(info) -> None:
            if manual or info.newer:
                show_update_result(self, info)

        def failed(msg: str) -> None:
            if manual:
                QMessageBox.information(self, "Mises à jour", "Impossible de joindre GitHub (connexion absente ?). "
                                        f"Telegramor fonctionne normalement hors ligne.\n\nDétail : {msg}")

        self._update_thread = check_updates_async(self, APP_VERSION, done, failed)

    # ================================================================== #
    # IA locale (Ollama) : facultative, désactivée par défaut
    # ================================================================== #

    def setup_ai(self) -> None:
        """Branche (ou débranche) la recherche par le sens selon les réglages."""
        from services.ollama_client import OllamaClient, OllamaError
        from services.semantic_search import OllamaSemanticProvider
        self.engine.semantic = None
        s = self.settings
        if s.ai_enabled and s.ai_embed_model:
            try:
                self.engine.semantic = OllamaSemanticProvider(self.db, OllamaClient(s.ai_url), s.ai_embed_model,
                                                              s.ai_batch)
            except OllamaError:
                self.engine.semantic = None
        self.search_panel.filters.set_semantic_available(self.engine.semantic_available)

    def open_ai_settings(self) -> None:
        from ui.assistant_window import AiSettingsDialog
        dlg = AiSettingsDialog(self.settings, Path(self.db.path), self)
        dlg.changed.connect(self._ai_changed)
        dlg.show()
        self._ai_settings = dlg

    def _ai_changed(self) -> None:
        self.setup_ai()
        if self._assistant is not None:
            self._assistant.settings_changed()

    def open_assistant(self) -> None:
        from ui.assistant_window import AssistantWindow
        if self._assistant is None:
            convs = sorted(((c.id, c.name) for c in self.repo.list_conversations()), key=lambda x: x[1].casefold())
            current = self.message_view.conv.id if self.message_view.conv else None
            w = self._assistant = AssistantWindow(self.settings, Path(self.db.path), convs, current, self)
            w.go_to.connect(self._go_to_message)
            w.open_settings.connect(self.open_ai_settings)
        self._assistant.show()
        self._assistant.raise_()

    def _conversation_choices(self) -> list[tuple[str, str]]:
        return sorted(((c.id, c.name) for c in self.repo.list_conversations()), key=lambda x: x[1].casefold())

    def open_media_text(self) -> None:
        from ui.media_text_dialog import MediaTextDialog
        current = self.message_view.conv.id if self.message_view.conv else None
        dlg = MediaTextDialog(self.settings, Path(self.db.path), self._conversation_choices(), current, self)
        dlg.changed.connect(self.message_view.reload)
        dlg.show()
        self._media_text = dlg

    def open_evidence(self) -> None:
        from ui.evidence_dialog import EvidenceDialog
        current = self.message_view.conv.id if self.message_view.conv else None
        EvidenceDialog(self.repo, self.personal, APP_VERSION, self._conversation_choices(), current,
                       self.vault, self).exec()

    def open_entities(self) -> None:
        from ui.entities_window import EntitiesWindow
        current = self.message_view.conv.id if self.message_view.conv else None
        w = EntitiesWindow(Path(self.db.path), self._conversation_choices(), current, self)
        w.go_to.connect(self._go_to_message)
        w.show()
        self._entities = w

    def _startup_checks(self) -> None:
        """Composants facultatifs absents (signalés une fois par version) et mise à jour hebdomadaire."""
        from services import dependencies, update_check
        if self.settings.deps_notified != APP_VERSION:
            absent = [s for s in dependencies.check_all() if not s.available]
            self.settings.deps_notified = APP_VERSION
            if absent:
                self.statusBar().showMessage(
                    "Composants facultatifs absents : " + ", ".join(s.dep.label for s in absent[:3])
                    + " — Aide › Composants installés", 15000)
        if self.settings.auto_update_check and update_check.auto_check_due(self.settings.last_update_check):
            self.check_updates(manual=False)

    # ================================================================== #
    # Protection par mot de passe et verrouillage automatique
    # ================================================================== #

    def _setup_security(self) -> None:
        import time
        self._locked = False
        self._last_activity = time.monotonic()
        self.act_lock.setEnabled(self.vault is not None)
        if self.vault is None:
            return
        QApplication.instance().installEventFilter(self)
        self._security_timer = QTimer(self)
        self._security_timer.setInterval(30_000)
        self._security_timer.timeout.connect(self._security_tick)
        self._security_timer.start()
        self._last_save = time.monotonic()
        self.setWindowTitle(f"{APP_NAME} 🔒")

    def _stop_security(self) -> None:
        timer = getattr(self, "_security_timer", None)
        if timer is not None:
            timer.stop()
            QApplication.instance().removeEventFilter(self)

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802
        from PySide6.QtCore import QEvent
        if ev.type() in (QEvent.KeyPress, QEvent.MouseButtonPress, QEvent.MouseMove, QEvent.Wheel):
            import time
            self._last_activity = time.monotonic()
        return False

    def _security_tick(self) -> None:
        import time
        now = time.monotonic()
        minutes = self.settings.lock_minutes
        if minutes and not self._locked and now - self._last_activity > minutes * 60:
            self.lock()
        elif not self._locked and now - self._last_save > 300:
            self.save_vault()

    def save_vault(self) -> None:
        import time
        if self.vault is None or not self.vault.modified():
            return
        try:
            self.vault.save(self.db.conn)
            self._last_save = time.monotonic()
        except Exception as exc:
            self.statusBar().showMessage(f"Rechiffrement de la bibliothèque impossible : {exc}", 15000)

    def lock(self) -> None:
        if self.vault is None or self._locked:
            return
        from ui.security_dialogs import LockDialog
        self._locked = True
        self.save_vault()
        app = QApplication.instance()
        hidden = [w for w in app.topLevelWidgets() if w.isVisible()]
        for w in hidden:
            w.hide()
        dlg = LockDialog(self.vault)
        result = dlg.exec()
        self._locked = False
        import time
        self._last_activity = time.monotonic()
        if result == 2:                          # « Quitter Telegramor »
            self.close()
            return
        for w in hidden:
            w.show()

    def open_protection(self) -> None:
        from ui.security_dialogs import ProtectionDialog
        dlg = ProtectionDialog(self.vault, self.settings.lock_minutes, self)
        dlg.protect_requested.connect(self._protect_library)
        dlg.unprotect_requested.connect(self._unprotect_library)
        dlg.password_changed.connect(lambda pw: self.vault.change_password(pw, self.db.conn))
        dlg.lock_requested.connect(self.lock)
        dlg.lock_delay_changed.connect(lambda v: setattr(self.settings, "lock_minutes", v))
        dlg.exec()

    def _protect_library(self, password: str) -> None:
        from services import vault
        self.message_view._emit_position()
        self.settings.sync()
        self.db.close()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            vault.protect(self.library_path, password)
        except (vault.VaultError, OSError) as exc:
            QApplication.restoreOverrideCursor()
            self.db = Database(self.library_path)
            QMessageBox.critical(self, "Protection", f"La protection n'a pas pu être activée :\n{exc}")
            self._restart()
            return
        QApplication.restoreOverrideCursor()
        QMessageBox.information(self, "Protection activée", "La bibliothèque est chiffrée. Telegramor va "
                                "redémarrer et vous demander le mot de passe.")
        self._restart()

    def _unprotect_library(self) -> None:
        self.message_view._emit_position()
        self.settings.sync()
        self.db.close()
        try:
            self.vault.unprotect()
        except Exception as exc:
            self.db = Database(self.vault.working)
            QMessageBox.critical(self, "Protection", f"La protection n'a pas pu être retirée :\n{exc}")
            return
        self.vault = None
        QMessageBox.information(self, "Protection retirée", "La bibliothèque est de nouveau enregistrée en clair. "
                                "Telegramor va redémarrer.")
        self._restart()

    # ================================================================== #

    def closeEvent(self, e) -> None:  # noqa: N802
        if getattr(self, "_skip_save", False):          # redémarrage après restauration
            self._stop_security()
            super().closeEvent(e)
            return
        self._stop_security()
        self.message_view._emit_position()
        self.settings.save_window_state(self.saveGeometry(), self.splitter.saveState())
        self.settings.sync()
        if self._import_worker is not None:
            self._import_worker.cancel()
        if self._import_thread is not None:
            self._import_thread.quit()
            self._import_thread.wait(5000)
        if self._update_thread is not None and self._update_thread.isRunning():
            self._update_thread.wait(9000)
        self.db.close()
        if self.vault is not None:              # rechiffre puis efface la copie de travail
            try:
                self.vault.close(save=True)
            except Exception as exc:  # jamais silencieux : la copie de travail est conservée
                QMessageBox.critical(self, "Protection", f"Le rechiffrement de la bibliothèque a échoué :\n{exc}"
                                     f"\n\nLa copie de travail est conservée : {self.vault.working}")
        super().closeEvent(e)


def run_gui(argv: list[str], db_path: Path | None = None) -> int:
    # Messages techniques de FFmpeg (décodage matériel…) inutiles pour l'utilisateur
    QLoggingCategory.setFilterRules("qt.multimedia.ffmpeg.info=false\nqt.multimedia.ffmpeg.debug=false")
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setDesktopFileName("telegram-archive-explorer")
    app.setWindowIcon(QIcon(str(ICON_PATH)))
    # Boutons standard de Qt (Oui, Non, Annuler, Fermer…) en français si les
    # traductions sont installées (paquet Debian qt6-translations-l10n)
    from PySide6.QtCore import QLibraryInfo, QTranslator
    tr = QTranslator(app)
    if tr.load("qtbase_fr", QLibraryInfo.path(QLibraryInfo.TranslationsPath)) or \
            tr.load("qtbase_fr", "/usr/share/qt6/translations"):
        app.installTranslator(tr)
    f = app.font()
    if f.pointSizeF() < 10:
        f.setPointSizeF(10)
        app.setFont(f)
    from database.db_manager import default_db_path
    from services import vault as vault_mod
    real = Path(db_path) if db_path else default_db_path()
    opened = None
    if vault_mod.is_protected(real):
        from ui.security_dialogs import UnlockDialog
        dlg = UnlockDialog(real)
        if dlg.exec() != QDialog.Accepted or dlg.vault is None:
            return 0
        opened = dlg.vault
    win = MainWindow(db_path, vault=opened)
    win.show()
    return app.exec()

