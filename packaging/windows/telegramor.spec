# -*- mode: python ; coding: utf-8 -*-
# Construction Windows de Telegramor (PyInstaller, dossier autonome).
# Utilisation : packaging\windows\build_windows.ps1 (depuis la racine du dépôt).
from pathlib import Path

ROOT = Path(SPECPATH).parents[1]          # racine du dépôt

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "app" / "resources" / "icon.svg"), "app/resources")],
    # Modules chargés dynamiquement (services.dependencies, lecteur vidéo, impression)
    hiddenimports=["PySide6.QtSvg", "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
                   "PySide6.QtPrintSupport", "lxml", "lxml.etree", "cryptography"],
    excludes=["tkinter", "pytest", "numpy", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
              "PySide6.Qt3DCore", "PySide6.QtQuick3D", "PySide6.QtCharts", "PySide6.QtDataVisualization"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Telegramor",
    icon=str(Path(SPECPATH) / "telegramor.ico"),
    console=False,                         # application graphique : pas de fenêtre de console
    upx=False,                             # UPX déclenche souvent de faux positifs antivirus
)
coll = COLLECT(exe, a.binaries, a.datas, name="Telegramor", upx=False)
