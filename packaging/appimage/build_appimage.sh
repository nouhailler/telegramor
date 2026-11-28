#!/usr/bin/env bash
# Construit dist/Telegramor-<version>-x86_64.AppImage : application autonome, avec son propre
# Python, PySide6 et les dépendances, qui fonctionne sur la plupart des distributions récentes
# (glibc ≥ 2.28) sans rien installer.
#
# Prérequis : accès réseau (téléchargements ci-dessous), curl, file.
# Usage : ./packaging/appimage/build_appimage.sh
#
# Téléchargements (sources officielles, versions fixées) :
#   - Python portable « manylinux » de python-appimage (github.com/niess/python-appimage)
#   - appimagetool (github.com/AppImage/appimagetool)
#   - paquets PyPI : PySide6, beautifulsoup4, lxml, cryptography, numpy
set -euo pipefail
cd "$(dirname "$0")/../.."

PY_VERSION=3.12
# Le nom exact du fichier (version corrective de Python) change : il est lu dans la publication GitHub.
PY_APPIMAGE_URL=$(curl -fsSL "https://api.github.com/repos/niess/python-appimage/releases/tags/python${PY_VERSION}" \
    | grep -o "https://[^\"]*cp312-cp312-manylinux2014_x86_64.AppImage" | head -1)
[ -n "$PY_APPIMAGE_URL" ] || { echo "Python portable introuvable sur GitHub" >&2; exit 1; }
TOOL_URL="https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
VERSION=$(sed -n 's/^APP_VERSION = "\(.*\)"/\1/p' app/main_window.py)
[[ "$VERSION" == *.*.* ]] || VERSION="$VERSION.0"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
mkdir -p dist

echo "→ Python portable"
curl -fL --retry 3 -o "$WORK/python.AppImage" "$PY_APPIMAGE_URL"
chmod +x "$WORK/python.AppImage"
(cd "$WORK" && ./python.AppImage --appimage-extract >/dev/null)
APPDIR="$WORK/squashfs-root"
PY="$APPDIR/opt/python${PY_VERSION}/bin/python${PY_VERSION}"

echo "→ Dépendances Python"
"$PY" -m pip install --no-cache-dir --upgrade pip >/dev/null
"$PY" -m pip install --no-cache-dir --only-binary=:all: \
    "PySide6-Essentials>=6.6" "PySide6-Addons>=6.6" "beautifulsoup4>=4.12" "lxml>=5.0" "cryptography>=42" "numpy>=1.26"

echo "→ Code de l'application"
mkdir -p "$APPDIR/opt/telegramor"
cp -r app database importer services ui main.py "$APPDIR/opt/telegramor/"
find "$APPDIR/opt/telegramor" -name '__pycache__' -prune -exec rm -rf {} +

# Lanceur, icône, entrée de menu et métadonnées
rm -f "$APPDIR/AppRun" "$APPDIR"/*.desktop "$APPDIR"/*.png "$APPDIR"/*.svg "$APPDIR/.DirIcon"
rm -rf "$APPDIR/usr/share/metainfo"
cat > "$APPDIR/AppRun" <<APPRUN
#!/bin/sh
HERE="\$(dirname "\$(readlink -f "\$0")")"
export PYTHONDONTWRITEBYTECODE=1
exec "\$HERE/opt/python${PY_VERSION}/bin/python${PY_VERSION}" -s "\$HERE/opt/telegramor/main.py" "\$@"
APPRUN
chmod +x "$APPDIR/AppRun"
cp packaging/linux/io.github.nouhailler.Telegramor.desktop "$APPDIR/"
cp app/resources/icon.svg "$APPDIR/io.github.nouhailler.Telegramor.svg"
ln -s io.github.nouhailler.Telegramor.svg "$APPDIR/.DirIcon"
mkdir -p "$APPDIR/usr/share/metainfo"
sed "s/version=\"[0-9.]*\"/version=\"$VERSION\"/" packaging/linux/io.github.nouhailler.Telegramor.metainfo.xml \
    > "$APPDIR/usr/share/metainfo/io.github.nouhailler.Telegramor.appdata.xml"

echo "→ appimagetool"
curl -fL --retry 3 -o "$WORK/appimagetool" "$TOOL_URL"
chmod +x "$WORK/appimagetool"
OUT="dist/Telegramor-${VERSION}-x86_64.AppImage"
ARCH=x86_64 "$WORK/appimagetool" --appimage-extract-and-run "$APPDIR" "$OUT"
echo "AppImage : $OUT"
echo "Remarque : OCR (tesseract), transcription (ffmpeg, whisper) et Ollama restent des programmes à installer à part."
