"""Colores, medidas y hoja de estilo de la interfaz."""

import os

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPainter

from korvex.log import log


APP_BG = "#0B0B0E"; PANEL_BG = "#15151C"; PANEL_LIGHT = "#1F1F2A"
BORDER = "#2A2A35"; BORDER_HOVER = "#3E3E4E"
ACCENT = "#5E6AD2"; ACCENT_HOVER = "#707EED"; ACCENT_DIM = "rgba(94, 106, 210, 0.15)"
TEXT_MAIN = "#F1F1F4"; TEXT_MUTED = "#8B8B9E"
DANGER = "#E54D4D"; DANGER_DIM = "rgba(229, 77, 77, 0.15)"; SUCCESS = "#43B581"
STRIP_MIN_W = 110
STRIP_MAX_W = 220
STRIP_MIN_H = 280
STRIP_HEADER_H = 26
ROW_HEIGHT = 48

STYLESHEET = f"""
QWidget {{ background-color: {APP_BG}; color: {TEXT_MAIN}; font-family: "Segoe UI", "Inter", sans-serif; font-size: 10pt; }}
QScrollArea, QScrollArea > QWidget > QWidget, QWidget#FaderContainer, QLabel {{ background-color: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {BORDER_HOVER}; border-radius: 5px; min-height: 40px; }}
QScrollBar::handle:vertical:hover {{ background: {TEXT_MUTED}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {BORDER_HOVER}; border-radius: 5px; min-width: 40px; }}
QWidget#SideBarWrap {{ background-color: {APP_BG}; border-right: 1px solid {BORDER}; }}
QListWidget#SideBar {{ background-color: {APP_BG}; border: none; outline: none; }}
QListWidget#SideBar::item {{ padding: 12px 20px; margin: 4px 12px; border-radius: 8px; color: {TEXT_MUTED}; font-weight: 600; font-size: 11pt; background-color: transparent; }}
QListWidget#SideBar::item:hover {{ background-color: {PANEL_BG}; color: {TEXT_MAIN}; }}
QListWidget#SideBar::item:selected {{ background-color: {ACCENT_DIM}; color: {ACCENT}; }}
QFrame#ChannelStrip {{ background-color: {PANEL_BG}; border: 1px solid {BORDER}; border-radius: 12px; }}
QFrame#ChannelStrip:hover {{ border-color: {BORDER_HOVER}; background-color: {PANEL_LIGHT}; }}

QSlider#Fader {{ background-color: transparent; }}
QSlider#Fader::groove:vertical {{ margin: 0 8px; background-color: rgba(0, 0, 0, 0.55); border-radius: 4px; border: 1px solid rgba(255,255,255,0.06); }}
QSlider#Fader::sub-page:vertical {{ margin: 0 8px; background-color: rgba(0, 0, 0, 0.55); border-radius: 4px; }}
QSlider#Fader::add-page:vertical {{ margin: 0 8px; background-color: {ACCENT}; border-radius: 4px; }}
QSlider#Fader::handle:vertical {{ height: 14px; width: 24px; margin: 0 -9px; border-radius: 7px; background-color: #FFFFFF; border: 2px solid {ACCENT}; }}
QSlider#Fader::handle:vertical:hover {{ background-color: {TEXT_MAIN}; }}
QSlider#Fader::handle:vertical:pressed {{ background-color: {ACCENT_HOVER}; }}
QSlider#EqBand {{ background: transparent; min-width: 26px; }}
QSlider#EqBand::groove:vertical {{ width: 6px; background: rgba(0, 0, 0, 0.55); border-radius: 3px; border: 1px solid rgba(255,255,255,0.06); }}
QSlider#EqBand::handle:vertical {{ height: 12px; width: 22px; margin: 0 -9px; border-radius: 6px; background: #FFFFFF; border: 2px solid {ACCENT}; }}
QSlider#EqBand::handle:vertical:hover {{ background: {TEXT_MAIN}; }}
QSlider#EqBand::handle:vertical:pressed {{ background: {ACCENT_HOVER}; }}
QSlider#EqBand::handle:vertical:disabled {{ border-color: {BORDER_HOVER}; }}
QLabel#EqBandValue {{ color: {TEXT_MAIN}; font-size: 8.5pt; font-weight: 600; }}
QLabel#EqBandFreq {{ color: {TEXT_MAIN}; font-size: 9pt; font-weight: 700; }}
QLabel#EqBandUnit {{ color: {TEXT_MUTED}; font-size: 7.5pt; }}
QPushButton#ModeBtn {{ background-color: {PANEL_BG}; border: 1px solid {BORDER}; padding: 0 14px; border-radius: 8px; color: {TEXT_MUTED}; font-weight: 600; }}
QPushButton#ModeBtn:hover {{ background-color: {PANEL_LIGHT}; color: {TEXT_MAIN}; }}
QPushButton#ModeBtn:checked {{ background-color: {ACCENT_DIM}; border-color: {ACCENT}; color: {ACCENT}; }}
QPushButton#ModeBtn:disabled {{ color: {BORDER_HOVER}; }}
QSlider#AppFader {{ background: transparent; min-height: 18px; }}
QSlider#AppFader::groove:horizontal {{ border: none; height: 6px; background: rgba(0, 0, 0, 0.55); border-radius: 3px; }}
QSlider#AppFader::sub-page:horizontal {{ background: {ACCENT}; border-radius: 3px; }}
QSlider#AppFader::add-page:horizontal {{ background: rgba(0, 0, 0, 0.55); border-radius: 3px; }}
QSlider#AppFader::handle:horizontal {{ width: 10px; height: 10px; margin: -4px 0; border-radius: 7px; background: #FFFFFF; border: 2px solid {ACCENT}; }}
QSlider#AppFader::handle:horizontal:pressed {{ background: {ACCENT_HOVER}; }}
QSlider#AppFader::sub-page:horizontal:disabled {{ background: {BORDER_HOVER}; }}
QSlider#AppFader::handle:horizontal:disabled {{ border-color: {BORDER_HOVER}; }}
QLabel#AppVolValue {{ color: {TEXT_MUTED}; font-size: 9.5pt; font-weight: 600; }}
QPushButton#AppMuteBtn {{ background-color: {PANEL_BG}; border: 1px solid {BORDER}; font-size: 8.5pt; padding: 0; border-radius: 7px; color: {TEXT_MAIN}; }}
QPushButton#AppMuteBtn:hover {{ background-color: {PANEL_LIGHT}; border-color: {BORDER_HOVER}; }}
QPushButton#AppMuteBtn:checked {{ background-color: {DANGER_DIM}; border-color: {DANGER}; color: {DANGER}; }}
QFrame#ChannelStrip[dragging="true"] {{ border: 1px solid {ACCENT}; background-color: {PANEL_LIGHT}; }}
QLabel#DragGrip {{ color: {BORDER_HOVER}; font-size: 9pt; }}
QPushButton#EqBtn {{ background-color: {PANEL_BG}; border: 1px solid {BORDER}; font-size: 8.5pt; padding: 0; border-radius: 8px; color: {TEXT_MUTED}; font-weight: 700; }}
QPushButton#EqBtn:hover {{ background-color: {PANEL_LIGHT}; border-color: {BORDER_HOVER}; color: {TEXT_MAIN}; }}
QPushButton#EqBtn[active="true"] {{ background-color: {ACCENT_DIM}; border-color: {ACCENT}; color: {ACCENT}; }}
QLabel#UpdateBanner {{ color: {ACCENT}; font-size: 9.5pt; font-weight: 600; }}

QPushButton {{ background-color: {PANEL_LIGHT}; border: 1px solid {BORDER}; border-radius: 8px; padding: 8px 16px; color: {TEXT_MAIN}; font-weight: 600; }}
QPushButton:hover {{ background-color: {BORDER_HOVER}; }}
QPushButton:pressed {{ background-color: {ACCENT}; border-color: {ACCENT}; color: #FFF; }}
QPushButton:disabled {{ background-color: {PANEL_BG}; color: {TEXT_MUTED}; border-color: {BORDER}; }}
QPushButton#PrimaryBtn {{ background-color: {ACCENT}; border: none; color: #FFF; }}
QPushButton#PrimaryBtn:hover {{ background-color: {ACCENT_HOVER}; }}
QPushButton#PrimaryBtn:disabled {{ background-color: {BORDER}; color: {TEXT_MUTED}; }}
QPushButton#DangerBtn {{ background-color: {DANGER}; border: none; color: #FFF; }}
QPushButton#DangerBtn:hover {{ background-color: #F06060; }}
QPushButton#DangerBtn:disabled {{ background-color: {BORDER}; color: {TEXT_MUTED}; }}
QPushButton#IconBtn, QPushButton#IconBtnDanger {{ background-color: transparent; border: none; color: {TEXT_MUTED}; padding: 4px; border-radius: 6px; }}
QPushButton#IconBtn:hover {{ background-color: {PANEL_LIGHT}; color: {TEXT_MAIN}; }}
QPushButton#IconBtnDanger:hover {{ background-color: {DANGER_DIM}; color: {DANGER}; }}
QPushButton#MuteBtn {{ background-color: {PANEL_BG}; border: 1px solid {BORDER}; font-size: 11pt; padding: 6px; border-radius: 8px; color: {TEXT_MAIN}; }}
QPushButton#MuteBtn:hover {{ background-color: {PANEL_LIGHT}; border-color: {BORDER_HOVER}; }}
QPushButton#MuteBtn:checked {{ background-color: {DANGER_DIM}; border-color: {DANGER}; color: {DANGER}; }}
QPushButton#AddStripBtn {{ background-color: transparent; border: 2px dashed {BORDER}; border-radius: 12px; color: {BORDER_HOVER}; font-size: 28pt; font-weight: 300; }}
QPushButton#AddStripBtn:hover {{ border-color: {ACCENT}; color: {ACCENT}; background-color: {ACCENT_DIM}; }}

QTableWidget {{ background-color: {PANEL_BG}; border: 1px solid {BORDER}; border-radius: 12px; gridline-color: {BORDER}; outline: none; }}
QTableWidget::viewport {{ background-color: transparent; border-radius: 12px; }}
QTableWidget::item {{ padding: 4px 12px; border-bottom: 1px solid {BORDER}; }}
QHeaderView {{ background-color: transparent; }}
QHeaderView::section {{ background-color: {PANEL_BG}; color: {TEXT_MUTED}; padding: 0 12px; border: none; border-bottom: 2px solid {BORDER}; font-weight: 700; font-size: 9pt; text-transform: uppercase; border-top-left-radius: 12px; border-top-right-radius: 12px; }}

QComboBox {{ background-color: {PANEL_LIGHT}; border: 1px solid {BORDER}; border-radius: 6px; padding: 0 10px; color: {TEXT_MAIN}; min-height: 32px; font-size: 10pt; }}
QComboBox:hover {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 22px; background: transparent; }}
QComboBox::down-arrow {{ image: none; width: 0; height: 0; border-style: solid; border-width: 5px 5px 0 5px; border-color: {TEXT_MUTED} transparent transparent transparent; margin-right: 6px; }}
QComboBox QAbstractItemView {{ background-color: {PANEL_LIGHT}; border: 1px solid {BORDER}; border-radius: 0; selection-background-color: {ACCENT}; color: {TEXT_MAIN}; outline: none; padding: 4px; }}
QComboBoxPrivateContainer {{ background-color: {PANEL_LIGHT}; border: none; }}

QCheckBox {{ color: {TEXT_MAIN}; font-size: 10pt; spacing: 10px; padding: 4px; background: transparent; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid {BORDER_HOVER}; background: {PANEL_BG}; }}
QCheckBox::indicator:hover {{ border-color: {ACCENT}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}

QMenu {{ background-color: {PANEL_LIGHT}; border: 1px solid {BORDER}; border-radius: 8px; padding: 4px; color: {TEXT_MAIN}; }}
QMenu::item {{ padding: 7px 20px; border-radius: 6px; background: transparent; }}
QMenu::item:selected {{ background-color: {ACCENT}; color: #FFF; }}
QMenu::item:disabled {{ color: {TEXT_MUTED}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 4px 8px; }}
QToolButton#MoreBtn {{ background-color: {PANEL_LIGHT}; border: 1px solid {BORDER}; border-radius: 8px; padding: 6px 14px; color: {TEXT_MAIN}; font-weight: 700; }}
QToolButton#MoreBtn:hover {{ background-color: {BORDER_HOVER}; }}
QToolButton#MoreBtn::menu-indicator {{ image: none; width: 0; }}
QToolButton#MoreBtn:disabled {{ background-color: {PANEL_BG}; color: {TEXT_MUTED}; }}

QDialog {{ background-color: {APP_BG}; border: 1px solid {BORDER}; border-radius: 12px; }}
QLineEdit {{ background-color: {PANEL_BG}; border: 1px solid {BORDER}; border-radius: 8px; padding: 10px 14px; color: {TEXT_MAIN}; }}
QLineEdit:focus {{ border-color: {ACCENT}; }}
QLabel#PageTitle {{ font-size: 18pt; font-weight: 800; color: {TEXT_MAIN}; letter-spacing: -0.5px; }}
QLabel#SubTitle {{ color: {TEXT_MUTED}; font-size: 10pt; }}
QLabel#DangerWarn {{ color: {DANGER}; font-size: 10pt; font-weight: 600; }}
QLabel#SettingLabel {{ color: {TEXT_MAIN}; font-size: 11pt; font-weight: 600; }}
QLabel#SettingHint {{ color: {TEXT_MUTED}; font-size: 9.5pt; }}
"""

