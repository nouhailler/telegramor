"""Convertit app/resources/icon.svg en telegramor.ico (16 à 256 px) avec Qt.
Utilisation : python packaging/windows/make_icon.py"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

root = Path(__file__).resolve().parents[2]
app = QGuiApplication(sys.argv)
renderer = QSvgRenderer(str(root / "app" / "resources" / "icon.svg"))
img = QImage(256, 256, QImage.Format_ARGB32)
img.fill(Qt.transparent)
p = QPainter(img)
renderer.render(p)
p.end()
out = Path(__file__).with_name("telegramor.ico")
if not img.save(str(out), "ICO"):
    sys.exit("Échec de l'écriture de l'icône (greffon d'images ICO de Qt absent ?)")
print(out)
