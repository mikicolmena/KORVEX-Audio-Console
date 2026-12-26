#!/bin/bash
# build_deb.sh — Construye el paquete .deb de KORVEX Audio Console
set -e

PKG_NAME="korvex-audio-console"
# Siempre desde la raíz del repositorio, se llame desde donde se llame
cd "$(dirname "$(readlink -f "$0")")"

# La versión se define una sola vez, en el código (APP_VERSION de korvex/meta.py)
PKG_VERSION="$(sed -n 's/^APP_VERSION = "\(.*\)"$/\1/p' korvex/meta.py)"
if [ -z "${PKG_VERSION}" ]; then
    echo "❌ No se encontró APP_VERSION en korvex/meta.py"
    exit 1
fi
PKG_ARCH="all"
BUILD_DIR="$(pwd)/build_deb"
ROOT="${BUILD_DIR}/${PKG_NAME}_${PKG_VERSION}_${PKG_ARCH}"

echo "🔨 Construyendo ${PKG_NAME} ${PKG_VERSION}..."

# =============================================================================
# Comprobaciones previas
# =============================================================================
if [ ! -f korvexaudioconsole.py ] || [ ! -d korvex ]; then
    echo "❌ Falta korvexaudioconsole.py o la carpeta korvex/"
    exit 1
fi

# No empaquetar código que ni siquiera compila (sin dejar __pycache__)
if ! python3 - <<'PYEOF'
import ast, pathlib, sys
bad = 0
for f in [pathlib.Path("korvexaudioconsole.py"), *pathlib.Path("korvex").rglob("*.py")]:
    try: ast.parse(f.read_text(encoding="utf-8"), str(f))
    except SyntaxError as e: print(f"   {e}"); bad += 1
sys.exit(1 if bad else 0)
PYEOF
then
    echo "❌ Hay errores de sintaxis"
    exit 1
fi

# Errores evidentes (pyflakes) y pruebas antes de empaquetar. La CI ya los ha
# pasado en el paso anterior y aquí se los salta con KORVEX_SKIP_TESTS=1.
if [ "${KORVEX_SKIP_TESTS:-0}" != "1" ]; then
    if python3 -c "import pyflakes, pytest" 2>/dev/null; then
        echo "🔎 pyflakes + pytest..."
        python3 -m pyflakes korvex korvexaudioconsole.py tests || {
            echo "❌ pyflakes encontró errores"; exit 1; }
        QT_QPA_PLATFORM=offscreen python3 -B -m pytest -q -p no:cacheprovider || {
            echo "❌ Fallan las pruebas: no se empaqueta"; exit 1; }
    else
        echo "⚠️  pyflakes/pytest no están instalados: se empaqueta sin pasar las pruebas"
        echo "    (pip3 install --user pyflakes pytest)"
    fi
fi

for f in assets/KorvexLogo-256.png assets/KorvexLogo-128.png korvex/resources/logo.png; do
    if [ ! -f "$f" ]; then
        echo "❌ Falta $f"
        exit 1
    fi
done

# =============================================================================
# Limpiar
# =============================================================================
rm -rf "${BUILD_DIR}"
mkdir -p "${ROOT}"

mkdir -p "${ROOT}/DEBIAN"
mkdir -p "${ROOT}/usr/bin"
mkdir -p "${ROOT}/usr/lib/${PKG_NAME}"
mkdir -p "${ROOT}/usr/share/applications"
mkdir -p "${ROOT}/usr/share/icons/hicolor/128x128/apps"
mkdir -p "${ROOT}/usr/share/icons/hicolor/256x256/apps"
mkdir -p "${ROOT}/usr/share/icons/hicolor/512x512/apps"
mkdir -p "${ROOT}/usr/share/doc/${PKG_NAME}"

# =============================================================================
# Código Python
# =============================================================================
cp korvexaudioconsole.py "${ROOT}/usr/lib/${PKG_NAME}/korvexaudioconsole.py"
# El paquete korvex/ entero, sin cachés de Python
tar -C . --exclude='__pycache__' --exclude='*.pyc' -cf - korvex | tar -C "${ROOT}/usr/lib/${PKG_NAME}" -xf -
find "${ROOT}/usr/lib/${PKG_NAME}" -type f -exec chmod 644 {} +

