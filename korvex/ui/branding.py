"""Logo e icono de la app."""

import math
import os
from typing import Optional

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap

# Logo de 512 px incluido en el paquete (el original de 5000 px está en assets/
# y pesa 100 MB: cargarlo en cada arranque era lento)
RESOURCE_LOGO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "resources", "logo.png")


def find_logo_path() -> Optional[str]:
    candidates = [
        RESOURCE_LOGO,
        "/usr/share/icons/hicolor/256x256/apps/korvex-audio-console.png",
        "/usr/share/icons/hicolor/128x128/apps/korvex-audio-console.png",
        "/usr/share/pixmaps/korvex-audio-console.png",
        os.path.expanduser("~/.local/share/icons/korvex-audio-console.png"),
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


def app_icon() -> QIcon:
    path = find_logo_path()
    if path:
        return QIcon(path)
    return QIcon()


def outlined_logo(size: int, ratio: float = 1.0) -> QPixmap:
    """El logo (K negra) con un borde blanco alrededor, para verlo sobre negro.
    El borde se hace dibujando la silueta en blanco desplazada en círculo y
    el logo encima. `ratio` = devicePixelRatio de la pantalla (nitidez HiDPI)."""
    path = find_logo_path()
    px = int(size * ratio)
    out = QPixmap(px, px)
    out.fill(Qt.GlobalColor.transparent)
    if not path:
        return out
    border = max(2, round(px * 0.022))           # ~2 % del tamaño
    inner = px - 2 * border
    logo = QPixmap(path).scaled(inner, inner, Qt.AspectRatioMode.KeepAspectRatio,
                                Qt.TransformationMode.SmoothTransformation)
    white = QPixmap(logo.size())
    white.fill(Qt.GlobalColor.transparent)
    p = QPainter(white)
    p.drawPixmap(0, 0, logo)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    p.fillRect(white.rect(), QColor("#FFFFFF"))
    p.end()
    origin = QPoint((px - logo.width()) // 2, (px - logo.height()) // 2)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    steps = 32
    for i in range(steps):
        a = 2 * math.pi * i / steps
        p.drawPixmap(origin + QPoint(round(border * math.cos(a)), round(border * math.sin(a))), white)
    p.drawPixmap(origin, logo)
    p.end()
    out.setDevicePixelRatio(ratio)
    return out
