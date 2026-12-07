"""Page de présentation « Découvrir Telegramor » (hors écran)."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

pytest.importorskip("PySide6.QtWidgets")

from pathlib import Path  # noqa: E402

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QLabel, QMessageBox  # noqa: E402

from app.settings import AppSettings  # noqa: E402
from database.db_manager import Database  # noqa: E402
from database.repositories import LibraryRepository  # noqa: E402
from importer.import_manager import import_path  # noqa: E402
from tests.conftest import build_synthetic_exports  # noqa: E402

LANDING_SOURCE = Path(__file__).resolve().parents[1] / "ui" / "landing_page.py"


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
    w = MainWindow(path, st)
    w.resize(1380, 860)
    w.show()
    qapp.processEvents()
    yield w
    if w.act_dark.isChecked():                 # le thème est global à l'application
        w.act_dark.trigger()
    w.close()


def settle(qapp, n: int = 6) -> None:
    for _ in range(n):
        qapp.processEvents()


def open_page(win, qapp):
    win.show_presentation()
    win.landing.animations_enabled = False
    settle(qapp)
    return win.landing


def texts(widget) -> str:
    return "\n".join(lab.text() for lab in widget.findChildren(QLabel))


def test_page_created_lazily_and_opened_from_menu_and_nav(win, qapp):
    assert win.landing is None                         # rien n'est construit au démarrage
    from PySide6.QtWidgets import QMenu
    menus = [o for o in win.act_presentation.associatedObjects() if isinstance(o, QMenu)]
    assert [m.title() for m in menus] == ["Aid&e"]
    assert win.act_presentation.text() == "&Découvrir Telegramor (présentation)"
    win.act_presentation.trigger()
    settle(qapp)
    assert win.presentation_visible()
    win.landing.back_btn.click()
    assert not win.presentation_visible()
    win.nav_discover.click()
    assert win.presentation_visible()


def test_close_preserves_conversation_and_library(win, qapp):
    conv_before = win.message_view.conv.id
    selected_before = win.conv_list.current_id()
    convs_before = [c.id for c in win.repo.list_conversations()]
    status_before = win.statusBar().currentMessage()
    page = open_page(win, qapp)
    page.scroll_to("privacy")
    for btn in (page.back_btn, page.start_btn, page.return_btn, page.final_btn):
        win.show_presentation()
        btn.click()
        settle(qapp)
        assert win.root_stack.currentWidget() is win.main_page
        assert win.message_view.conv is not None and win.message_view.conv.id == conv_before
        assert win.conv_list.current_id() == selected_before
    assert [c.id for c in win.repo.list_conversations()] == convs_before
    assert win.statusBar().currentMessage() == status_before
    # Échap ferme aussi la page
    win.show_presentation()
    settle(qapp)
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeySequence, QShortcut
    esc = [sc for sc in win.landing.findChildren(QShortcut) if sc.key() == QKeySequence(Qt.Key_Escape)]
    assert len(esc) == 1
    esc[0].activated.emit()
    settle(qapp)
    assert not win.presentation_visible()


def test_internal_links_and_scrolling(win, qapp):
    page = open_page(win, qapp)
    sb = page.scroll.verticalScrollBar()
    assert sb.maximum() > 2000                         # page longue, défilement vertical
    assert sb.value() == 0
    page.discover_btn.click()                          # « Découvrir les fonctionnalités »
    settle(qapp)
    assert abs(sb.value() - page.section_offset("features")) <= 2
    assert page.current_section() == "features"
    assert page.chips["features"].isChecked()
    for key in ("why", "search", "spaces", "privacy", "performance"):
        page.chips[key].click()
        settle(qapp)
        assert abs(sb.value() - min(sb.maximum(), page.section_offset(key))) <= 2, key
    page.scroll_to("install")
    settle(qapp)
    assert page.top_btn.isVisible()                    # retour en haut proposé
    page.top_btn.click()
    settle(qapp)
    assert sb.value() == 0
    assert not page.top_btn.isVisible()


def test_smooth_scroll_animation_reaches_target(win, qapp):
    import time
    page = open_page(win, qapp)
    page.animations_enabled = True
    page.scroll_to("performance")
    assert page._anim is not None
    deadline = time.monotonic() + 3
    while page._anim.state() and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    sb = page.scroll.verticalScrollBar()
    assert abs(sb.value() - min(sb.maximum(), page.section_offset("performance"))) <= 2


def test_reopening_starts_at_top(win, qapp):
    page = open_page(win, qapp)
    page.scroll_to("install")
    win.close_presentation()
    win.show_presentation()
    settle(qapp)
    assert page.scroll.verticalScrollBar().value() == 0


def test_light_and_dark_themes(win, qapp):
    from app import design
    page = open_page(win, qapp)
    assert not design.current().dark
    light_bg = page.content.grab().toImage().pixelColor(5, page.anchors["why"].y() + 5)
    page.scroll_to("search")
    settle(qapp)
    win.act_dark.trigger()                             # basculement avec la page ouverte
    settle(qapp, 10)
    assert design.current().dark
    assert win.presentation_visible()
    dark_bg = page.content.grab().toImage().pixelColor(5, page.anchors["why"].y() + 5)
    assert dark_bg.lightness() < 60 < light_bg.lightness()
    assert abs(page.scroll.verticalScrollBar().value() - page.section_offset("search")) <= 2
    win.act_dark.trigger()
    settle(qapp, 10)
    assert not design.current().dark


def test_small_window_has_no_horizontal_overflow(win, qapp):
    min_before = win.minimumSizeHint().width()
    page = open_page(win, qapp)
    win.resize(win.minimumSize())                      # 980 × 640, la plus petite fenêtre
    settle(qapp, 10)
    assert page.content.width() <= page.scroll.viewport().width()
    assert page.sections_btn.isVisible() and not page.chip_box.isVisible()
    # La page seule, plus étroite encore : colonnes et blocs s'empilent
    from ui.landing_page import LandingPage, ResponsiveGrid, ResponsiveRow
    alone = LandingPage("1.6")
    alone.resize(700, 600)
    alone.show()
    settle(qapp, 10)
    assert alone.content.width() <= alone.scroll.viewport().width()
    assert all(g.columns <= 2 for g in alone.content.findChildren(ResponsiveGrid))
    assert all(r.stacked for r in alone.content.findChildren(ResponsiveRow))
    alone.close()
    # La page ne doit pas élargir la largeur minimale de la fenêtre principale
    assert win.minimumSizeHint().width() <= min_before


def test_content_matches_documented_features(win, qapp):
    page = open_page(win, qapp)
    all_text = texts(page)
    for title in ("Vos conversations Telegram, enfin à portée de recherche.",
                  "Ne perdez plus vos conversations dans vos archives.",
                  "Tout ce qu'il faut pour explorer vos archives.",
                  "Retrouvez une conversation en quelques secondes.",
                  "Bien plus qu'un simple lecteur de conversations.",
                  "Vos données restent chez vous.",
                  "Une bibliothèque conçue pour de grandes archives.",
                  "Simple à installer, facile à utiliser.",
                  "Vos conversations méritent une bibliothèque à leur hauteur."):
        assert title in all_text, title
    for feature in ("Importation des archives", "Bibliothèque multi-archives", "Recherche intelligente",
                    "Galerie multimédia", "Statistiques", "Chronologie"):
        assert feature in all_text
    assert "SQLite FTS5" in all_text
    for value in ("≈ 21 s", "≈ 11 s", "< 10 ms", "< 0,3 s"):
        assert value in all_text
    assert "ne constituent pas une garantie" in all_text
    # La commande d'installation suit la version réelle de l'application
    from app.main_window import APP_VERSION
    from ui.landing_page import deb_version
    assert f"telegram-archive-explorer_{deb_version(APP_VERSION)}_all.deb" in all_text
    assert deb_version("1.6") == "1.6.0" and deb_version("1.6.2") == "1.6.2"


def test_copy_command_to_clipboard(win, qapp):
    from PySide6.QtWidgets import QApplication, QToolButton
    page = open_page(win, qapp)
    btn = next(b for b in page.content.findChildren(QToolButton) if b.accessibleName() == "Copier la commande")
    btn.click()
    assert QApplication.clipboard().text().startswith("sudo apt install ./telegram-archive-explorer_")


def test_no_network_needed(win, qapp, monkeypatch):
    src = LANDING_SOURCE.read_text(encoding="utf-8")
    for forbidden in ("QtNetwork", "QtWebEngine", "urllib", "requests", "http.client", "QNetworkAccessManager"):
        assert forbidden not in src, forbidden
    opened = []
    from PySide6.QtGui import QDesktopServices
    monkeypatch.setattr(QDesktopServices, "openUrl", staticmethod(lambda url: opened.append(url.toString())))
    page = open_page(win, qapp)
    page.scroll_to("conclusion")
    assert opened == []                                # rien n'est ouvert sans clic
    page.github_btn.click()
    assert opened == ["https://github.com/nouhailler/telegramor"]


def test_navigation_actions_leave_presentation(win, qapp):
    open_page(win, qapp)
    win.focus_global_search()                          # Ctrl+Maj+F
    assert not win.presentation_visible()
    open_page(win, qapp)
    conv = win.repo.list_conversations()[0].id
    win.open_conversation(conv)
    assert not win.presentation_visible()


def test_welcome_screen_offers_presentation(qapp, tmp_path):
    from app.main_window import MainWindow
    st = AppSettings(QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat))
    st.s.clear()
    w = MainWindow(tmp_path / "vide.sqlite", st)
    w.show()
    qapp.processEvents()
    assert w.center.currentWidget() is w.welcome
    w.welcome.discover_btn.click()
    assert w.presentation_visible()
    w.close()