# Plugin para OpenDeck (Stream Deck en Linux): se copia a OpenDeck desde
# Ajustes o con «korvex-audio-console --install-opendeck-plugin»
PLUGIN_DIR="opendeck/com.korvex.audioconsole.sdPlugin"
if [ ! -f "${PLUGIN_DIR}/manifest.json" ]; then
    echo "❌ Falta ${PLUGIN_DIR}/manifest.json"
    exit 1
fi
mkdir -p "${ROOT}/usr/lib/${PKG_NAME}/opendeck"
tar -C opendeck --exclude='__pycache__' --exclude='*.pyc' -cf - com.korvex.audioconsole.sdPlugin \
    | tar -C "${ROOT}/usr/lib/${PKG_NAME}/opendeck" -xf -
find "${ROOT}/usr/lib/${PKG_NAME}/opendeck" -type f -exec chmod 644 {} +
find "${ROOT}/usr/lib/${PKG_NAME}/opendeck" -type d -exec chmod 755 {} +
chmod 755 "${ROOT}/usr/lib/${PKG_NAME}/opendeck/com.korvex.audioconsole.sdPlugin/plugin.py"

# =============================================================================
# Launcher
# =============================================================================
cat > "${ROOT}/usr/bin/${PKG_NAME}" <<EOF
#!/bin/bash
exec python3 /usr/lib/${PKG_NAME}/korvexaudioconsole.py "\$@"
EOF
chmod 755 "${ROOT}/usr/bin/${PKG_NAME}"

# =============================================================================
# .desktop
# =============================================================================
cat > "${ROOT}/usr/share/applications/${PKG_NAME}.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=KORVEX Audio Console
GenericName=Audio Mixer
Comment=Virtual audio mixer for streaming on PipeWire/PulseAudio
Exec=${PKG_NAME}
Icon=${PKG_NAME}
Terminal=false
Categories=Audio;AudioVideo;Mixer;
Keywords=audio;mixer;streaming;pipewire;pulseaudio;
StartupNotify=true
StartupWMClass=KORVEX Audio Console
EOF
chmod 644 "${ROOT}/usr/share/applications/${PKG_NAME}.desktop"

# =============================================================================
# Iconos
# =============================================================================
cp assets/KorvexLogo-256.png "${ROOT}/usr/share/icons/hicolor/256x256/apps/${PKG_NAME}.png"
cp assets/KorvexLogo-128.png "${ROOT}/usr/share/icons/hicolor/128x128/apps/${PKG_NAME}.png"
# 512 px para pantallas HiDPI (al 200 % el de 256 se veía pixelado en el menú)
cp korvex/resources/logo.png "${ROOT}/usr/share/icons/hicolor/512x512/apps/${PKG_NAME}.png"

# =============================================================================
# Copyright
# =============================================================================
cat > "${ROOT}/usr/share/doc/${PKG_NAME}/copyright" <<'EOF'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: KORVEX Audio Console
Source: https://github.com/mikicolmena/KORVEX-Audio-Console

Files: *
Copyright: 2026 mikicolmena
License: MIT
EOF
if [ -f LICENSE ]; then
    { echo; sed 's/^$/./; s/^/ /' LICENSE; } >> "${ROOT}/usr/share/doc/${PKG_NAME}/copyright"
fi
chmod 644 "${ROOT}/usr/share/doc/${PKG_NAME}/copyright"

# =============================================================================
# DEBIAN/control
# =============================================================================
cat > "${ROOT}/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${PKG_VERSION}
Section: sound
Priority: optional
Architecture: ${PKG_ARCH}
Depends: python3 (>= 3.10),
         python3-pyqt6,
         python3-pulsectl,
         pulseaudio-utils
Recommends: pipewire-bin,
            rubberband-ladspa,
            swh-plugins,
            python3-numpy