# Contenedor sin fondo propio (dentro de una tarjeta). OJO: una hoja sin
# selector («background: transparent;») se hereda a TODOS los descendientes,
# también a la lista que abre un desplegable o a un menú, que son ventanas
# aparte: salían sin fondo (blancas) con el texto claro encima, ilegibles.
# Aquí se les devuelve su fondo.
TRANSPARENT = ("QWidget { background: transparent; } "
               f"QComboBox QAbstractItemView, QComboBoxPrivateContainer, QMenu "
               f"{{ background-color: {PANEL_LIGHT}; }}")


def combo_arrow_stylesheet() -> str:
    """Flecha de los desplegables. El truco CSS de bordes (width:0 + bordes
    transparentes) que había no funciona en Qt: se dibujaba una barra «▬».
    Se genera un triángulo PNG del mismo color y tamaño (requiere QApplication)."""
    try:
        path = os.path.join(os.path.expanduser("~/.cache/korvex-audio-console"),
                            "combo-arrow.png")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        from PyQt6.QtGui import QPixmap, QPolygonF
        from PyQt6.QtCore import QPointF
        pm = QPixmap(40, 20); pm.fill(Qt.GlobalColor.transparent)   # 4x: nítido en HiDPI
        p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(TEXT_MUTED))
        p.drawPolygon(QPolygonF([QPointF(0, 0), QPointF(40, 0), QPointF(20, 20)]))
        p.end()
        if not pm.save(path, "PNG"): return ""
        return ("QComboBox::down-arrow { image: url(\"%s\"); width: 10px; height: 5px; "
                "border: none; margin-right: 6px; }" % path)
    except Exception as e:
        log("UI", f"flecha de desplegable: {e}")
        return ""
