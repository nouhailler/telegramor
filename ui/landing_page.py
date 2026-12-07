"""Page de présentation de Telegramor (« Découvrir Telegramor »).

Page native de la fenêtre principale, entièrement en widgets Qt : aucune vue
HTML, aucun accès réseau, aucune ressource distante. Les illustrations sont
dessinées au `QPainter` à partir des jetons du thème courant : ce sont des
représentations schématiques, jamais des captures d'écran.

La page ne lit ni n'écrit la bibliothèque : elle n'affiche que des textes
fixes. Elle émet `close_requested` pour rendre la main à l'interface
principale ; seul le lien vers le dépôt GitHub ouvre le navigateur, et
uniquement sur clic.
"""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor, QDesktopServices, QFont, QFontDatabase, QKeySequence, QLinearGradient, QPainter, QPainterPath, QPen,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication, QBoxLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QPushButton, QScrollArea,
    QSizePolicy, QToolButton, QVBoxLayout, QWidget,
)

from app import design, icons

REPO_URL = "https://github.com/nouhailler/telegramor"
CONTENT_MAX_WIDTH = 1120

# Sections : clé, libellé de navigation
SECTIONS = [
    ("hero", "Accueil"),
    ("why", "Pourquoi"),
    ("features", "Fonctionnalités"),
    ("search", "Recherche"),
    ("spaces", "Espaces"),
    ("privacy", "Confidentialité"),
    ("performance", "Performances"),
    ("install", "Installation"),
]

# Couleurs propres à la présentation (bleu profond de la marque), par thème
HERO = {
    False: ("#163A6E", "#2563B0", "#5A55C4"),
    True: ("#0D1B33", "#163763", "#2C2C6E"),
}


def deb_version(app_version: str) -> str:
    """Version du paquet Debian, calculée comme `packaging/build_deb.sh`."""
    return app_version if app_version.count(".") >= 2 else f"{app_version}.0"


def tone(name: str) -> str:
    """Couleur d'une catégorie de fonctionnalités, accordée au thème."""
    t = design.current()
    if name == "pink":
        return "#E58BB5" if t.dark else "#C9568A"
    return getattr(t, name)


def _rgba(color: str, alpha: float) -> str:
    c = QColor(color)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha:.2f})"


# --------------------------------------------------------------------------- #
# Briques de mise en page
# --------------------------------------------------------------------------- #

def label(text: str, role: str | None = None, obj: str | None = None, wrap: bool = True,
          selectable: bool = False) -> QLabel:
    lab = QLabel(text)
    if role:
        lab.setProperty("role", role)
    if obj:
        lab.setObjectName(obj)
    lab.setWordWrap(wrap)
    lab.setTextFormat(Qt.PlainText)
    if selectable:
        lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return lab


def icon_tile(name: str, color: str, size: int = 44, icon_size: int = 22, radius: int = 12) -> QLabel:
    tile = QLabel(alignment=Qt.AlignCenter)
    tile.setObjectName("LandingIconTile")
    tile.setFixedSize(size, size)
    tile.setStyleSheet(f"background: {_rgba(color, 0.18 if design.current().dark else 0.12)}; "
                       f"border-radius: {radius}px; border: none;")
    tile.setPixmap(icons.pixmap(name, color, icon_size))
    return tile


def bullet(text: str, color: str, icon_name: str = "check") -> QWidget:
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(8)
    ic = QLabel()
    ic.setPixmap(icons.pixmap(icon_name, color, 14))
    ic.setFixedSize(16, 18)
    ic.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
    h.addWidget(ic, 0, Qt.AlignTop)
    h.addWidget(label(text, obj="LandingBullet"), 1)
    return w


def card() -> QFrame:
    f = QFrame()
    f.setObjectName("LandingCard")
    return f


