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


def headphones(p: QPainter, s: float, color: QColor):
    """Doble salida: unos auriculares y un altavoz pequeño."""
    pen = QPen(color, 0.06 * s, cap=Qt.PenCapStyle.RoundCap); p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawArc(QRectF(0.16 * s, 0.20 * s, 0.44 * s, 0.44 * s), 0, 180 * 16)
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
    p.drawRoundedRect(QRectF(0.13 * s, 0.42 * s, 0.11 * s, 0.22 * s), 0.04 * s, 0.04 * s)
    p.drawRoundedRect(QRectF(0.52 * s, 0.42 * s, 0.11 * s, 0.22 * s), 0.04 * s, 0.04 * s)
    p.drawRoundedRect(QRectF(0.66 * s, 0.48 * s, 0.20 * s, 0.30 * s), 0.04 * s, 0.04 * s)
    p.setBrush(PANEL_BG)
    p.drawEllipse(QPointF(0.76 * s, 0.66 * s), 0.055 * s, 0.055 * s)


def _tri(p: QPainter, s: float, color: QColor, x0: float, x1: float, y0=0.28, y1=0.72):
    """Triángulo hacia la derecha (x0 < x1) o la izquierda (x0 > x1)."""
    path = QPainterPath()
    path.moveTo(x0 * s, y0 * s); path.lineTo(x1 * s, (y0 + y1) / 2 * s)
    path.lineTo(x0 * s, y1 * s); path.closeSubpath()
    p.fillPath(path, color)


def play(p: QPainter, s: float, color: QColor):
    _tri(p, s, color, 0.34, 0.74, 0.24, 0.76)


def pause(p: QPainter, s: float, color: QColor):
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
    for x in (0.30, 0.56):
        p.drawRoundedRect(QRectF(x * s, 0.24 * s, 0.14 * s, 0.52 * s), 0.03 * s, 0.03 * s)


def play_pause(p: QPainter, s: float, color: QColor):
    """Lista de acciones: ▶❙❙ en pequeño."""
    _tri(p, s, color, 0.14, 0.48, 0.28, 0.72)
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
    for x in (0.58, 0.74):
        p.drawRect(QRectF(x * s, 0.28 * s, 0.10 * s, 0.44 * s))


def next_track(p: QPainter, s: float, color: QColor):
    _tri(p, s, color, 0.20, 0.48); _tri(p, s, color, 0.46, 0.74)
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
    p.drawRect(QRectF(0.74 * s, 0.28 * s, 0.07 * s, 0.44 * s))


def previous_track(p: QPainter, s: float, color: QColor):
    _tri(p, s, color, 0.80, 0.52); _tri(p, s, color, 0.54, 0.26)
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
    p.drawRect(QRectF(0.19 * s, 0.28 * s, 0.07 * s, 0.44 * s))


def note(p: QPainter, s: float, color: QColor):
    """♫ (lo que suena; la portada llega después)."""
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
    for cx in (0.34, 0.70):
        p.save(); p.translate(cx * s, 0.70 * s); p.rotate(-20)
        p.drawEllipse(QRectF(-0.12 * s, -0.085 * s, 0.24 * s, 0.17 * s)); p.restore()
    p.drawRect(QRectF(0.40 * s, 0.22 * s, 0.06 * s, 0.48 * s))
    p.drawRect(QRectF(0.76 * s, 0.14 * s, 0.06 * s, 0.48 * s))
    beam = QPainterPath()
    beam.moveTo(0.40 * s, 0.22 * s); beam.lineTo(0.82 * s, 0.14 * s)
    beam.lineTo(0.82 * s, 0.26 * s); beam.lineTo(0.40 * s, 0.34 * s); beam.closeSubpath()
    p.fillPath(beam, color)


def draw(name: str, size: int, glyph, key: bool, extra=None, color=WHITE, ring=None,
         centered=False):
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
        if centered:     # teclas que no suelen llevar texto (música)
            p.translate(0.17 * s, 0.17 * s); p.scale(0.66, 0.66)
        else:            # el dibujo en la mitad de arriba
            p.translate(0.22 * s, 0.06 * s); p.scale(0.56, 0.56)
    glyph(p, s, color)
    if extra: extra(p, s)
    p.end()
    img.save(os.path.join(OUT, name))


def dial(name: str, glyph, color, size=96):
    """Icono de la pantalla de una rueda (sin fondo: la pantalla ya es negra)."""
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    glyph(p, float(size), color); p.end()
    img.save(os.path.join(OUT, name))


def icon_set(base: str, glyph, key=False, extra=None, color=WHITE, ring=None, size=72,
             centered=False):
    draw(f"{base}.png", size, glyph, key, extra, color, ring, centered)
    draw(f"{base}@2x.png", size * 2, glyph, key, extra, color, ring, centered)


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
    icon_set("second", headphones, size=20)
    second_off = lambda p, s, c: (headphones(p, s, c), slash(p, s, DANGER))
    # Teclas: normal / silenciado / activo
    icon_set("channel_key", chan, key=True, color=WHITE, ring=ACCENT)
    icon_set("channel_muted_key", chan_muted, key=True, color=MUTED, ring=DANGER)
    icon_set("mic_key", mic, key=True, color=WHITE, ring=ACCENT)
    icon_set("mic_muted_key", mic_muted, key=True, color=MUTED, ring=DANGER)
    icon_set("second_key", headphones, key=True, color=WHITE, ring=ACCENT)
    icon_set("second_muted_key", second_off, key=True, color=MUTED, ring=DANGER)
    # Pantalla de las ruedas (el plugin elige el icono según el estado)
    dial("dial_channel.png", chan, WHITE)
    dial("dial_channel_muted.png", chan_muted, MUTED)
    dial("dial_mic.png", mic, WHITE)
    dial("dial_mic_muted.png", mic_muted, MUTED)
    dial("dial_second.png", headphones, WHITE)
    dial("dial_second_muted.png", second_off, MUTED)
    icon_set("command_key", bolt, key=True, color=MUTED, ring=None)
    icon_set("command_on_key", bolt, key=True, color=WHITE, ring=SUCCESS)
    # Música: reproducir (en pausa) / pausa (sonando), siguiente y anterior
    icon_set("playpause", play_pause, size=20)
    icon_set("next", next_track, size=20)
    icon_set("previous", previous_track, size=20)
    icon_set("play_key", play, key=True, color=WHITE, ring=None, centered=True)
    icon_set("pause_key", pause, key=True, color=WHITE, ring=ACCENT, centered=True)
    icon_set("next_key", next_track, key=True, color=WHITE, ring=None, centered=True)
    icon_set("previous_key", previous_track, key=True, color=WHITE, ring=None, centered=True)
    icon_set("nowplaying", note, size=20)
    icon_set("nowplaying_key", note, key=True, color=MUTED, ring=None, centered=True)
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
