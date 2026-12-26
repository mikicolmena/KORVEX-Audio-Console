#!/usr/bin/env python3
"""Genera los iconos del plugin de OpenDeck con la paleta de KORVEX.

    QT_QPA_PLATFORM=offscreen python3 opendeck/make_icons.py

Escribe en opendeck/com.korvex.audioconsole.sdPlugin/icons/ cada icono en
tamaño normal y @2x (OpenDeck elige el @2x si existe)."""

import os, sys

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "com.korvex.audioconsole.sdPlugin", "icons")
LOGO = os.path.join(HERE, "..", "korvex", "resources", "logo.png")

APP_BG, PANEL_BG = QColor("#0B0B0E"), QColor("#15151C")
ACCENT, MUTED = QColor("#5E6AD2"), QColor("#8B8B9E")
DANGER, SUCCESS, WHITE = QColor("#E54D4D"), QColor("#43B581"), QColor("#ECECF1")


def speaker(p: QPainter, s: float, color: QColor):
    path = QPainterPath()
    path.moveTo(0.18 * s, 0.40 * s); path.lineTo(0.32 * s, 0.40 * s)
    path.lineTo(0.50 * s, 0.24 * s); path.lineTo(0.50 * s, 0.76 * s)
    path.lineTo(0.32 * s, 0.60 * s); path.lineTo(0.18 * s, 0.60 * s); path.closeSubpath()
    p.fillPath(path, color)


def waves(p: QPainter, s: float, color: QColor):
    pen = QPen(color, 0.055 * s, cap=Qt.PenCapStyle.RoundCap); p.setPen(pen)
    for r in (0.14, 0.25):
        p.drawArc(QRectF(0.50 * s - r * s, 0.5 * s - r * s, 2 * r * s, 2 * r * s), -45 * 16, 90 * 16)


def cross(p: QPainter, s: float, color: QColor):
    pen = QPen(color, 0.065 * s, cap=Qt.PenCapStyle.RoundCap); p.setPen(pen)
    p.drawLine(QPointF(0.60 * s, 0.38 * s), QPointF(0.82 * s, 0.62 * s))
    p.drawLine(QPointF(0.82 * s, 0.38 * s), QPointF(0.60 * s, 0.62 * s))


def mic(p: QPainter, s: float, color: QColor):
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
    p.drawRoundedRect(QRectF(0.40 * s, 0.18 * s, 0.20 * s, 0.38 * s), 0.10 * s, 0.10 * s)
    pen = QPen(color, 0.055 * s, cap=Qt.PenCapStyle.RoundCap); p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawArc(QRectF(0.31 * s, 0.30 * s, 0.38 * s, 0.38 * s), 200 * 16, 140 * 16)
    p.drawLine(QPointF(0.50 * s, 0.68 * s), QPointF(0.50 * s, 0.80 * s))
    p.drawLine(QPointF(0.40 * s, 0.80 * s), QPointF(0.60 * s, 0.80 * s))


def slash(p: QPainter, s: float, color: QColor):
    p.setPen(QPen(color, 0.07 * s, cap=Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(0.26 * s, 0.22 * s), QPointF(0.74 * s, 0.82 * s))


def bolt(p: QPainter, s: float, color: QColor):
    path = QPainterPath()
    for i, (x, y) in enumerate(((0.56, 0.16), (0.30, 0.54), (0.48, 0.54), (0.42, 0.84),
                                (0.70, 0.44), (0.52, 0.44), (0.56, 0.16))):
        (path.moveTo if i == 0 else path.lineTo)(x * s, y * s)
    p.fillPath(path, color)


def draw(name: str, size: int, glyph, key: bool, extra=None, color=WHITE, ring=None):
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = float(size)
    if key:
        # Tecla: fondo oscuro con borde de acento (la parte de abajo es para el texto)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(APP_BG); p.drawRect(QRectF(0, 0, s, s))
        p.setBrush(PANEL_BG)
        p.drawRoundedRect(QRectF(0.06 * s, 0.06 * s, 0.88 * s, 0.88 * s), 0.14 * s, 0.14 * s)
        if ring is not None:
            p.setPen(QPen(ring, 0.04 * s)); p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(0.08 * s, 0.08 * s, 0.84 * s, 0.84 * s), 0.13 * s, 0.13 * s)
        # El dibujo en la mitad de arriba
        p.translate(0.22 * s, 0.06 * s); p.scale(0.56, 0.56)
    glyph(p, s, color)
    if extra: extra(p, s)
    p.end()
    img.save(os.path.join(OUT, name))


def icon_set(base: str, glyph, key=False, extra=None, color=WHITE, ring=None, size=72):
    draw(f"{base}.png", size, glyph, key, extra, color, ring)
    draw(f"{base}@2x.png", size * 2, glyph, key, extra, color, ring)


def main():
    QGuiApplication(sys.argv)
    os.makedirs(OUT, exist_ok=True)
    chan = lambda p, s, c: (speaker(p, s, c), waves(p, s, c))
    chan_muted = lambda p, s, c: (speaker(p, s, c), cross(p, s, DANGER))
    mic_muted = lambda p, s, c: (mic(p, s, c), slash(p, s, DANGER))
    # Lista de acciones (pequeños, sin fondo)
    icon_set("channel", chan, size=20)
    icon_set("mic", mic, size=20)
    icon_set("command", bolt, size=20)
    # Teclas: normal / silenciado / activo
    icon_set("channel_key", chan, key=True, color=WHITE, ring=ACCENT)
    icon_set("channel_muted_key", chan_muted, key=True, color=MUTED, ring=DANGER)
    icon_set("mic_key", mic, key=True, color=WHITE, ring=ACCENT)
    icon_set("mic_muted_key", mic_muted, key=True, color=MUTED, ring=DANGER)
    icon_set("command_key", bolt, key=True, color=MUTED, ring=None)
    icon_set("command_on_key", bolt, key=True, color=WHITE, ring=SUCCESS)
    # Icono del plugin y de su categoría: el logo de KORVEX
    logo = QImage(LOGO)
    for name, sz in (("plugin", 28), ("category", 20)):
        for suffix, mul in (("", 1), ("@2x", 2)):
            logo.scaled(sz * mul, sz * mul, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation).save(
                os.path.join(OUT, f"{name}{suffix}.png"))
    print(f"Iconos en {OUT}")


if __name__ == "__main__":
    main()