class ResponsiveGrid(QWidget):
    """Grille dont le nombre de colonnes suit la largeur disponible."""

    def __init__(self, min_col: int = 300, max_cols: int = 3, spacing: int = 16, parent=None,
                 allowed: tuple[int, ...] | None = None) -> None:
        super().__init__(parent)
        self.min_col, self.max_cols = min_col, max_cols
        self.allowed = allowed            # ex. (1, 2, 4) : jamais 3 + 1 carte orpheline
        self.items: list[QWidget] = []
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(spacing)
        self.columns = 0
        # Largeur minimale fixe (une colonne) : sans elle, la grille imposerait la largeur
        # de toutes ses colonnes et empêcherait la page de rétrécir.
        self.setMinimumWidth(min(min_col, 280))

    def add(self, w: QWidget) -> None:
        self.items.append(w)
        self._relayout(self.columns or 1, force=True)

    def columns_for(self, width: int) -> int:
        sp = self.grid.spacing()
        n = max(1, min(self.max_cols, (width + sp) // (self.min_col + sp)))
        if self.allowed:
            n = max(c for c in self.allowed if c <= n) if any(c <= n for c in self.allowed) else 1
        return n

    def _relayout(self, cols: int, force: bool = False) -> None:
        if cols == self.columns and not force:
            return
        self.columns = cols
        for w in self.items:
            self.grid.removeWidget(w)
        for c in range(self.max_cols):
            self.grid.setColumnStretch(c, 1 if c < cols else 0)
        for i, w in enumerate(self.items):
            self.grid.addWidget(w, i // cols, i % cols)

    # La hauteur demandée dépend du nombre de colonnes, donc de la largeur : la zone
    # défilante interroge heightForWidth avant de redimensionner la page.
    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        self._relayout(self.columns_for(width))
        return self.grid.heightForWidth(width)

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._relayout(self.columns_for(e.size().width()))


class ResponsiveRow(QWidget):
    """Deux blocs côte à côte, empilés sous une largeur donnée."""

    def __init__(self, breakpoint: int = 860, spacing: int = 40, parent=None) -> None:
        super().__init__(parent)
        self.breakpoint = breakpoint
        self.box = QBoxLayout(QBoxLayout.LeftToRight, self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(spacing)
        self.setMinimumWidth(300)          # idem : les blocs s'empilent au lieu de déborder

    @property
    def stacked(self) -> bool:
        return self.box.direction() == QBoxLayout.TopToBottom

    def _orient(self, width: int) -> None:
        d = QBoxLayout.TopToBottom if width < self.breakpoint else QBoxLayout.LeftToRight
        if d != self.box.direction():
            self.box.setDirection(d)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        self._orient(width)
        return self.box.heightForWidth(width) if self.box.hasHeightForWidth() else self.box.sizeHint().height()

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._orient(e.size().width())


# --------------------------------------------------------------------------- #
# Illustrations (représentations schématiques dessinées au QPainter)
# --------------------------------------------------------------------------- #

class Illustration(QWidget):
    BASE = QSize(460, 340)          # repère de dessin, mis à l'échelle

    def __init__(self, min_h: int = 260, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(min_h)
        self.setMinimumWidth(240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.BASE

    def paintEvent(self, _e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        bw, bh = self.BASE.width(), self.BASE.height()
        s = min(self.width() / bw, self.height() / bh)
        p.translate((self.width() - bw * s) / 2, (self.height() - bh * s) / 2)
        p.scale(s, s)
        self.draw(p, design.current())
        p.end()

    def draw(self, p: QPainter, t) -> None:
        raise NotImplementedError

    # Outils de dessin
    @staticmethod
    def rrect(p, r: QRectF, radius: float, fill, pen=None) -> None:
        path = QPainterPath()
        path.addRoundedRect(r, radius, radius)
        p.setPen(pen if pen is not None else Qt.NoPen)
        p.fillPath(path, QColor(fill) if isinstance(fill, str) else fill)
        if pen is not None:
            p.drawPath(path)

    def shadowed(self, p, r: QRectF, radius: float, fill) -> None:
        for i, a in ((6, 18), (3, 26)):
            self.rrect(p, r.translated(0, i), radius, QColor(0, 0, 0, a))
        self.rrect(p, r, radius, fill)

    def text(self, p, r: QRectF, s: str, color, size: float = 8, bold: bool = False,
             align=Qt.AlignLeft | Qt.AlignVCenter) -> None:
        f = QFont(self.font())
        f.setPointSizeF(size)
        f.setBold(bold)
        p.setFont(f)
        p.setPen(QColor(color))
        p.drawText(r, int(align), s)

    def line(self, p, x, y, w, color, h: float = 7) -> None:
        self.rrect(p, QRectF(x, y, w, h), h / 2, color)


class HeroIllustration(Illustration):
    """Bibliothèque de conversations : messages, dates, fichiers, médias, recherche."""

    def draw(self, p, t) -> None:
        card_bg = "#182131" if t.dark else "#FFFFFF"
        soft = QColor(255, 255, 255, 40)
        # Archives empilées derrière
        self.rrect(p, QRectF(72, 22, 316, 272), 20, soft)
        self.rrect(p, QRectF(54, 34, 316, 272), 20, QColor(255, 255, 255, 70))
        # Carte principale : une conversation
        main = QRectF(34, 48, 318, 272)
        self.shadowed(p, main, 18, card_bg)
        muted = QColor(t.muted)
        faint = QColor(t.faint)
        faint.setAlpha(150)
        p.setBrush(QColor(t.violet))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(62, 76), 13, 13)
        self.line(p, 84, 66, 120, QColor(t.text).darker(100) if not t.dark else QColor(t.text), 8)
        self.line(p, 84, 80, 70, faint, 6)
        self.rrect(p, QRectF(262, 66, 78, 20), 10, t.panel)
        self.text(p, QRectF(262, 66, 78, 20), "2019 – 2024", muted, 7, align=Qt.AlignCenter)
        p.fillRect(QRectF(34, 100, 318, 1), QColor(t.border))
        self.rrect(p, QRectF(158, 110, 70, 18), 9, t.panel)
        self.text(p, QRectF(158, 110, 70, 18), "12 mai", muted, 7, True, Qt.AlignCenter)
        # Bulle reçue
        self.rrect(p, QRectF(50, 136, 176, 42), 12, t.panel)
        self.line(p, 62, 147, 140, faint, 6)
        self.line(p, 62, 161, 96, faint, 6)
        # Bulle envoyée avec un résultat de recherche surligné
        self.rrect(p, QRectF(168, 186, 170, 30), 12, t.bubble_out)
        self.line(p, 180, 198, 48, faint, 6)
        self.rrect(p, QRectF(232, 195, 58, 12), 4, t.highlight)
        self.line(p, 294, 198, 30, faint, 6)
        # Photo
        photo = QRectF(50, 224, 128, 82)
        g = QLinearGradient(photo.topLeft(), photo.bottomRight())
        g.setColorAt(0, QColor(t.secondary))
        g.setColorAt(1, QColor(t.turquoise))
        self.rrect(p, photo, 12, g)
        p.setBrush(QColor(255, 255, 255, 200))
        p.drawEllipse(QPointF(150, 246), 9, 9)
        hill = QPainterPath(QPointF(50, 300))
        hill.lineTo(92, 258)
        hill.lineTo(122, 282)
        hill.lineTo(142, 266)
        hill.lineTo(178, 300)
        hill.closeSubpath()
        clip = QPainterPath()
        clip.addRoundedRect(photo, 12, 12)
        p.fillPath(hill.intersected(clip), QColor(255, 255, 255, 120))
        # Fichier joint
        self.rrect(p, QRectF(190, 232, 148, 48), 12, t.panel)
        self.rrect(p, QRectF(200, 240, 32, 32), 9, t.accent_soft)
        p.drawPixmap(QPointF(207, 247), icons.pixmap("file-text", t.accent, 18))
        self.line(p, 242, 246, 80, faint, 6)
        self.line(p, 242, 260, 50, faint, 6)
        # Recherche flottante
        sr = QRectF(226, 12, 214, 40)
        self.shadowed(p, sr, 20, card_bg)
        p.drawPixmap(QPointF(240, 22), icons.pixmap("search", t.accent, 20))
        self.line(p, 268, 27, 52, faint, 8)
        self.rrect(p, QRectF(324, 24, 60, 14), 5, t.highlight)
        self.line(p, 390, 27, 34, faint, 8)
        # Médias
        mg = QRectF(354, 112, 98, 98)
        self.shadowed(p, mg, 16, card_bg)
        cols = (t.accent, t.violet, t.turquoise, t.warning)
        for i, c in enumerate(cols):
            r = QRectF(364 + (i % 2) * 41, 122 + (i // 2) * 41, 37, 37)
            self.rrect(p, r, 8, c)
        p.drawPixmap(QPointF(405 + 8, 122 + 9), icons.pixmap("play", "#ffffff", 20))
        # Activité
        ac = QRectF(354, 222, 98, 78)
        self.shadowed(p, ac, 16, card_bg)
        for i, hgt in enumerate((18, 30, 22, 42, 34, 50, 26)):
            self.rrect(p, QRectF(366 + i * 11, 288 - hgt, 7, hgt), 3, t.accent if i == 5 else t.accent_soft)


class SearchIllustration(Illustration):
    """Une recherche et ses résultats (données fictives)."""
    BASE = QSize(520, 320)

    def draw(self, p, t) -> None:
        self.rrect(p, QRectF(0, 0, 520, 320), 16, t.surface, QPen(QColor(t.border), 1))
        field = QRectF(20, 18, 480, 44)
        self.rrect(p, field, 12, t.input_bg, QPen(QColor(t.accent), 1.5))
        p.drawPixmap(QPointF(34, 30), icons.pixmap("search", t.muted, 20))
        phrase = '"train de nuit"'
        self.text(p, QRectF(64, 18, 300, 44), phrase, t.accent_text, 10, True)
        x0 = 64 + p.fontMetrics().horizontalAdvance(phrase) + 8
        self.text(p, QRectF(x0, 18, 120, 44), "-avion", t.danger, 10, True)
        x = 20
        for chip in ("Expéditeur", "Période : 2025", "Type : messages"):
            w = 26 + len(chip) * 6.2
            self.rrect(p, QRectF(x, 74, w, 26), 13, t.accent_soft)
            self.text(p, QRectF(x, 74, w, 26), chip, t.accent_text, 7.8, True, Qt.AlignCenter)
            x += w + 8
        self.text(p, QRectF(22, 108, 200, 24), "3 résultats", t.muted, 8, True)
        self.text(p, QRectF(380, 108, 70, 24), "1 / 3", t.muted, 8, True, Qt.AlignRight | Qt.AlignVCenter)
        p.drawPixmap(QPointF(458, 112), icons.pixmap("chevron-up", t.muted, 16))
        p.drawPixmap(QPointF(478, 112), icons.pixmap("chevron-down", t.muted, 16))
        rows = [("Le ", "train de nuit", " est parfait", t.violet, "12 mai 2025"),
                ("On prend le ", "train de nuit", " pour Florence ?", t.turquoise, "3 juin 2025"),
                ("Réservé : ", "train de nuit", ", voiture 12", t.warning, "28 juin 2025")]
        faint = QColor(t.faint)
        faint.setAlpha(170)
        for i, (pre, hit, post, color, day) in enumerate(rows):
            y = 136 + i * 58
            r = QRectF(14, y, 492, 52)
            if i == 0:
                self.rrect(p, r, 10, t.accent_soft)
                self.rrect(p, QRectF(14, y + 8, 3, 36), 1.5, t.accent)
            p.setBrush(QColor(color))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(42, y + 26), 13, 13)
            self.line(p, 66, y + 10, 90, faint, 7)
            self.text(p, QRectF(380, y + 4, 112, 18), day, t.faint, 7.4, align=Qt.AlignRight | Qt.AlignVCenter)
            f = QFont(self.font())
            f.setPointSizeF(8.6)
            p.setFont(f)
            fm = p.fontMetrics()
            tx, ty = 66.0, y + 24
            p.setPen(QColor(t.text))
            p.drawText(QRectF(tx, ty, 300, 20), int(Qt.AlignLeft | Qt.AlignVCenter), pre)
            tx += fm.horizontalAdvance(pre)
            hw = fm.horizontalAdvance(hit)
            self.rrect(p, QRectF(tx - 2, ty + 1, hw + 4, 18), 4, t.highlight)
            p.setFont(f)
            p.setPen(QColor(t.text))
            p.drawText(QRectF(tx, ty, hw + 4, 20), int(Qt.AlignLeft | Qt.AlignVCenter), hit)
            tx += hw
            p.drawText(QRectF(tx, ty, 300, 20), int(Qt.AlignLeft | Qt.AlignVCenter), post)


class PrivacyIllustration(Illustration):
    """Un ordinateur qui contient une bibliothèque locale protégée ; le nuage est barré."""
    BASE = QSize(420, 300)

    def draw(self, p, t) -> None:
        stroke = QPen(QColor(t.text if not t.dark else t.muted), 3)
        screen = QRectF(20, 30, 290, 190)
        self.rrect(p, screen, 16, t.surface, stroke)
        self.rrect(p, screen.adjusted(12, 12, -12, -12), 10, t.accent_soft)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t.border_strong))
        p.drawRect(QRectF(150, 222, 30, 26))
        self.rrect(p, QRectF(104, 248, 122, 10), 5, t.border_strong)
        # Rayonnage de livres (la bibliothèque)
        colors = (t.accent, t.violet, t.turquoise, t.warning, t.secondary, tone("pink"), t.accent)
        x = 52
        for i, c in enumerate(colors):
            h = 74 + (i * 13) % 26
            self.rrect(p, QRectF(x, 190 - h, 18, h), 3, c)
            x += 22
        self.rrect(p, QRectF(44, 190, 166, 6), 3, t.border_strong)
        # Base SQLite
        db = QColor(t.accent)
        p.setBrush(db)
        p.drawRect(QRectF(222, 120, 54, 56))
        p.drawEllipse(QRectF(222, 168, 54, 16))
        p.setBrush(db.lighter(125))
        p.drawEllipse(QRectF(222, 112, 54, 16))
        p.setPen(QPen(QColor(255, 255, 255, 120), 2))
        p.drawArc(QRectF(222, 134, 54, 16), 180 * 16, 180 * 16)
        p.drawArc(QRectF(222, 152, 54, 16), 180 * 16, 180 * 16)
        # Bouclier
        sh = QPainterPath(QPointF(232, 52))
        sh.lineTo(268, 64)
        sh.cubicTo(268, 92, 254, 106, 232, 116)
        sh.cubicTo(210, 106, 196, 92, 196, 64)
        sh.closeSubpath()
        p.setPen(QPen(QColor(t.surface), 3))
        p.setBrush(QColor(t.success))
        p.drawPath(sh)
        p.setPen(QPen(QColor("#ffffff"), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([QPointF(219, 82), QPointF(229, 92), QPointF(247, 72)])
        # Nuage barré, à l'extérieur
        faint = QColor(t.faint)
        cloud = QPainterPath()
        cloud.addEllipse(QRectF(334, 66, 40, 34))
        cloud.addEllipse(QRectF(356, 54, 44, 44))
        cloud.addEllipse(QRectF(380, 72, 32, 28))
        cloud.addRoundedRect(QRectF(334, 82, 78, 22), 11, 11)
        p.setPen(Qt.NoPen)
        p.fillPath(cloud.simplified(), QColor(faint.red(), faint.green(), faint.blue(), 90))
        p.setPen(QPen(QColor(t.danger), 4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(336, 50), QPointF(412, 116))
        dash = QPen(QColor(t.faint), 2, Qt.DashLine)
        p.setPen(dash)
        p.drawLine(QPointF(312, 100), QPointF(326, 94))


class MiniIllustration(Illustration):
    BASE = QSize(260, 120)

    def __init__(self, kind: str, parent=None) -> None:
        super().__init__(110, parent)
        self.kind = kind

    def draw(self, p, t) -> None:
        self.rrect(p, QRectF(0, 0, 260, 120), 12, t.panel)
        faint = QColor(t.faint)
        faint.setAlpha(160)
        if self.kind == "conversations":
            self.rrect(p, QRectF(14, 14, 150, 28), 10, t.surface)
            self.line(p, 26, 24, 110, faint, 7)
            self.rrect(p, QRectF(96, 48, 150, 28), 10, t.bubble_out)
            self.line(p, 108, 58, 60, faint, 7)
            self.rrect(p, QRectF(172, 58, 50, 9), 3, t.highlight)
            self.rrect(p, QRectF(14, 82, 120, 26), 10, t.surface)
            self.line(p, 26, 91, 80, faint, 7)
        elif self.kind == "medias":
            cols = (t.accent, t.violet, t.turquoise, t.warning, t.secondary, tone("pink"), t.success, t.accent_soft)
            for i, c in enumerate(cols):
                r = QRectF(14 + (i % 4) * 60, 12 + (i // 4) * 50, 52, 44)
                self.rrect(p, r, 8, c)
            p.drawPixmap(QPointF(14 + 60 + 16, 12 + 12), icons.pixmap("play", "#ffffff", 20))
            p.drawPixmap(QPointF(14 + 180 + 16, 62 + 12), icons.pixmap("file", t.accent, 20))
        else:
            hs = (22, 40, 30, 58, 46, 74, 52, 36, 64, 28)
            for i, h in enumerate(hs):
                self.rrect(p, QRectF(18 + i * 23, 104 - h, 14, h), 4, t.accent if i == 5 else t.accent_soft)
            p.fillRect(QRectF(14, 105, 232, 1.5), QColor(t.border_strong))


# --------------------------------------------------------------------------- #
# Arrière-plans des bandeaux en dégradé
# --------------------------------------------------------------------------- #

class GradientBand(QFrame):
    """Bandeau pleine largeur en dégradé de bleu profond (en-tête et conclusion)."""

    def paintEvent(self, e) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c0, c1, c2 = HERO[design.current().dark]
        g = QLinearGradient(QPointF(0, 0), QPointF(self.width(), self.height()))
        g.setColorAt(0, QColor(c0))
        g.setColorAt(0.6, QColor(c1))
        g.setColorAt(1, QColor(c2))
        p.fillRect(self.rect(), g)
        # Motif discret : cercles concentriques
        p.setPen(QPen(QColor(255, 255, 255, 18), 1.5))
        center = QPointF(self.width() * 0.92, self.height() * 0.1)
        for r in range(80, 560, 80):
            p.drawEllipse(center, r, r)
        p.end()
        super().paintEvent(e)


# --------------------------------------------------------------------------- #
# La page
# --------------------------------------------------------------------------- #

class LandingPage(QWidget):
    """Présentation de Telegramor, intégrée à la fenêtre principale."""

    close_requested = Signal()
    SCROLL_MS = 420

    def __init__(self, app_version: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Landing")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.app_version = app_version
        self.animations_enabled = True
        self.anchors: dict[str, QWidget] = {}
        self.chips: dict[str, QPushButton] = {}
        self._anim: QPropertyAnimation | None = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self._build_bar())
        self.scroll = QScrollArea()
        self.scroll.setObjectName("LandingScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.verticalScrollBar().setSingleStep(24)
        self.scroll.verticalScrollBar().valueChanged.connect(self._on_scroll)
        lay.addWidget(self.scroll, 1)

        self.top_btn = QToolButton(self)
        self.top_btn.setObjectName("LandingTop")
        self.top_btn.setToolTip("Revenir en haut de la page")
        self.top_btn.setAccessibleName("Revenir en haut")
        self.top_btn.setFixedSize(44, 44)
        self.top_btn.setCursor(Qt.PointingHandCursor)
        self.top_btn.clicked.connect(self.scroll_to_top)
        self.top_btn.hide()
        self._retheme_bar()

        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self.close_requested.emit,
                  context=Qt.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence(Qt.CTRL | Qt.Key_Home), self, activated=self.scroll_to_top,
                  context=Qt.WidgetWithChildrenShortcut)
        self._build_content()

    # ------------------------------------------------------------ Barre
    def _build_bar(self) -> QWidget:
        bar = QFrame(objectName="LandingBar")
        bar.setFixedHeight(design.TOPBAR_HEIGHT)
        h = QHBoxLayout(bar)
        h.setContentsMargins(16, 0, 16, 0)
        h.setSpacing(10)
        self.back_btn = QPushButton("Retour à l'application")
        self.back_btn.setObjectName("LandingBack")
        self.back_btn.setToolTip("Fermer la présentation (Échap)")
        self.back_btn.clicked.connect(self.close_requested.emit)
        h.addWidget(self.back_btn)
        self.bar_title = QLabel("Présentation de Telegramor", objectName="TopBarTitle")
        h.addSpacing(6)
        h.addWidget(self.bar_title)
        h.addStretch(1)
        self.chip_box = QWidget()
        ch = QHBoxLayout(self.chip_box)
        ch.setContentsMargins(0, 0, 0, 0)
        ch.setSpacing(4)
        for key, text in SECTIONS:
            b = QPushButton(text)
            b.setProperty("variant", "chip")
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda *_, k=key: self.scroll_to(k))
            ch.addWidget(b)
            self.chips[key] = b
        self.chips["hero"].setChecked(True)
        # Les puces ne doivent jamais imposer de largeur minimale à la page (ni, par la pile
        # de pages, à la fenêtre principale) : elles s'affichent seulement si la place suffit.
        self.chip_box.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.chip_box.hide()
        h.addWidget(self.chip_box)
        self.sections_btn = QToolButton(text="Sections")
        self.sections_btn.setProperty("variant", "secondary")
        self.sections_btn.setPopupMode(QToolButton.InstantPopup)
        self.sections_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        menu = QMenu(self.sections_btn)
        for key, text in SECTIONS:
            menu.addAction(text, lambda k=key: self.scroll_to(k))
        self.sections_btn.setMenu(menu)
        h.addWidget(self.sections_btn)
        return bar

    def _retheme_bar(self) -> None:
        icons.bind(self.back_btn, "back", "text", 16)
        icons.bind(self.sections_btn, "list", "muted", 16)
        icons.bind(self.top_btn, "arrow-up", "surface", 20, "surface", "surface")

    # ------------------------------------------------------------ Contenu
    def _build_content(self) -> None:
        old = self.scroll.takeWidget()
        if old is not None:
            old.deleteLater()
        self.anchors.clear()
        content = QWidget(objectName="LandingContent")
        v = QVBoxLayout(content)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        for builder in (self._hero, self._why, self._features, self._search, self._spaces, self._privacy,
                        self._performance, self._install, self._conclusion):
            v.addWidget(builder())
        self.content = content
        self.scroll.setWidget(content)

    def _section(self, key: str, band: str = "plain", eyebrow: str = "", title: str = "",
                 lead: str = "") -> tuple[QFrame, QVBoxLayout]:
        """Section pleine largeur avec une colonne centrée de largeur limitée."""
        outer = GradientBand() if band == "gradient" else QFrame()
        outer.setObjectName({"gradient": "LandingHero", "alt": "LandingBandAlt"}.get(band, "LandingBand"))
        outer.setAttribute(Qt.WA_StyledBackground, True)
        row = QHBoxLayout(outer)
        row.setContentsMargins(32, 56, 32, 56)
        inner = QWidget()
        inner.setMaximumWidth(CONTENT_MAX_WIDTH)
        col = QVBoxLayout(inner)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(14)
        row.addWidget(inner, 1)
        if eyebrow:
            col.addWidget(label(eyebrow.upper(), "eyebrow"))
        if title:
            col.addWidget(label(title, "headline"))
        if lead:
            lab = label(lead, "lead")
            lab.setMaximumWidth(820)
            col.addWidget(lab)
        if title or lead:
            col.addSpacing(10)
        self.anchors[key] = outer
        return outer, col

    def _hero(self) -> QWidget:
        outer, col = self._section("hero", "gradient")
        outer.layout().setContentsMargins(32, 64, 32, 64)
        row = ResponsiveRow(860, 40)
        text = QWidget()
        tv = QVBoxLayout(text)
        tv.setContentsMargins(0, 0, 0, 0)
        tv.setSpacing(16)
        tv.addWidget(label("TELEGRAMOR · TELEGRAM ARCHIVE EXPLORER", "eyebrow"))
        tv.addWidget(label("Vos conversations Telegram, enfin à portée de recherche.", "display"))
        tv.addWidget(label("Telegramor transforme vos exports Telegram en une bibliothèque personnelle, locale et "
                           "consultable. Retrouvez vos conversations, explorez vos archives, recherchez vos messages "
                           "et redécouvrez vos souvenirs numériques.", "lead"))
        for ic, txt in (("shield", "100 % local et indépendant."),
                        ("search", "Recherche rapide dans toutes vos archives."),
                        ("layers", "Conversations, photos, vidéos et fichiers réunis.")):
            line = QWidget()
            lh = QHBoxLayout(line)
            lh.setContentsMargins(0, 0, 0, 0)
            lh.setSpacing(10)
            tile = QLabel(alignment=Qt.AlignCenter)
            tile.setObjectName("HeroPoint")
            tile.setFixedSize(30, 30)
            tile.setPixmap(icons.pixmap(ic, "#ffffff", 16))
            lh.addWidget(tile)
            lh.addWidget(label(txt, obj="HeroArgument"), 1)
            tv.addWidget(line)
        tv.addSpacing(8)
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        self.discover_btn = QPushButton("Découvrir les fonctionnalités")
        self.discover_btn.setObjectName("HeroPrimary")
        self.discover_btn.setCursor(Qt.PointingHandCursor)
        self.discover_btn.clicked.connect(lambda: self.scroll_to("features"))
        self.start_btn = QPushButton("Commencer à utiliser Telegramor")
        self.start_btn.setObjectName("HeroSecondary")
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.clicked.connect(self.close_requested.emit)
        buttons.addWidget(self.discover_btn)
        buttons.addWidget(self.start_btn)
        buttons.addStretch(1)
        tv.addLayout(buttons)
        tv.addStretch(1)
        row.box.addWidget(text, 5)
        ill = HeroIllustration(300)
        ill.setToolTip("Illustration schématique")
        row.box.addWidget(ill, 4)
        col.addWidget(row)
        return outer

    def _why(self) -> QWidget:
        outer, col = self._section(
            "why", "plain", "Pourquoi Telegramor ?", "Ne perdez plus vos conversations dans vos archives.",
            "Les exports Telegram contiennent parfois des années de conversations, de photos, de vidéos et de "
            "documents. Mais retrouver une information précise dans ces archives peut vite devenir compliqué. "
            "Telegramor transforme ces exports en une bibliothèque organisée et consultable.")
        grid = ResponsiveGrid(230, 4, allowed=(1, 2, 4))
        for ic, color, title, text in (
                ("layers", "accent", "Centralisation", "Rassemblez plusieurs exports dans une bibliothèque unique."),
                ("search", "turquoise", "Recherche", "Retrouvez rapidement un message, une personne ou un contenu."),
                ("compass", "violet", "Exploration", "Parcourez vos conversations par date, période ou expéditeur."),
                ("lock", "success", "Confidentialité", "Vos archives restent sur votre ordinateur.")):
            c = card()
            cv = QVBoxLayout(c)
            cv.setContentsMargins(20, 20, 20, 20)
            cv.setSpacing(10)
            cv.addWidget(icon_tile(ic, tone(color)))
            cv.addWidget(label(title, obj="LandingCardTitle"))
            cv.addWidget(label(text, obj="LandingBody"))
            cv.addStretch(1)
            grid.add(c)
        col.addWidget(grid)
        return outer

    FEATURES = [
        ("import", "accent", "Importation des archives",
         "Les exports de Telegram Desktop deviennent une bibliothèque.",
         ["Exports HTML (et JSON) produits par Telegram Desktop", "Importation de plusieurs archives",
          "Rapport détaillé après importation", "Doublons détectés et écartés à l'indexation"]),
        ("archive", "violet", "Bibliothèque multi-archives",
         "Plusieurs exports, une seule bibliothèque cohérente.",
         ["Regroupement de plusieurs exports", "Fusion des conversations qui se recoupent",
          "Reconnaissance des conversations renommées", "Archives déplacées ou indisponibles gérées",
          "Vérification de l'intégrité et réindexation"]),
        ("search", "turquoise", "Recherche intelligente",
         "Un moteur plein texte pour toutes vos conversations.",
         ["Recherche globale ou dans une conversation", "Recherche avancée avec filtres",
          "Par expéditeur, période et type de contenu", "Insensible à la casse et aux accents",
          "Mise en évidence des résultats"]),
        ("image", "warning", "Galerie multimédia",
         "Tous les médias de la bibliothèque, au même endroit.",
         ["Photos, vidéos, GIF et autocollants", "Fichiers, audio et liens",
          "Filtres par conversation, expéditeur et année", "Copie groupée des médias vers un dossier"]),
        ("chart", "success", "Statistiques",
         "Comprendre l'activité d'une conversation ou de la bibliothèque.",
         ["Nombre de messages et jours actifs", "Répartition mensuelle",
          "Activité par heure et jour de la semaine", "Expéditeurs et médias", "Mots les plus fréquents"]),
        ("timeline", "pink", "Chronologie",
         "Se déplacer dans le temps, de l'année au jour.",
         ["Navigation par année, mois et jour", "Visualisation de l'activité",
          "Accès direct aux périodes souhaitées"]),
    ]

    def _features(self) -> QWidget:
        outer, col = self._section("features", "alt", "Fonctionnalités", "Tout ce qu'il faut pour explorer vos "
                                   "archives.", "Les fonctionnalités ci-dessous sont toutes disponibles dans cette "
                                   "version de Telegramor.")
        grid = ResponsiveGrid(300, 3)
        for ic, color, title, desc, items in self.FEATURES:
            c = card()
            c.setProperty("feature", title)
            cv = QVBoxLayout(c)
            cv.setContentsMargins(22, 22, 22, 22)
            cv.setSpacing(10)
            head = QHBoxLayout()
            head.setSpacing(12)
            head.addWidget(icon_tile(ic, tone(color)))
            head.addWidget(label(title, obj="LandingCardTitle"), 1)
            cv.addLayout(head)
            cv.addWidget(label(desc, obj="LandingBody"))
            cv.addSpacing(2)
            for it in items:
                cv.addWidget(bullet(it, tone(color)))
            cv.addStretch(1)
            grid.add(c)
        col.addWidget(grid)
        # Autres outils réels, pour information
        more = QFrame(objectName="LandingNote")
        mh = QVBoxLayout(more)
        mh.setContentsMargins(20, 16, 20, 16)
        mh.setSpacing(6)
        mh.addWidget(label("Et aussi", obj="LandingCardTitle"))
        mh.addWidget(label("Mon espace (favoris, notes privées, collections), reprise de lecture, fils de discussion, "
                           "exports HTML, PDF, Markdown et JSON, impression, diagnostic, sauvegarde et restauration, "
                           "protection par mot de passe, dossier de preuve et, en option, IA locale avec Ollama.",
                           obj="LandingBody"))
        col.addSpacing(6)
        col.addWidget(more)
        return outer

    def _search(self) -> QWidget:
        outer, col = self._section("search", "plain", "Recherche", "Retrouvez une conversation en quelques secondes.")
        row = ResponsiveRow(900, 40)
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(12)
        lv.addWidget(label("La barre de recherche, en haut de la fenêtre, interroge toutes les conversations de "
                           "toutes les archives ; Ctrl+F cherche dans la conversation ouverte.", "lead"))
        for ic, title, text in (
                ("layers", "Toute la bibliothèque", "Une seule requête pour toutes les archives importées."),
                ("chat", "Dans une conversation", "Ctrl+F, puis Entrée et Maj+Entrée pour passer d'un résultat "
                 "à l'autre."),
                ("file-text", "Expression exacte", "Entre guillemets : \"train de nuit\"."),
                ("close", "Exclusion de mots", "Un tiret devant le mot : -avion."),
                ("filters", "Filtres combinés", "Conversation, archive, expéditeur, période, type, pièce jointe…"),
                ("chevron-down", "Navigation entre les résultats", "Un clic ouvre le message, surligné ; la liste "
                 "reste affichée.")):
            item = QWidget()
            ih = QHBoxLayout(item)
            ih.setContentsMargins(0, 0, 0, 0)
            ih.setSpacing(12)
            ih.addWidget(icon_tile(ic, tone("turquoise"), 34, 17, 9), 0, Qt.AlignTop)
            tcol = QVBoxLayout()
            tcol.setSpacing(1)
            tcol.addWidget(label(title, obj="LandingItemTitle"))
            tcol.addWidget(label(text, obj="LandingBody"))
            ih.addLayout(tcol, 1)
            lv.addWidget(item)
        lv.addSpacing(4)
        tech = QFrame(objectName="LandingNote")
        th = QHBoxLayout(tech)
        th.setContentsMargins(16, 12, 16, 12)
        th.setSpacing(10)
        ic = QLabel()
        ic.setPixmap(icons.pixmap("database", design.current().accent, 18))
        th.addWidget(ic, 0, Qt.AlignTop)
        th.addWidget(label("La recherche exploite l'indexation plein texte SQLite FTS5, stockée dans la "
                           "bibliothèque locale.", obj="LandingBody"), 1)
        lv.addWidget(tech)
        lv.addStretch(1)
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(6)
        rv.addWidget(SearchIllustration(280), 1)
        cap = label("Représentation schématique, données fictives.", "caption")
        cap.setAlignment(Qt.AlignCenter)
        rv.addWidget(cap)
        row.box.addWidget(left, 1)
        row.box.addWidget(right, 1)
        col.addWidget(row)
        return outer

    def _spaces(self) -> QWidget:
        outer, col = self._section("spaces", "alt", "Trois espaces complémentaires",
                                   "Bien plus qu'un simple lecteur de conversations.")
        grid = ResponsiveGrid(280, 3)
        for kind, ic, color, title, text in (
                ("conversations", "chat", "accent", "Conversations", "Retrouver et consulter les échanges, "
                 "avec les citations, les dates et les pièces jointes."),
                ("medias", "image", "warning", "Médias", "Parcourir les photos, vidéos et documents de toute la "
                 "bibliothèque dans la galerie."),
                ("stats", "chart", "success", "Statistiques", "Comprendre l'activité et explorer les périodes, "
                 "jusqu'au jour près.")):
            c = card()
            cv = QVBoxLayout(c)
            cv.setContentsMargins(20, 20, 20, 20)
            cv.setSpacing(12)
            cv.addWidget(MiniIllustration(kind))
            head = QHBoxLayout()
            head.setSpacing(10)
            head.addWidget(icon_tile(ic, tone(color), 34, 17, 9))
            head.addWidget(label(title, obj="LandingCardTitle"), 1)
            cv.addLayout(head)
            cv.addWidget(label(text, obj="LandingBody"))
            cv.addStretch(1)
            grid.add(c)
        col.addWidget(grid)
        note = QFrame(objectName="LandingNote")
        nh = QHBoxLayout(note)
        nh.setContentsMargins(20, 16, 20, 16)
        nh.setSpacing(14)
        nh.addWidget(icon_tile("folder", tone("accent"), 40, 20, 10), 0, Qt.AlignTop)
        nv = QVBoxLayout()
        nv.setSpacing(2)
        nv.addWidget(label("Vos médias restent à leur place", obj="LandingItemTitle"))
        nv.addWidget(label("Les photos, vidéos et documents restent dans les dossiers d'export d'origine : Telegramor "
                           "ne les copie pas, il référence leur emplacement. Si une archive est déplacée, il suffit "
                           "de la localiser à nouveau.", obj="LandingBody"))
        nh.addLayout(nv, 1)
        col.addSpacing(6)
        col.addWidget(note)
        return outer

    def _privacy(self) -> QWidget:
        outer, col = self._section("privacy", "plain", "Confidentialité et fonctionnement local",
                                   "Vos données restent chez vous.")
        box = QFrame(objectName="LandingPrivacy")
        bv = QVBoxLayout(box)
        bv.setContentsMargins(28, 28, 28, 28)
        bv.setSpacing(18)
        row = ResponsiveRow(900, 32)
        grid = ResponsiveGrid(260, 2, 10)
        for ic, text in (("user", "Aucun compte à créer."),
                         ("link", "Aucune connexion à Telegram."),
                         ("cloud-off", "Aucun service cloud nécessaire."),
                         ("shield", "Aucune transmission des conversations à un serveur distant."),
                         ("monitor", "Fonctionnement local sur Debian 13."),
                         ("database", "Base de données SQLite stockée sur l'ordinateur."),
                         ("file", "Les fichiers d'export originaux ne sont jamais modifiés."),
                         ("code", "Le JavaScript contenu dans les exports HTML n'est jamais exécuté."),
                         ("check", "Le HTML est assaini avant son stockage et son affichage.")):
            item = QWidget()
            ih = QHBoxLayout(item)
            ih.setContentsMargins(0, 0, 0, 0)
            ih.setSpacing(10)
            ih.addWidget(icon_tile(ic, tone("success"), 32, 16, 9), 0, Qt.AlignTop)
            ih.addWidget(label(text, obj="LandingBullet"), 1)
            grid.add(item)
        row.box.addWidget(grid, 3)
        ill = PrivacyIllustration(220)
        ill.setToolTip("Illustration schématique")
        row.box.addWidget(ill, 2)
        bv.addWidget(row)
        bv.addWidget(label("Deux fonctions facultatives communiquent sur le réseau, et seulement si vous les "
                           "activez : la vérification des mises à jour (désactivée par défaut) interroge GitHub "
                           "sans transmettre de données personnelles, et l'IA locale passe par le serveur Ollama "
                           "que vous avez installé, normalement sur votre ordinateur.", "caption"))
        col.addWidget(box)
        return outer

    def _performance(self) -> QWidget:
        outer, col = self._section("performance", "alt", "Performances",
                                   "Une bibliothèque conçue pour de grandes archives.")
        grid = ResponsiveGrid(230, 4, allowed=(1, 2, 4))
        for ic, color, value, title, detail in (
                ("file-text", "accent", "≈ 21 s", "Analyse HTML", "100 000 messages et 100 fichiers, 8 processus"),
                ("database", "violet", "≈ 11 s", "Enregistrement et indexation", "Même jeu de 100 000 messages"),
                ("chat", "turquoise", "< 10 ms", "Ouverture d'une conversation", "Mesure documentée dans le README"),
                ("zap", "warning", "< 0,3 s", "Recherche sur 200 000 messages", "Dans les tests réalisés")):
            c = card()
            cv = QVBoxLayout(c)
            cv.setContentsMargins(20, 20, 20, 20)
            cv.setSpacing(6)
            cv.addWidget(icon_tile(ic, tone(color), 38, 19, 10))
            cv.addSpacing(6)
            v = label(value, obj="LandingStatValue", wrap=False)
            v.setStyleSheet(f"color: {tone(color)};")
            cv.addWidget(v)
            cv.addWidget(label(title, obj="LandingItemTitle"))
            cv.addWidget(label(detail, obj="LandingBody"))
            cv.addStretch(1)
            grid.add(c)
        col.addWidget(grid)
        col.addWidget(label("Mesures obtenues dans les conditions de test documentées dans le README ; elles "
                            "dépendent de l'ordinateur et des archives et ne constituent pas une garantie.",
                            "caption"))
        return outer

    def _code_block(self, command: str) -> QWidget:
        box = QFrame(objectName="LandingCode")
        h = QHBoxLayout(box)
        h.setContentsMargins(16, 12, 10, 12)
        h.setSpacing(10)
        code = label(command, obj="LandingCodeText", selectable=True)
        f = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        f.setPointSizeF(design.FONT_SIZE - 0.5)
        code.setFont(f)
        h.addWidget(code, 1)
        copy = QToolButton(toolTip="Copier la commande")
        copy.setAccessibleName("Copier la commande")
        icons.bind(copy, "copy", "muted", 16)

        def do_copy() -> None:
            QApplication.clipboard().setText(command)
            copy.setToolTip("Copié")
            icons.bind(copy, "check", "success", 16)
            QTimer.singleShot(1500, lambda: _restore())

        def _restore() -> None:
            try:
                icons.bind(copy, "copy", "muted", 16)
                copy.setToolTip("Copier la commande")
            except RuntimeError:
                pass
        copy.clicked.connect(do_copy)
        h.addWidget(copy, 0, Qt.AlignTop)
        return box

    def _install(self) -> QWidget:
        outer, col = self._section("install", "plain", "Installation et prise en main",
                                   "Simple à installer, facile à utiliser.")
        grid = ResponsiveGrid(380, 2, 16)
        deb = card()
        dv = QVBoxLayout(deb)
        dv.setContentsMargins(22, 22, 22, 22)
        dv.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(12)
        head.addWidget(icon_tile("package", tone("accent")))
        hv = QVBoxLayout()
        hv.setSpacing(0)
        hv.addWidget(label("Paquet Debian", obj="LandingCardTitle"))
        hv.addWidget(label("Installation recommandée", obj="LandingBadge"))
        head.addLayout(hv, 1)
        dv.addLayout(head)
        dv.addWidget(label("Téléchargez le fichier .deb de la dernière version, puis :", obj="LandingBody"))
        dv.addWidget(self._code_block(
            f"sudo apt install ./telegram-archive-explorer_{deb_version(self.app_version or '1.0')}_all.deb"))
        dv.addWidget(label("L'application apparaît ensuite dans le menu « Telegram Archive Explorer ».",
                           obj="LandingBody"))
        dv.addStretch(1)
        grid.add(deb)
        src = card()
        sv = QVBoxLayout(src)
        sv.setContentsMargins(22, 22, 22, 22)
        sv.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(12)
        head.addWidget(icon_tile("terminal", tone("violet")))
        head.addWidget(label("Depuis les sources", obj="LandingCardTitle"), 1)
        sv.addLayout(head)
        sv.addWidget(label("Installer les dépendances Debian, puis créer l'environnement et lancer :",
                           obj="LandingBody"))
        sv.addWidget(self._code_block("sudo apt install python3 python3-venv python3-pip python3-bs4 python3-lxml "
                                      "python3-pyside6.qtwidgets python3-pyside6.qtsvg"))
        sv.addWidget(self._code_block("./install.sh\n./run.sh"))
        sv.addStretch(1)
        grid.add(src)
        col.addWidget(grid)
        col.addSpacing(18)
        col.addWidget(label("Trois étapes pour commencer", obj="LandingCardTitle"))
        steps = ResponsiveGrid(240, 3)
        for n, title, text in (
                (1, "Exporter", "Dans Telegram Desktop, exportez vos conversations (format HTML ou JSON)."),
                (2, "Importer", "Dans Telegramor : Fichier › Importer un dossier d'export… (Ctrl+O)."),
                (3, "Explorer", "Parcourez, recherchez et consultez vos archives.")):
            c = card()
            ch = QHBoxLayout(c)
            ch.setContentsMargins(18, 18, 18, 18)
            ch.setSpacing(14)
            num = QLabel(str(n), objectName="LandingStep", alignment=Qt.AlignCenter)
            num.setFixedSize(36, 36)
            ch.addWidget(num, 0, Qt.AlignTop)
            tv = QVBoxLayout()
            tv.setSpacing(2)
            tv.addWidget(label(title, obj="LandingItemTitle"))
            tv.addWidget(label(text, obj="LandingBody"))
            ch.addLayout(tv, 1)
            steps.add(c)
        col.addWidget(steps)
        col.addSpacing(8)
        self.return_btn = QPushButton("Retourner à l'application")
        self.return_btn.setProperty("variant", "primary")
        self.return_btn.setCursor(Qt.PointingHandCursor)
        icons.bind(self.return_btn, "back", "surface", 16, "surface", "surface")
        self.return_btn.clicked.connect(self.close_requested.emit)
        col.addWidget(self.return_btn, 0, Qt.AlignLeft)
        return outer

    def _conclusion(self) -> QWidget:
        outer, col = self._section("conclusion", "gradient")
        outer.layout().setContentsMargins(32, 64, 32, 72)
        t = label("Vos conversations méritent une bibliothèque à leur hauteur.", "display")
        t.setAlignment(Qt.AlignCenter)
        col.addWidget(t)
        lead = label("Telegramor vous donne les moyens de conserver, organiser et explorer vos archives Telegram, "
                     "en toute autonomie, directement depuis votre ordinateur.", "lead")
        lead.setAlignment(Qt.AlignCenter)
        holder = QHBoxLayout()
        holder.addStretch(1)
        holder.addWidget(lead, 6)
        holder.addStretch(1)
        col.addLayout(holder)
        col.addSpacing(12)
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addStretch(1)
        self.final_btn = QPushButton("Découvrir Telegramor")
        self.final_btn.setObjectName("HeroPrimary")
        self.final_btn.setCursor(Qt.PointingHandCursor)
        self.final_btn.clicked.connect(self.close_requested.emit)
        self.github_btn = QPushButton("Voir le dépôt GitHub")
        self.github_btn.setObjectName("HeroSecondary")
        self.github_btn.setCursor(Qt.PointingHandCursor)
        self.github_btn.setToolTip(f"Ouvre {REPO_URL} dans votre navigateur (connexion Internet requise)")
        icons.bind(self.github_btn, "external", "surface", 16, "surface", "surface")
        self.github_btn.clicked.connect(self.open_repository)
        buttons.addWidget(self.final_btn)
        buttons.addWidget(self.github_btn)
        buttons.addStretch(1)
        col.addLayout(buttons)
        return outer

    # ------------------------------------------------------------ Actions
    def open_repository(self) -> None:
        QDesktopServices.openUrl(QUrl(REPO_URL))

    def section_offset(self, key: str) -> int:
        w = self.anchors[key]
        return w.mapTo(self.content, QPoint(0, 0)).y()

    def scroll_to(self, key: str, animate: bool | None = None) -> None:
        if key not in self.anchors:
            return
        sb = self.scroll.verticalScrollBar()
        target = min(sb.maximum(), max(0, self.section_offset(key)))
        self._animate_to(target, self.animations_enabled if animate is None else animate)

    def scroll_to_top(self) -> None:
        self._animate_to(0, self.animations_enabled)

    def _animate_to(self, target: int, animate: bool) -> None:
        sb = self.scroll.verticalScrollBar()
        if self._anim is not None:
            self._anim.stop()
        if not animate or abs(sb.value() - target) < 4:
            sb.setValue(target)
            return
        self._anim = QPropertyAnimation(sb, b"value", self)
        self._anim.setDuration(self.SCROLL_MS)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.setStartValue(sb.value())
        self._anim.setEndValue(target)
        self._anim.start()

    def current_section(self) -> str:
        value = self.scroll.verticalScrollBar().value()
        sb = self.scroll.verticalScrollBar()
        if sb.maximum() > 0 and value >= sb.maximum() - 2:
            return "install"
        current = "hero"
        for key, _ in SECTIONS:
            if self.section_offset(key) <= value + 80:
                current = key
        return current

    def _on_scroll(self, value: int) -> None:
        self.top_btn.setVisible(value > 320)
        key = self.current_section()
        if key in self.chips and not self.chips[key].isChecked():
            self.chips[key].setChecked(True)

    # ------------------------------------------------------------ Thème
    def retheme(self) -> None:
        """Reconstruit le contenu avec le thème courant, à la même position."""
        value = self.scroll.verticalScrollBar().value()
        self._build_content()
        self._retheme_bar()
        QTimer.singleShot(0, lambda: self.scroll.verticalScrollBar().setValue(value))

    def reset(self) -> None:
        """Ouverture : haut de page, focus sur la zone défilante (clavier)."""
        if self._anim is not None:
            self._anim.stop()
        self.scroll.verticalScrollBar().setValue(0)
        self.scroll.setFocus()

    # ------------------------------------------------------------ Mise en page
    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        wide = e.size().width() >= self.chip_box.sizeHint().width() + 560
        self.chip_box.setVisible(wide)
        self.sections_btn.setVisible(not wide)
        self.bar_title.setVisible(e.size().width() >= 720)
        self._place_top_button()

    def _place_top_button(self) -> None:
        vp = self.scroll.geometry()
        self.top_btn.move(vp.right() - self.top_btn.width() - 20, vp.bottom() - self.top_btn.height() - 20)
        self.top_btn.raise_()

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        self._place_top_button()