Conflicts: korvex-streamdeck
Replaces: korvex-streamdeck
Suggests: wireplumber
Maintainer: mikicolmena <macolmena60@gmail.com>
Homepage: https://github.com/mikicolmena/KORVEX-Audio-Console
Description: Virtual audio mixer for streaming on Linux
 KORVEX Audio Console (formerly KORVEX Stream Deck) is a modern PyQt6
 audio mixer built on top of
 PipeWire/PulseAudio. It creates virtual sinks per channel, allows
 assigning applications to channels, provides independent volume
 control and mute per channel, and routes the master output to any
 physical device.
 .
 Features:
  - Virtual channels (System, Gaming, Music, ...)
  - App-to-channel assignment with persistence
  - Per-channel volume and mute, reorderable channels
  - Per-application volume, mute and peak meter
  - Real-time peak meters
  - Optional safety volume limit
  - Dual output with per-channel routing, volume and delay
  - Per-channel equalizer and automatic ducking
  - Virtual microphone with noise reduction, voice equalizer and pitch shifting
  - Global keyboard shortcuts (KDE) and one-click updates
  - Autostart at login
  - Modern Qt6-based UI
EOF
chmod 644 "${ROOT}/DEBIAN/control"

# =============================================================================
# postinst
# =============================================================================
cat > "${ROOT}/DEBIAN/postinst" <<'EOF'
#!/bin/bash
set -e

if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor 2>/dev/null || true
fi

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications 2>/dev/null || true
fi

echo ""
echo "  ✅ KORVEX Audio Console instalado."
echo "  Búscalo en el menú como 'KORVEX Audio Console' o ejecuta: korvex-audio-console"
echo ""

exit 0
EOF
chmod 755 "${ROOT}/DEBIAN/postinst"

# =============================================================================
# prerm
# =============================================================================
cat > "${ROOT}/DEBIAN/prerm" <<'EOF'
#!/bin/bash
set -e
# Cachés de Python que se hayan podido crear (si alguna vez se ejecutó como root)
find /usr/lib/korvex-audio-console -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true
exit 0
EOF
chmod 755 "${ROOT}/DEBIAN/prerm"

# =============================================================================
# Construir
# =============================================================================
# Permisos estándar de Debian: carpetas 755, iconos 644 (no heredar el umask del usuario)
find "${ROOT}" -type d -exec chmod 755 {} +
find "${ROOT}/usr/share/icons" -type f -exec chmod 644 {} +

echo "📦 Empaquetando..."
dpkg-deb --build --root-owner-group "${ROOT}"

mv "${BUILD_DIR}/${PKG_NAME}_${PKG_VERSION}_${PKG_ARCH}.deb" .

# Plugin de OpenDeck suelto (.zip), para la release: OpenDeck lo instala
# desde su tienda de plugins (y «Instalar desde archivo»). Dentro va la
# carpeta com.korvex.audioconsole.sdPlugin/, con plugin.py ejecutable.
PLUGIN_ZIP="com.korvex.audioconsole.sdPlugin.zip"
python3 - "${ROOT}/usr/lib/${PKG_NAME}/opendeck" "${PLUGIN_ZIP}" <<'PYZIP'
import os, sys, zipfile
base, out = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for root, dirs, files in os.walk(base):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(root, name)
            info = zipfile.ZipInfo(os.path.relpath(path, base), (2026, 1, 1, 0, 0, 0))
            info.external_attr = (os.stat(path).st_mode & 0o777 | 0o100000) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            with open(path, "rb") as f: z.writestr(info, f.read())
PYZIP

echo ""
echo "✅ Listo: ${PKG_NAME}_${PKG_VERSION}_${PKG_ARCH}.deb (+ ${PLUGIN_ZIP} para OpenDeck)"
ls -lh "${PKG_NAME}_${PKG_VERSION}_${PKG_ARCH}.deb"
echo ""
echo "Para instalar:"
echo "  sudo apt install ./${PKG_NAME}_${PKG_VERSION}_${PKG_ARCH}.deb"
echo ""
echo "Para desinstalar:"
echo "  sudo apt remove ${PKG_NAME}"
echo ""
