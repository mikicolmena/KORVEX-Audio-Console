#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys, os, json, re, time, threading, subprocess, shutil, math, array, signal, html
from typing import Dict, List, Optional
from dataclasses import dataclass, field

import pulsectl
from pulsectl import PulseError

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QSlider, QPushButton, QScrollArea, QFrame, QComboBox, QStackedWidget,
    QMessageBox, QLineEdit, QDialog, QDialogButtonBox, QInputDialog,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
    QSizePolicy, QListWidget, QListWidgetItem, QCheckBox, QPlainTextEdit,
    QSystemTrayIcon, QMenu
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QObject, QThread, pyqtSlot, QSize, QUrl
from PyQt6.QtGui import QColor, QPainter, QLinearGradient, QBrush, QIcon, QDesktopServices
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

# ======================================================================
# INFORMACIÓN DE LA APP (única fuente de la versión: build_deb.sh la lee de aquí)
# ======================================================================
APP_NAME = "KORVEX Audio Console"
APP_VERSION = "1.5.4"
APP_AUTHOR = "mikicolmena"
APP_REPO_URL = "https://github.com/mikicolmena/KORVEX-Audio-Console"
APP_COPYRIGHT = f"© 2026 {APP_AUTHOR}"

# Texto de la licencia MIT (la licencia exige incluirlo con el programa)
LICENSE_TEXT = f"""MIT License

Copyright (c) 2026 {APP_AUTHOR}

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

def log(tag: str, msg: str):
    print(f"[Korvex/{tag}] {msg}", flush=True)

_logged_once: set = set()
def log_once(tag: str, msg: str):
    """Igual que log(), pero cada mensaje distinto solo se imprime una vez
    (para errores dentro del bucle de sondeo que se repetirían cada 250 ms)."""
    key = f"{tag}|{msg}"
    if key in _logged_once: return
    # Muchos mensajes llevan índices o PIDs: sin límite, el conjunto crecería
    # sin parar en una sesión de semanas en la bandeja
    if len(_logged_once) > 1000: _logged_once.clear()
    _logged_once.add(key)
    log(tag, msg)

# ======================================================================
# ESTILO
# ======================================================================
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
QComboBox QAbstractItemView {{ background-color: {PANEL_LIGHT}; border: 1px solid {BORDER}; border-radius: 6px; selection-background-color: {ACCENT}; color: {TEXT_MAIN}; outline: none; padding: 4px; }}

QCheckBox {{ color: {TEXT_MAIN}; font-size: 10pt; spacing: 10px; padding: 4px; background: transparent; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 1px solid {BORDER_HOVER}; background: {PANEL_BG}; }}
QCheckBox::indicator:hover {{ border-color: {ACCENT}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}

QDialog {{ background-color: {APP_BG}; border: 1px solid {BORDER}; border-radius: 12px; }}
QLineEdit {{ background-color: {PANEL_BG}; border: 1px solid {BORDER}; border-radius: 8px; padding: 10px 14px; color: {TEXT_MAIN}; }}
QLineEdit:focus {{ border-color: {ACCENT}; }}
QLabel#PageTitle {{ font-size: 18pt; font-weight: 800; color: {TEXT_MAIN}; letter-spacing: -0.5px; }}
QLabel#SubTitle {{ color: {TEXT_MUTED}; font-size: 10pt; }}
QLabel#DangerWarn {{ color: {DANGER}; font-size: 10pt; font-weight: 600; }}
QLabel#SettingLabel {{ color: {TEXT_MAIN}; font-size: 11pt; font-weight: 600; }}
QLabel#SettingHint {{ color: {TEXT_MUTED}; font-size: 9.5pt; }}
"""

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

_HAS_PW_METADATA = shutil.which("pw-metadata") is not None
_HAS_PACTL = shutil.which("pactl") is not None
_HAS_PW_DUMP = shutil.which("pw-dump") is not None
_HAS_PAREC = shutil.which("parec") is not None
_BIG_ENDIAN = sys.byteorder == "big"   # parec entrega s16le

# ======================================================================
# LOGO
# ======================================================================
def _find_logo_path() -> Optional[str]:
    candidates = [
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "KorvexLogo.png"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "KorvexLogo.ico"),
        "/usr/share/icons/hicolor/256x256/apps/korvex-audio-console.png",
        "/usr/share/icons/hicolor/128x128/apps/korvex-audio-console.png",
        "/usr/share/pixmaps/korvex-audio-console.png",
        os.path.expanduser("~/.local/share/icons/korvex-audio-console.png"),
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None

def _get_app_icon() -> QIcon:
    path = _find_logo_path()
    if path:
        return QIcon(path)
    return QIcon()

class _WheelGuard(QObject):
    """Evita que la rueda del ratón cambie un desplegable (o una barra de
    volumen de la tabla de apps) al pasar por encima: al hacer scroll en la
    tabla se movían apps de canal, y en Salida Maestra se cambiaba el
    dispositivo sin querer. El evento se pasa al contenedor para que el
    scroll siga funcionando."""
    def eventFilter(self, obj, event):
        if event.type() == event.Type.Wheel and (
                (isinstance(obj, QComboBox) and not obj.view().isVisible())
                or isinstance(obj, QSlider)):
            event.ignore()
            return True
        return False

_wheel_guard: Optional[_WheelGuard] = None

def no_wheel(widget):
    global _wheel_guard
    if _wheel_guard is None: _wheel_guard = _WheelGuard()
    widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    widget.installEventFilter(_wheel_guard)
    return widget

# ======================================================================
# AUTOSTART
# ======================================================================
def _autostart_path() -> str:
    return os.path.expanduser("~/.config/autostart/korvex-audio-console.desktop")

def is_autostart_enabled() -> bool:
    return os.path.exists(_autostart_path())

# Preferencias de la interfaz (hilo principal). Van aparte de config.json, que
# es del hilo de audio, para que nunca escriban los dos el mismo archivo.
UI_DEFAULTS = {"tray_on_close": False, "start_minimized": False,
               "shortcuts_enabled": False,       # atajos globales (desactivados de serie)
               "check_updates": True, "last_update_check": 0.0}

def _ui_prefs_path() -> str:
    return os.path.expanduser("~/.config/korvex-audio-console/ui.json")

def load_ui_prefs() -> dict:
    prefs = dict(UI_DEFAULTS)
    try:
        with open(_ui_prefs_path(), encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            for k, default in UI_DEFAULTS.items():
                if k not in data: continue
                try: prefs[k] = type(default)(data[k])   # bool/float según el valor por defecto
                except (TypeError, ValueError): pass
    except (OSError, ValueError):
        pass
    return prefs

def save_ui_prefs(prefs: dict):
    path = _ui_prefs_path(); tmp = path + ".tmp"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(prefs, f, indent=4)
        os.replace(tmp, path)
    except OSError as e:
        log("ERROR", f"guardar ui.json: {e}")

def enable_autostart(minimized: Optional[bool] = None) -> bool:
    if minimized is None: minimized = load_ui_prefs()["start_minimized"]
    try:
        path = _autostart_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        script = os.path.abspath(sys.argv[0])
        installed = script.startswith("/usr/lib/korvex-audio-console/") and \
            shutil.which("korvex-audio-console")
        if installed:
            exec_line = "korvex-audio-console"
        else:
            py = sys.executable or "/usr/bin/env python3"
            exec_line = f'"{py}" "{script}"'
        if minimized: exec_line += " --minimized"
        with open(path, "w") as f:
            f.write(f"""[Desktop Entry]
Type=Application
Name=KORVEX Audio Console
Comment=Audio mixer for streaming
Exec={exec_line}
Icon=korvex-audio-console
Terminal=false
Categories=Audio;AudioVideo;
X-GNOME-Autostart-enabled=true
StartupNotify=false
""")
        return True
    except Exception as e:
        log("ERROR", f"enable_autostart: {e}")
        return False

# ======================================================================
# ATAJOS DE TECLADO GLOBALES (KDE)
# ======================================================================
class GlobalShortcuts(QObject):
    """Atajos globales a través de kglobalaccel, el servicio de atajos de KDE
    (funciona también en Wayland). Las acciones se registran SIN teclas: cada
    uno elige las suyas en Preferencias del sistema → Atajos → KORVEX Audio
    Console, que además avisa si chocan con otro atajo."""
    triggered = pyqtSignal(str)          # id de la acción ("mute:korvex_ch_gaming"…)

    SERVICE = "org.kde.kglobalaccel"
    COMPONENT = "korvex-audio-console"
    # Flags de KGlobalAccel::setShortcut
    SET_PRESENT, IS_DEFAULT = 2, 8

    def __init__(self, parent=None):
        super().__init__(parent)
        self._actions: Dict[str, str] = {}
        self._path = ""
        try:
            from PyQt6 import QtDBus
            self._dbus = QtDBus
            self._bus = QtDBus.QDBusConnection.sessionBus()
        except Exception as e:
            log("SHORTCUTS", f"QtDBus no disponible: {e}")
            self._dbus = None; self._bus = None

    def available(self) -> bool:
        try:
            return bool(self._bus is not None and self._bus.isConnected() and
                        self._bus.interface().isServiceRegistered(self.SERVICE).value())
        except Exception:
            return False

    def _call(self, method: str, *args):
        msg = self._dbus.QDBusMessage.createMethodCall(
            self.SERVICE, "/kglobalaccel", "org.kde.KGlobalAccel", method)
        msg.setArguments(list(args))
        reply = self._bus.call(msg, self._dbus.QDBus.CallMode.Block, 2000)
        if reply.type() == self._dbus.QDBusMessage.MessageType.ErrorMessage:
            raise RuntimeError(reply.errorMessage())
        return reply.arguments()

    # Una lista de Python viajaría como "av"; kglobalaccel exige "as" / "ai"
    def _int_array(self):
        from PyQt6.QtCore import QMetaType
        a = self._dbus.QDBusArgument()
        a.beginArray(QMetaType.Type.Int.value); a.endArray()   # sin teclas por defecto
        return a

    @staticmethod
    def _uint(n: int):
        from PyQt6.QtCore import QVariant, QMetaType
        v = QVariant(n); v.convert(QMetaType(QMetaType.Type.UInt.value))
        return v

    def _ids(self, aid: str, friendly: str):
        from PyQt6.QtCore import QMetaType
        a = self._dbus.QDBusArgument()
        a.beginArray(QMetaType.Type.QString.value)
        for x in (self.COMPONENT, aid, APP_NAME, friendly):
            a.add(x, QMetaType.Type.QString.value)
        a.endArray()
        return a

    def sync(self, actions: Dict[str, str]):
        """Deja registradas exactamente estas acciones (id -> nombre visible)."""
        if not self.available(): return False
        try:
            for aid, friendly in actions.items():
                if self._actions.get(aid) == friendly: continue
                ids = self._ids(aid, friendly)
                self._call("doRegister", ids)
                # Sin tecla por defecto; con SET_PRESENT se cargan (y activan) las
                # que el usuario haya elegido en Preferencias del sistema.
                self._call("setShortcut", ids, self._int_array(), self._uint(self.IS_DEFAULT))
                self._call("setShortcut", ids, self._int_array(), self._uint(self.SET_PRESENT))
                self._actions[aid] = friendly
            for aid in [a for a in self._actions if a not in actions]:
                # Canal borrado: su atajo desaparece también de Preferencias
                self._call("unregister", self.COMPONENT, aid)
                self._actions.pop(aid, None)
            if not self._path:
                res = self._call("getComponent", self.COMPONENT)
                p = res[0] if res else ""
                self._path = p.path() if hasattr(p, "path") else str(p or "")
                if self._path:
                    self._bus.connect(self.SERVICE, self._path, "org.kde.kglobalaccel.Component",
                                      "globalShortcutPressed", self._on_pressed)
            return True
        except Exception as e:
            log_once("SHORTCUTS", f"kglobalaccel: {e}")
            return False

    def deactivate(self):
        """Suelta las teclas (al desactivar los atajos o al salir); lo que
        el usuario eligió se queda guardado en KDE para la próxima vez."""
        if not self._actions or not self.available():
            self._actions.clear(); return
        try:
            for aid, friendly in self._actions.items():
                self._call("setInactive", self._ids(aid, friendly))
            if self._path:
                self._bus.disconnect(self.SERVICE, self._path, "org.kde.kglobalaccel.Component",
                                     "globalShortcutPressed", self._on_pressed)
        except Exception as e:
            log_once("SHORTCUTS", f"setInactive: {e}")
        self._actions.clear(); self._path = ""

    @pyqtSlot(str, str, "qlonglong")
    def _on_pressed(self, component, action, _timestamp):
        if component == self.COMPONENT and action in self._actions:
            self.triggered.emit(action)

    @staticmethod
    def open_settings():
        """Abre la página de atajos de KDE (Plasma 6 y 5)."""
        for cmd in (["systemsettings", "kcm_keys"], ["kcmshell6", "kcm_keys"],
                    ["kcmshell5", "kcm_keys"]):
            if shutil.which(cmd[0]):
                try:
                    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     start_new_session=True)
                    return True
                except OSError:
                    continue
        return False

# ======================================================================
# ACTUALIZACIONES (GitHub Releases)
# ======================================================================
def version_tuple(v: str) -> tuple:
    nums = re.findall(r"\d+", (v or "").split("-")[0])
    return tuple(int(n) for n in nums[:4]) or (0,)

def is_installed_package() -> bool:
    """True si corre desde el .deb instalado (solo entonces se puede
    actualizar desde la app; desde el código fuente se abre la web)."""
    return os.path.abspath(sys.argv[0]).startswith("/usr/lib/korvex-audio-console/") \
        and os.path.isfile("/usr/bin/korvex-audio-console")

class UpdateChecker(QObject):
    """Consulta la última release en GitHub y descarga/instala su .deb.
    Todo asíncrono (QNetworkAccessManager / QProcess): la interfaz no se
    bloquea y el audio sigue funcionando mientras tanto."""
    checked = pyqtSignal(dict)        # {} = al día; {"error": …}; o datos de la versión nueva
    progress = pyqtSignal(str)        # texto de estado durante la descarga/instalación
    install_finished = pyqtSignal(bool, str)

    API_URL = "https://api.github.com/repos/mikicolmena/KORVEX-Audio-Console/releases/latest"
    PKG = "korvex-audio-console"

    def __init__(self, parent=None):
        super().__init__(parent)
        from PyQt6.QtNetwork import QNetworkAccessManager
        self._nam = QNetworkAccessManager(self)
        # Búsqueda y descarga van por separado: antes compartían variable y, si
        # coincidían, la búsqueda procesaba la descarga a medias
        self._check_reply = None
        self._dl_reply = None
        self._proc = None
        self.latest: dict = {}

    def busy(self) -> bool:
        """Descargando o instalando."""
        return self._dl_reply is not None or self._proc is not None

    def _request(self, url: str):
        from PyQt6.QtNetwork import QNetworkRequest
        req = QNetworkRequest(QUrl(url))
        req.setRawHeader(b"User-Agent", f"KORVEX-Audio-Console/{APP_VERSION}".encode())
        req.setRawHeader(b"Accept", b"application/vnd.github+json")
        req.setTransferTimeout(20000)
        return req

    def check(self):
        if self._check_reply is not None: return
        self._check_reply = self._nam.get(self._request(self.API_URL))
        self._check_reply.finished.connect(self._on_checked)

    def _on_checked(self):
        reply, self._check_reply = self._check_reply, None
        if reply is None: return
        reply.deleteLater()
        from PyQt6.QtNetwork import QNetworkReply
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self.checked.emit({"error": reply.errorString()}); return
        try:
            data = json.loads(bytes(reply.readAll()).decode("utf-8"))
            tag = str(data.get("tag_name", ""))
            deb = next((a for a in data.get("assets", [])
                        if str(a.get("name", "")).endswith("_all.deb")
                        and str(a.get("name", "")).startswith(self.PKG + "_")), None)
            info = {"version": tag.lstrip("vV"), "page": data.get("html_url", APP_REPO_URL),
                    "notes": str(data.get("body") or ""), "title": str(data.get("name") or tag)}
            if deb:
                info["deb_url"] = deb.get("browser_download_url", "")
                info["deb_name"] = deb.get("name", "")
                dg = str(deb.get("digest") or "")
                info["sha256"] = dg.split(":", 1)[1].lower() if dg.startswith("sha256:") else ""
            if version_tuple(info["version"]) > version_tuple(APP_VERSION):
                if not self.busy(): self.latest = info   # no cambiar lo que se instala
                self.checked.emit(info)
            else:
                if not self.busy(): self.latest = {}
                self.checked.emit({})
        except Exception as e:
            self.checked.emit({"error": f"respuesta no válida: {e}"})

    # ---------------- Descarga + instalación ----------------
    def install(self):
        if self.busy(): return
        info = self.latest
        if not info.get("deb_url"):
            self.install_finished.emit(False, "Esta versión no tiene paquete .deb"); return
        if not re.fullmatch(r"[\w.+-]+\.deb", info.get("deb_name", "")):
            self.install_finished.emit(False, "Nombre de paquete no válido"); return
        self.progress.emit("Descargando…")
        self._dl_reply = self._nam.get(self._request(info["deb_url"]))
        self._dl_reply.downloadProgress.connect(self._on_dl_progress)
        self._dl_reply.finished.connect(self._on_downloaded)

    def _on_dl_progress(self, got, total):
        if total > 0: self.progress.emit(f"Descargando… {int(got * 100 / total)} %")

    def _on_downloaded(self):
        reply, self._dl_reply = self._dl_reply, None
        if reply is None: return
        reply.deleteLater()
        from PyQt6.QtNetwork import QNetworkReply
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self.install_finished.emit(False, f"No se pudo descargar: {reply.errorString()}"); return
        data = bytes(reply.readAll())
        info = self.latest
        import hashlib
        digest = hashlib.sha256(data).hexdigest()
        if info.get("sha256") and digest != info["sha256"]:
            self.install_finished.emit(False, "El archivo descargado no coincide con el "
                                              "publicado (suma SHA-256). No se instala."); return
        folder = os.path.expanduser("~/.cache/korvex-audio-console/updates")
        path = os.path.join(folder, info["deb_name"])
        try:
            os.makedirs(folder, exist_ok=True)
            with open(path, "wb") as f: f.write(data)
        except OSError as e:
            self.install_finished.emit(False, f"No se pudo guardar: {e}"); return
        # Que sea de verdad nuestro paquete y la versión anunciada
        try:
            out = subprocess.run(["dpkg-deb", "-f", path, "Package", "Version"],
                                 capture_output=True, text=True, timeout=10).stdout
            fields = dict(l.split(": ", 1) for l in out.splitlines() if ": " in l)
        except Exception:
            fields = {}
        if fields.get("Package") != self.PKG or fields.get("Version") != info["version"]:
            self.install_finished.emit(False, "El paquete descargado no es válido."); return
        self._install_deb(path)

    def _install_deb(self, path: str):
        from PyQt6.QtCore import QProcess
        if not shutil.which("pkexec"):
            self.install_finished.emit(False, "Falta pkexec (polkit) para pedir permisos."); return
        self.progress.emit("Instalando… (introduce tu contraseña)")
        self._proc = QProcess(self)
        self._proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._proc.finished.connect(self._on_installed)
        # apt resuelve las dependencias nuevas (p. ej. plugins de audio)
        self._proc.start("pkexec", ["apt-get", "install", "-y", path])

    def _on_installed(self, code, _status):
        out = bytes(self._proc.readAll()).decode(errors="replace") if self._proc else ""
        self._proc = None
        if code == 0:
            self.install_finished.emit(True, "Actualización instalada")
        elif code in (126, 127):
            self.install_finished.emit(False, "Instalación cancelada (no se dio permiso).")
        else:
            last = "\n".join(out.strip().splitlines()[-4:])
            self.install_finished.emit(False, f"apt terminó con error {code}.\n{last}")

# ======================================================================
# MIGRACIÓN DESDE "KORVEX Stream Deck" (nombre anterior de la app)
# ======================================================================
LEGACY_ID = "korvex-streamdeck"

def migrate_legacy_install():
    """Copia la config del nombre antiguo y rehace su autostart. La carpeta
    antigua se deja intacta (copiar, no mover) por si hay que volver atrás."""
    old_cfg = os.path.expanduser(f"~/.config/{LEGACY_ID}")
    new_cfg = os.path.expanduser("~/.config/korvex-audio-console")
    if os.path.isdir(old_cfg) and not os.path.exists(new_cfg):
        try:
            shutil.copytree(old_cfg, new_cfg)
            log("MIGRATE", f"Config copiada de {old_cfg}")
        except Exception as e:
            log("ERROR", f"migrar config: {e}")
    old_auto = os.path.expanduser(f"~/.config/autostart/{LEGACY_ID}.desktop")
    if os.path.exists(old_auto):
        if enable_autostart():
            try:
                os.remove(old_auto)
                log("MIGRATE", "Autostart migrado al nuevo nombre")
            except Exception as e:
                log("ERROR", f"borrar autostart antiguo: {e}")

def disable_autostart() -> bool:
    try:
        path = _autostart_path()
        if os.path.exists(path): os.remove(path)
        return True
    except Exception as e:
        log("ERROR", f"disable_autostart: {e}")
        return False

# ======================================================================
# DATACLASSES
# ======================================================================
@dataclass
class ChannelInfo:
    sink_name: str; name: str; sink_index: int
    volume: int = 100; mute: bool = False; peak: float = 0.0; is_system: bool = False
    route: str = "both"     # con segunda salida: "both", "main" o "second"
    eq: list = field(default_factory=lambda: [0.0, 0.0, 0.0])   # graves, medios, agudos (dB)

@dataclass
class ProcessInfo:
    """Una aplicación en la tabla. Si abre varios flujos de audio (los juegos
    suelen abrir 2-5), se agrupan aquí y `index` es el del flujo principal."""
    index: int; name: str; binary: str; icon_name: str
    current_channel_sink_name: str; volume: int = 100; mute: bool = False
    app_key: str = ""; icon_path: str = ""
    stream_count: int = 1; mixed_channels: bool = False
    icon_hints: tuple = ()   # otros nombres con los que buscar su icono (exe de Wine, app-id…)

@dataclass
class AppState:
    channels: Dict[str, ChannelInfo] = field(default_factory=dict)
    channel_order: List[str] = field(default_factory=list)   # orden elegido (System primero)
    volume_cap: int = 0                  # tope de volumen de seguridad (0 = sin tope)
    second_output: dict = field(default_factory=dict)   # ver AudioWorker._second_cfg
    main_delay_ms: int = 0
    delay_supported: bool = False        # retardo solo con PipeWire (pw-loopback)
    sources: List[Dict[str, str]] = field(default_factory=list)   # micros físicos
    mic: dict = field(default_factory=dict)          # ver AudioWorker._mic_cfg
    ducking: dict = field(default_factory=dict)      # ver AudioWorker._duck_cfg
    fx_supported: bool = False                       # filtros (EQ/micro) disponibles
    pitch_supported: bool = False                    # plugin rubberband instalado
    processes: List[ProcessInfo] = field(default_factory=list)
    physical_sinks: List[Dict[str, str]] = field(default_factory=list)
    current_output_sink: str = ""        # salida que suena AHORA
    preferred_output_sink: str = ""      # la elegida por el usuario (puede no estar conectada)
    preferred_output_desc: str = ""
    system_channel_sink_name: str = ""
    assignments: Dict[str, str] = field(default_factory=dict)

# ======================================================================
# UTILIDADES
# ======================================================================
def slugify(text: str) -> str:
    # Solo ASCII: PulseAudio clásico no acepta "korvex_ch_música" como nombre de
    # sink ("Música" -> "musica"). Los canales ya creados guardan su sink_name.
    import unicodedata
    text = unicodedata.normalize("NFKD", text.strip().lower())
    text = text.encode("ascii", "ignore").decode("ascii")
    text = re.sub(r'[^\w\s-]', '', text, flags=re.ASCII)
    return re.sub(r'[-\s]+', '_', text)[:40] or "canal"

def sanitize_channel_name(name: str) -> str:
    """Hace seguro un nombre visible para los argumentos de módulo de Pulse/PipeWire.
    Las comillas y barras invertidas rompen `device.description='...'`, así que se
    sustituyen por sus equivalentes tipográficos (se ven casi igual)."""
    name = (name or "").strip()
    name = name.replace("\\", "/").replace("'", "\u2019").replace('"', "\u201d")
    return re.sub(r"\s+", " ", name)[:60]

def generate_sink_name(base_name: str) -> str:
    return f"korvex_ch_{slugify(base_name)}"

def parse_module_args(args_str: str) -> Dict[str, str]:
    res = {}
    for m in re.finditer(r'(\w+)\s*=\s*("([^"]*)"|(\S+))', args_str or ""):
        k = m.group(1)
        v = m.group(3) if m.group(3) is not None else m.group(4)
        res[k] = v.strip('"')
    return res

def _is_index_error(exc: Exception) -> bool:
    s = str(exc)
    return s.isdigit() or "No such" in s or "does not exist" in s

def pretty_app_name(binary: str, fallback: str = "") -> str:
    src = (binary or fallback or "").strip()
    if not src: return "Desconocido"
    for prefix in ("com.", "org.", "io.", "net."):
        if src.startswith(prefix):
            parts = src.split(".")
            if len(parts) >= 2:
                src = parts[-1]
                break
    src = src.replace("-", " ").replace("_", " ").strip()
    return src.title()

# ======================================================================
# IDENTIFICACIÓN DE APPS (Steam / Proton / Wine)
# ======================================================================
# Binarios que no dicen qué app hay detrás: con Proton/Wine TODOS los juegos se
# ven como "wine64-preloader"; con Python/Java pasa lo mismo.
GENERIC_BINARIES = {
    "wine64-preloader", "wine-preloader", "wine", "wine64", "wineserver",
    "proton", "pressure-vessel-wrap", "bwrap",
    "python", "python3", "java", "mono", "node", "electron", "box64", "box86",
}

def is_generic_binary(binary: str) -> bool:
    b = (binary or "").lower()
    return b in GENERIC_BINARIES or re.fullmatch(r"python3\.\d+", b) is not None

@dataclass
class AppIdentity:
    key: str             # clave estable: agrupa flujos y guarda la asignación
    name: str            # nombre visible
    binary: str          # binario real (clave de versiones anteriores)
    icon_path: str = ""  # icono en disco (p. ej. el de Steam), si existe
    steam_appid: str = ""
    aliases: tuple = ()  # claves antiguas con las que pudo guardarse la asignación
    icon_hints: tuple = ()   # nombres extra para buscar el icono (p. ej. "Battle.net.exe")

# Nombres que ponen los motores/librerías de audio en vez del del juego
GENERIC_STREAM_NAMES = {
    "unreal engine", "unrealengine", "ue4", "ue5", "unreal", "fmod", "fmod studio",
    "unity", "unityplayer", "openal soft", "openal", "sdl application", "sdl",
    "wwise", "xaudio2", "audio stream", "wine", "wine64-preloader", "game",
}

def windows_to_unix_path(path: str, prefix: str = "") -> str:
    """Ruta de Wine (Z:\\home\\… o C:\\…) a ruta de Linux."""
    p = (path or "").strip().strip('"')
    if p.startswith("\\\\?\\"): p = p[4:]
    if len(p) > 2 and p[1] == ":" and p[0].isalpha():
        drive, rest = p[0].lower(), p[2:].replace("\\", "/")
        if drive == "z": return os.path.normpath(rest)
        if prefix: return os.path.normpath(os.path.join(prefix, f"drive_{drive}", rest.lstrip("/")))
        return ""
    return os.path.normpath(p) if p.startswith("/") else ""

class EpicLibrary:
    """Juegos de la Epic Games Store instalados en Linux, se lancen desde el
    launcher oficial de Linux, Heroic, Legendary o el Epic de Windows dentro de
    un prefijo de Wine (Lutris, Bottles…). Con Proton todos suenan como
    «wine64-preloader»/«Unreal Engine»: el juego se reconoce por la carpeta
    donde está su .exe."""
    EGL_DIR = "~/.local/share/com.epicgames.eglv2"
    LEGENDARY_DIRS = ("~/.config/legendary",
                      "~/.config/heroic/legendaryConfig/legendary",
                      "~/.var/app/com.heroicgameslauncher.hgl/config/heroic/legendaryConfig/legendary")
    ICON_TYPES = ("AndroidIcon", "Thumbnail", "DieselGameBoxLogo", "DieselStoreFrontTall",
                  "DieselGameBoxTall", "DieselGameBox", "OfferImageTall")

    def __init__(self):
        self._games: List[dict] = []
        self._loaded_at = 0.0
        self._prefix_games: Dict[str, tuple] = {}     # prefijo de Wine -> (cuándo, juegos)
        self._downloading: set = set()

    @staticmethod
    def _read_json(path: str):
        try:
            with open(path, encoding="utf-8") as f: return json.load(f)
        except (OSError, ValueError):
            return None

    @classmethod
    def _icon_url(cls, key_images) -> str:
        imgs = {k.get("type"): k.get("url", "") for k in (key_images or []) if isinstance(k, dict)}
        for t in cls.ICON_TYPES:
            if imgs.get(t): return imgs[t]
        return ""

    def _load(self) -> List[dict]:
        games: List[dict] = []
        # 1) Launcher oficial de Linux
        base = os.path.expanduser(self.EGL_DIR)
        catalog = (self._read_json(os.path.join(base, "cache/prod/catalog-cache.json")) or {}).get("items", {})
        installs: Dict[str, dict] = {}
        try:
            with open(os.path.join(base, "installations.jsonl"), encoding="utf-8") as f:
                for line in f:
                    try: e = json.loads(line)
                    except ValueError: continue
                    iid = e.get("installationId")
                    if not iid: continue
                    if e.get("deleted"): installs.pop(iid, None)
                    elif e.get("dir"): installs[iid] = e
        except OSError:
            pass
        for e in installs.values():
            item = (catalog.get(e.get("itemId", "")) or {}).get("item") or {}
            title = item.get("title") or e.get("artifactId") or os.path.basename(e["dir"])
            games.append({"id": e.get("itemId") or e.get("artifactId") or title,
                          "title": title, "dir": e["dir"],
                          "icon_url": self._icon_url(item.get("keyImages"))})
        games += self._load_other_launchers()
        # 2) Heroic / Legendary
        for d in self.LEGENDARY_DIRS:
            d = os.path.expanduser(d)
            inst = self._read_json(os.path.join(d, "installed.json"))
            if not isinstance(inst, dict): continue
            for app, e in inst.items():
                if not isinstance(e, dict) or not e.get("install_path"): continue
                meta = (self._read_json(os.path.join(d, "metadata", f"{app}.json")) or {}).get("metadata") or {}
                games.append({"id": app, "title": e.get("title") or meta.get("title") or app,
                              "dir": e["install_path"], "icon_url": self._icon_url(meta.get("keyImages"))})
        return games

    HEROIC_DIRS = ("~/.config/heroic", "~/.var/app/com.heroicgameslauncher.hgl/config/heroic")
    LUTRIS_DIRS = ("~/.local/share/lutris", "~/.var/app/net.lutris.Lutris/data/lutris")

    def _load_other_launchers(self) -> List[dict]:
        """GOG y juegos añadidos a mano en Heroic, y la biblioteca de Lutris."""
        games: List[dict] = []
        for d in self.HEROIC_DIRS:
            d = os.path.expanduser(d)
            # GOG: instalados + títulos/portadas de la caché de la tienda
            inst = self._read_json(os.path.join(d, "gog_store", "installed.json")) or {}
            inst = inst.get("installed", inst) if isinstance(inst, dict) else inst
            lib = self._read_json(os.path.join(d, "store_cache", "gog_library.json")) or {}
            lib = lib.get("games", []) if isinstance(lib, dict) else lib
            info = {str(g.get("app_name")): g for g in lib if isinstance(g, dict)}
            for e in inst if isinstance(inst, list) else []:
                if not isinstance(e, dict) or not e.get("install_path"): continue
                g = info.get(str(e.get("appName")), {})
                games.append({"store": "gog", "id": str(e.get("appName")),
                              "title": g.get("title") or os.path.basename(e["install_path"]),
                              "dir": e["install_path"],
                              "icon_url": g.get("art_square") or g.get("art_cover") or ""})
            # Juegos añadidos a mano (sideload)
            side = self._read_json(os.path.join(d, "sideload_apps", "library.json")) or {}
            for g in side.get("games", []) if isinstance(side, dict) else []:
                folder = g.get("folder_name") or os.path.dirname(
                    (g.get("install") or {}).get("executable", "") or "")
                if g.get("title") and folder:
                    games.append({"store": "heroic", "id": str(g.get("app_name") or g["title"]),
                                  "title": g["title"], "dir": folder,
                                  "icon_url": g.get("art_square") or ""})
        for d in self.LUTRIS_DIRS:
            d = os.path.expanduser(d)
            db = os.path.join(d, "pga.db")
            if not os.path.isfile(db): continue
            try:
                import sqlite3
                con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=1)
                rows = con.execute("SELECT name, slug, directory FROM games "
                                   "WHERE installed = 1 AND directory != ''").fetchall()
                con.close()
            except Exception as e:
                log_once("GAMES", f"Lutris: {e}"); rows = []
            for name, slug, directory in rows:
                icon = ""
                for c in (os.path.join(d, "icons", f"{slug}.png"),
                          os.path.expanduser(f"~/.local/share/icons/hicolor/128x128/apps/lutris_{slug}.png"),
                          os.path.join(d, "coverart", f"{slug}.jpg")):
                    if os.path.isfile(c): icon = c; break
                games.append({"store": "lutris", "id": slug, "title": name,
                              "dir": directory, "icon_url": "", "icon_file": icon})
        return games

    def _prefix_manifests(self, prefix: str) -> List[dict]:
        """Epic de Windows instalado dentro del prefijo de Wine del juego."""
        cached = self._prefix_games.get(prefix)
        if cached and time.time() - cached[0] < 60: return cached[1]
        games = []
        mdir = os.path.join(prefix, "drive_c/ProgramData/Epic/EpicGamesLauncher/Data/Manifests")
        try: files = [f for f in os.listdir(mdir) if f.endswith(".item")]
        except OSError: files = []
        for fn in files:
            e = self._read_json(os.path.join(mdir, fn)) or {}
            loc = windows_to_unix_path(e.get("InstallLocation", ""), prefix)
            if loc and e.get("DisplayName"):
                games.append({"id": e.get("CatalogItemId") or e.get("AppName") or e["DisplayName"],
                              "title": e["DisplayName"], "dir": loc, "icon_url": ""})
        self._prefix_games[prefix] = (time.time(), games)
        return games

    def games(self) -> List[dict]:
        if time.time() - self._loaded_at > 60:      # juegos instalados con la app abierta
            self._loaded_at = time.time()
            try: self._games = self._load()
            except Exception as e:
                log_once("EPIC", f"biblioteca: {e}"); self._games = []
        return self._games

    def match(self, exe_paths: List[str], prefix: str = "") -> Optional[dict]:
        """El juego cuya carpeta contiene alguno de esos ejecutables."""
        games = self.games() + (self._prefix_manifests(prefix) if prefix else [])
        best, best_len = None, 0
        for path in exe_paths:
            lp = path.lower().rstrip("/") + "/"
            for g in games:
                d = os.path.normpath(g["dir"]).lower().rstrip("/") + "/"
                if lp.startswith(d) and len(d) > best_len:
                    best, best_len = g, len(d)
        return best

    def icon_path(self, game: dict) -> str:
        """Icono del juego (descargado una vez de la tienda y guardado en caché)."""
        if game.get("icon_file"): return game["icon_file"]
        url = game.get("icon_url", "")
        if not url: return ""
        safe = re.sub(r"[^\w-]", "_", str(game["id"]))[:80]
        path = os.path.join(os.path.expanduser("~/.cache/korvex-audio-console/icons"),
                            f"{game.get('store', 'epic')}_{safe}")
        for ext in (".png", ".jpg", ".webp"):
            if os.path.isfile(path + ext): return path + ext
        from urllib.parse import urlparse
        host = urlparse(url).hostname or ""
        allowed = ("epicgames.com", "gog-statics.com", "gog.com")
        if urlparse(url).scheme == "https" and any(host == a or host.endswith("." + a) for a in allowed) \
                and safe not in self._downloading:
            self._downloading.add(safe)
            threading.Thread(target=self._download, args=(url, path), daemon=True).start()
        return ""

    @staticmethod
    def _download(url: str, path: str):
        try:
            import urllib.request
            if "epicgames.com" in url:     # la CDN de Epic redimensiona: no bajar el original
                url += ("&" if "?" in url else "?") + "w=128&h=128&resize=1"
            req = urllib.request.Request(url,
                                         headers={"User-Agent": f"KORVEX-Audio-Console/{APP_VERSION}"})
            with urllib.request.urlopen(req, timeout=15) as r:
                data = r.read(2_000_000)
            if data[:4] == b"\x89PNG": ext = ".png"
            elif data[:3] == b"\xff\xd8\xff": ext = ".jpg"
            elif data[:4] == b"RIFF" and data[8:12] == b"WEBP": ext = ".webp"
            else: return                       # no es una imagen: no se guarda
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".tmp", "wb") as f: f.write(data)
            os.replace(path + ".tmp", path + ext)
        except Exception as e:
            log_once("EPIC", f"icono: {e}")

class AppResolver:
    """Averigua qué aplicación hay detrás de cada flujo de audio.
    Para juegos de Steam (nativos o Proton) lee SteamAppId del entorno del
    proceso y saca el nombre oficial y el icono de la biblioteca de Steam."""

    STEAM_ENV_KEYS = (b"SteamAppId", b"STEAM_COMPAT_APP_ID", b"SteamGameId")
    _HASH_ICON = re.compile(r"^[0-9a-f]{40}\.jpg$")

    def __init__(self):
        self._pid_appid: Dict[int, str] = {}
        self._pid_label: Dict[int, str] = {}
        self._pid_epic: Dict[int, Optional[dict]] = {}
        self._pid_exe: Dict[int, tuple] = {}
        self._epic = EpicLibrary()
        self._steam_info: Dict[str, tuple] = {}
        self._steam_roots = self._find_steam_roots()
        self._library_dirs: Optional[List[str]] = None
        self._libraries_at = 0.0
        self._steam_miss_at: Dict[str, float] = {}

    @staticmethod
    def _find_steam_roots() -> List[str]:
        cands = ["~/.local/share/Steam", "~/.steam/steam", "~/.steam/root",
                 "~/.var/app/com.valvesoftware.Steam/data/Steam",
                 "~/.var/app/com.valvesoftware.Steam/.local/share/Steam",
                 "~/snap/steam/common/.local/share/Steam"]
        roots, seen = [], set()
        for c in cands:
            path = os.path.expanduser(c)
            if not os.path.isdir(path): continue
            rp = os.path.realpath(path)
            if rp not in seen:
                seen.add(rp); roots.append(rp)
        return roots

    @staticmethod
    def _read_library_paths(root: str) -> List[str]:
        try:
            with open(os.path.join(root, "steamapps", "libraryfolders.vdf"),
                      encoding="utf-8", errors="replace") as f:
                txt = f.read()
        except OSError:
            return []
        return [m.replace("\\\\", "\\") for m in re.findall(r'"path"\s+"([^"]+)"', txt)]

    def _libraries(self, refresh: bool = False) -> List[str]:
        if refresh or self._library_dirs is None:
            self._libraries_at = time.time()
            libs, seen = [], set()
            for root in self._steam_roots:
                for path in [root] + self._read_library_paths(root):
                    rp = os.path.realpath(path)
                    if rp not in seen and os.path.isdir(os.path.join(rp, "steamapps")):
                        seen.add(rp); libs.append(rp)
            self._library_dirs = libs
        return self._library_dirs

    def _steam_appid_of_pid(self, pid: int) -> str:
        try:
            with open(f"/proc/{pid}/environ", "rb") as f:
                env = f.read().split(b"\0")
        except OSError:
            # Con anticheat no se puede leer: probar con el proceso padre
            penv = self._readable_environ(pid)
            env = [f"{k}={v}".encode() for k, v in penv.items()]
        found = {}
        for item in env:
            k, _, v = item.partition(b"=")
            if k in self.STEAM_ENV_KEYS: found[k] = v.decode(errors="replace")
        for k in self.STEAM_ENV_KEYS:
            v = found.get(k, "")
            if v.isdigit() and v != "0": return v
        return ""

    def steam_info(self, appid: str) -> tuple:
        """(nombre, ruta_icono) del juego; nombre vacío si no está instalado."""
        cached = self._steam_info.get(appid)
        if cached is not None:
            # Lo encontrado se guarda para siempre; "no encontrado" se reintenta al minuto
            if cached[0] or time.time() - self._steam_miss_at.get(appid, 0) < 60:
                return cached
        name = self._manifest_name(appid, self._libraries())
        if not name and time.time() - self._libraries_at > 60:
            # ¿Biblioteca de Steam añadida con la app abierta? Se relee (máx. 1/min)
            name = self._manifest_name(appid, self._libraries(refresh=True))
        info = (name, self._steam_icon(appid) if name else "")
        self._steam_info[appid] = info
        if not name: self._steam_miss_at[appid] = time.time()
        return info

    @staticmethod
    def _manifest_name(appid: str, libraries: List[str]) -> str:
        name = ""
        for lib in libraries:
            mf = os.path.join(lib, "steamapps", f"appmanifest_{appid}.acf")
            try:
                with open(mf, encoding="utf-8", errors="replace") as f: txt = f.read()
            except OSError:
                continue
            m = re.search(r'"name"\s+"([^"]*)"', txt)
            if m and m.group(1).strip():
                name = m.group(1).strip(); break
        return name

    def _steam_icon(self, appid: str) -> str:
        # 1) El que instala Steam al crear accesos directos (buena resolución)
        for base in ("~/.local/share/icons/hicolor", "/usr/share/icons/hicolor"):
            for size in ("256x256", "128x128", "96x96", "64x64", "48x48", "32x32"):
                path = os.path.expanduser(f"{base}/{size}/apps/steam_icon_{appid}.png")
                if os.path.isfile(path): return path
        # 2) El icono de la caché de la biblioteca (32x32, nombre = hash)
        for root in self._steam_roots:
            cache = os.path.join(root, "appcache", "librarycache")
            old_style = os.path.join(cache, f"{appid}_icon.jpg")
            if os.path.isfile(old_style): return old_style
            try:
                for fn in sorted(os.listdir(os.path.join(cache, appid))):
                    if self._HASH_ICON.match(fn):
                        return os.path.join(cache, appid, fn)
            except OSError:
                pass
        return ""

    @staticmethod
    def _pid_matches(pid: int, binary: str) -> bool:
        """El PID lo declara la propia app; si viene de otro espacio de PIDs
        (flatpak, contenedores) podría señalar a otro proceso. Se valida que
        el ejecutable de ese PID sea el mismo binario que dice el flujo."""
        try:
            exe = os.path.basename(os.readlink(f"/proc/{pid}/exe"))
        except PermissionError:
            # Juegos con anticheat (EAC): el proceso no deja leer su ejecutable,
            # pero sí su línea de comandos (y es de nuestro usuario)
            try:
                if os.stat(f"/proc/{pid}").st_uid != os.getuid(): return False
                with open(f"/proc/{pid}/cmdline", "rb") as f:
                    arg0 = f.read().split(b"\0")[0].decode(errors="replace").lower()
            except OSError:
                return False
            b = (binary or "").lower()
            if "wine" in b or "preloader" in b or "proton" in b:
                return arg0.endswith(".exe") or "wine" in arg0
            return not b or re.split(r"[\\/]", arg0)[-1].startswith(b)
        except OSError:
            return False
        exe = exe.removesuffix(" (deleted)").lower()
        b = (binary or "").lower()
        return not b or exe == b or exe.startswith(b) or b.startswith(exe)

    def resolve(self, si) -> AppIdentity:
        p = si.proplist
        binary = (p.get("application.process.binary", "") or
                  p.get("application.name", "") or si.name or "")
        app_name = (p.get("application.name", "") or "").strip()
        # Nota: pipewire.sec.pid NO sirve aquí: en clientes de pipewire-pulse es
        # el PID del propio servidor pipewire-pulse, igual para todas las apps.
        declared = p.get("application.process.id", "")
        pid = int(declared) if declared.isdigit() else None
        if pid is not None:
            if pid not in self._pid_appid:
                self._pid_appid[pid] = (self._steam_appid_of_pid(pid)
                                        if self._pid_matches(pid, binary) else "")
            appid = self._pid_appid[pid]
            if appid:
                sname, icon = self.steam_info(appid)
                if sname:
                    return AppIdentity(f"steam:{appid}", sname, binary, icon, appid)
        if is_generic_binary(binary):
            label = app_name or (p.get("node.name", "") or "").strip() or binary
            if pid is not None:
                # Juegos de la Epic Games Store (launcher oficial, Heroic, Legendary…)
                if pid not in self._pid_epic:
                    self._pid_epic[pid] = (self._epic_game_of_pid(pid)
                                           if self._pid_matches(pid, binary) else None)
                game = self._pid_epic[pid]
                if game:
                    return AppIdentity(f"{game.get('store', 'epic')}:{game['id']}", game["title"],
                                       binary, self._epic.icon_path(game), aliases=(f"app:{label}",))
            generic_label = (label.lower() == binary.lower() or is_generic_binary(label)
                             or label.lower().strip() in GENERIC_STREAM_NAMES
                             or label.lower().replace(" ", "") in
                             ("wine64preloader", "winepreloader", "wine"))
            hints = self._exe_hints(pid, binary) if pid is not None else ()
            if generic_label and pid is not None:
                if pid not in self._pid_label:
                    self._pid_label[pid] = (self._label_from_cmdline(pid, binary)
                                            if self._pid_matches(pid, binary) else "")
                if self._pid_label[pid]:
                    old = label
                    label = self._pid_label[pid]
                    return AppIdentity(f"app:{label}", label, binary, aliases=(f"app:{old}",),
                                       icon_hints=hints)
            if label.lower() == binary.lower():
                label = pretty_app_name(binary)
            return AppIdentity(f"app:{label}", label, binary, icon_hints=hints)
        return AppIdentity(binary, pretty_app_name(binary, si.name), binary)

    _EXE_SUFFIX = re.compile(r"(?i)([-_ ](win(64|32)[-_]shipping|shipping|x64|x86|win64|win32|dx1[12]|vk|launcher|eac|eos))+$")
    _EXE_CLIENT = re.compile(r"(?<=[a-z])Client$")

    @classmethod
    def _label_from_cmdline(cls, pid: int, binary: str) -> str:
        """Nombre legible a partir de la línea de comandos: el .exe en Wine/
        Proton fuera de Steam (Heroic, Lutris, Bottles…), el script en Python
        y el .jar en Java. "" si no hay nada mejor que el binario."""
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                args = [a.decode(errors="replace") for a in f.read().split(b"\0") if a]
        except OSError:
            return ""
        b = (binary or "").lower()
        cand = ""
        if "wine" in b or "proton" in b or "preloader" in b:
            exes = [a for a in args if a.lower().endswith(".exe")]
            if exes:
                cand = re.split(r"[\\/]", exes[-1])[-1][:-4]
                cand = cls._EXE_SUFFIX.sub("", cand)
                cand = cls._EXE_CLIENT.sub("", cand)    # "FortniteClient" -> "Fortnite"
                # "ReadyOrNot" -> "Ready Or Not", "elden_ring" -> "elden ring"
                cand = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", cand.replace("_", " "))
        elif b.startswith("python"):
            it = iter(args[1:])
            for a in it:
                if a == "-c": break                       # código suelto: sin nombre
                if a == "-m":
                    cand = next(it, "").rsplit(".", 1)[-1]; break
                if a.startswith("-"): continue
                cand = os.path.basename(a).removesuffix(".py"); break
        elif b == "java" and "-jar" in args:
            i = args.index("-jar")
            if i + 1 < len(args): cand = os.path.basename(args[i + 1]).removesuffix(".jar")
        cand = cand.strip()
        if not cand or is_generic_binary(cand) or cand.lower() in ("explorer", "start"):
            return ""
        if not ("wine" in b or "proton" in b or "preloader" in b):
            cand = pretty_app_name(cand)
        return cand

    def prune(self, live_pids: set):
        for pid in list(self._pid_appid):
            if pid not in live_pids: del self._pid_appid[pid]
        for pid in list(self._pid_label):
            if pid not in live_pids: del self._pid_label[pid]
        for pid in list(self._pid_epic):
            if pid not in live_pids: del self._pid_epic[pid]
        for pid in list(self._pid_exe):
            if pid not in live_pids: del self._pid_exe[pid]

    def _exe_hints(self, pid: int, binary: str) -> tuple:
        """Nombre del .exe (Wine) o del script/jar: los accesos de Wine en el
        menú se reconocen por él (StartupWMClass=battle.net.exe)."""
        if pid in self._pid_exe: return self._pid_exe[pid]
        hints: tuple = ()
        if self._pid_matches(pid, binary):
            try:
                with open(f"/proc/{pid}/cmdline", "rb") as f:
                    args = [a.decode(errors="replace") for a in f.read().split(b"\0") if a]
            except OSError:
                args = []
            for a in args[:3]:
                base = re.split(r"[\\/]", a)[-1]
                if base.lower().endswith((".exe", ".jar", ".py", ".sh")):
                    hints = (base, base.rsplit(".", 1)[0]); break
        self._pid_exe[pid] = hints
        return hints

    def _epic_game_of_pid(self, pid: int) -> Optional[dict]:
        """Juego de Epic al que pertenece el proceso (por la ruta de su .exe)."""
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                args = [a.decode(errors="replace") for a in f.read().split(b"\0") if a]
        except OSError:
            return None
        env = self._readable_environ(pid)
        prefix = env.get("WINEPREFIX") or (os.path.join(env["STEAM_COMPAT_DATA_PATH"], "pfx")
                                           if env.get("STEAM_COMPAT_DATA_PATH") else "")
        paths = []
        for a in args[:4]:
            if a.lower().endswith(".exe") or "\\" in a or a.startswith("/"):
                p = windows_to_unix_path(a, prefix)
                if p: paths.append(p)
        try: paths.append(os.readlink(f"/proc/{pid}/cwd"))
        except OSError: pass
        return self._epic.match(paths, prefix) if paths else None

    @staticmethod
    def _readable_environ(pid: int) -> Dict[str, str]:
        """Entorno del proceso o, si no deja leerlo (anticheat), el del primer
        proceso padre que sí (el lanzador de Proton tiene el mismo WINEPREFIX)."""
        for _ in range(6):
            try:
                with open(f"/proc/{pid}/environ", "rb") as f:
                    return dict(x.decode(errors="replace").partition("=")[::2]
                                for x in f.read().split(b"\0") if b"=" in x)
            except OSError:
                pass
            try:
                with open(f"/proc/{pid}/status", encoding="utf-8", errors="replace") as f:
                    ppid = next((int(l.split()[1]) for l in f if l.startswith("PPid:")), 0)
            except (OSError, ValueError):
                return {}
            try:
                # (el padre puede haber terminado justo ahora)
                if ppid <= 1 or os.stat(f"/proc/{ppid}").st_uid != os.getuid(): return {}
            except OSError:
                return {}
            pid = ppid
        return {}

def pick_principal_stream(streams: list):
    """Flujo principal de una app: el que está sonando (no pausado), dentro de
    un canal del mezclador y, a igualdad, el más antiguo (índice más bajo:
    suele ser el audio principal del juego; los siguientes son voz, UI…).
    `streams` es una lista de (sink_input, canal)."""
    return min(streams, key=lambda sc: (bool(sc[0].corked), sc[1] == "unknown", sc[0].index))

# ======================================================================
# PEAK READER — variante 1 (peak lineal + release rápido)
# ======================================================================
class PeakReader(threading.Thread):
    SAMPLE_RATE = 48000
    CHANNELS = 2
    CHUNK_MS = 20
    RELEASE_TAU = 0.10
    GAIN = 1.8

    def __init__(self, sink_name: str, cache: dict, lock: threading.Lock,
                 stream_index: Optional[int] = None, device: Optional[str] = None):
        """Lee el nivel del monitor de un canal (sink_name = korvex_ch_*); con
        stream_index, el de un flujo concreto de una app; con device, el de
        esa fuente (p. ej. el micro). sink_name es la clave con la que se
        publica el nivel ("app:…", "mic", "duck:…")."""
        super().__init__(daemon=True, name=f"PeakReader-{sink_name}")
        self.sink_name = sink_name
        self.stream_index = stream_index
        self.device = device
        if stream_index is not None: self.source_arg = f"--monitor-stream={stream_index}"
        elif device: self.source_arg = f"--device={device}"
        else: self.source_arg = f"--device={sink_name}.monitor"
        self.cache = cache
        self.lock = lock
        self._stop_flag = threading.Event()
        self._proc: Optional[subprocess.Popen] = None
        self.started_at = time.time()

    def stop(self):
        self._stop_flag.set()
        if self._proc:
            try: self._proc.terminate()
            except Exception: pass

    def run(self):
        if not _HAS_PAREC: return
        try:
            self._proc = subprocess.Popen(
                ["parec",
                 self.source_arg,
                 "--format=s16le",
                 f"--rate={self.SAMPLE_RATE}",
                 f"--channels={self.CHANNELS}",
                 "--latency-msec=20",
                 "--raw"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                bufsize=-1
            )
        except Exception as e:
            log("PEAK", f"{self.sink_name}: parec: {e}")
            return

        frames = int(self.SAMPLE_RATE * self.CHUNK_MS / 1000)
        total = frames * self.CHANNELS
        nbytes = total * 2
        dt = self.CHUNK_MS / 1000.0
        a_rel = 1.0 - math.exp(-dt / self.RELEASE_TAU)
        level = 0.0

        try:
            while not self._stop_flag.is_set():
                buf = bytearray()
                while len(buf) < nbytes and not self._stop_flag.is_set():
                    piece = self._proc.stdout.read(nbytes - len(buf))
                    if not piece: raise EOFError("parec stdout cerrado")
                    buf.extend(piece)
                if len(buf) < nbytes: break

                # max/min de array van en C: ~100x menos CPU que recorrer las
                # 1920 muestras en Python (50 veces por segundo y por canal)
                samples = array.array("h")
                samples.frombytes(bytes(buf))
                if _BIG_ENDIAN: samples.byteswap()
                peak = max(max(samples), -min(samples))

                p = min(1.0, peak / 32768.0 * self.GAIN)
                if p > level: level = p
                else: level += (p - level) * a_rel

                with self.lock:
                    self.cache[self.sink_name] = level
        except EOFError:
            pass
        except Exception as e:
            if not self._stop_flag.is_set():
                log("PEAK", f"{self.sink_name}: {e}")
        finally:
            if not self._stop_flag.is_set():
                # Que el vúmetro no se quede congelado en el último nivel
                with self.lock:
                    self.cache[self.sink_name] = 0.0
            try:
                if self._proc:
                    self._proc.terminate()
                    try: self._proc.wait(timeout=0.5)
                    except Exception: pass
            except Exception: pass

# ======================================================================
# PEAK METER
# ======================================================================
class PeakMeter(QWidget):
    def __init__(self, parent=None, width=6, horizontal=False):
        super().__init__(parent)
        self._horizontal = horizontal
        if horizontal:
            self.setFixedHeight(width)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        else:
            self.setFixedWidth(width)
            self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._level = 0.0

    def set_level(self, level: float):
        new = max(0.0, min(1.0, level))
        if abs(new - self._level) > 0.002:
            self._level = new
            self.update()

    def paintEvent(self, event):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.rect(); p.fillRect(r, QColor(0, 0, 0, 120))
        if self._horizontal:
            w = int(r.width() * self._level)
            if w > 0:
                g = QLinearGradient(r.left(), 0, r.right(), 0)
                g.setColorAt(0.0, QColor(SUCCESS)); g.setColorAt(0.7, QColor("#F5C451"))
                g.setColorAt(1.0, QColor(DANGER))
                p.setBrush(QBrush(g)); p.setPen(Qt.PenStyle.NoPen)
                p.drawRoundedRect(0, 0, w, r.height(), 2, 2)
            return
        h = int(r.height() * self._level)
        if h > 0:
            g = QLinearGradient(0, r.bottom(), 0, r.top())
            g.setColorAt(0.0, QColor(SUCCESS)); g.setColorAt(0.7, QColor("#F5C451"))
            g.setColorAt(1.0, QColor(DANGER))
            p.setBrush(QBrush(g)); p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(0, r.bottom() - h, r.width(), h, 3, 3)

# ======================================================================
# ENLACE CON RETARDO (pw-loopback)
# ======================================================================
class LoopbackProcess:
    """Lleva el audio de un sink virtual (su monitor) a un dispositivo con un
    retardo fijo, para sincronizar dos salidas (los auriculares Bluetooth van
    ~150-250 ms por detrás de los de cable). module-loopback de pipewire-pulse
    no admite retardo, así que se usa pw-loopback (solo con PipeWire)."""
    PREFIX = "korvex_link_"

    def __init__(self, which: str, source_sink: str, target: str, delay_ms: int):
        self.name = f"{self.PREFIX}{which}"
        self.source_sink, self.target, self.delay_ms = source_sink, target, delay_ms
        self.proc: Optional[subprocess.Popen] = None
        self.started_at = 0.0

    def matches(self, source_sink: str, target: str, delay_ms: int) -> bool:
        return (self.source_sink, self.target, self.delay_ms) == (source_sink, target, delay_ms)

    def start(self) -> bool:
        self.started_at = time.time()
        # dont-reconnect: si el dispositivo desaparece, el enlace NO se va a la
        # salida por defecto (System), lo que haría un bucle de audio
        cap = ("{ stream.capture.sink=true node.dont-reconnect=true node.passive=true "
               f"media.name=\"{self.name}\" }}")
        play = f"{{ node.dont-reconnect=true media.name=\"{self.name}\" }}"
        try:
            self.proc = subprocess.Popen(
                ["pw-loopback", "--name", self.name,
                 "--delay", f"{self.delay_ms / 1000.0:.3f}",
                 "-C", self.source_sink, "-P", self.target,
                 "--capture-props", cap, "--playback-props", play],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True)
            return True
        except OSError as e:
            log("OUTPUT", f"pw-loopback: {e}")
            self.proc = None
            return False

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def stop(self):
        if self.proc is None: return
        try:
            self.proc.terminate()
            try: self.proc.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                self.proc.kill(); self.proc.wait(timeout=1.0)
        except Exception:
            pass
        self.proc = None

    @classmethod
    def kill_orphans(cls):
        """pw-loopback de una sesión anterior que se cerró de golpe (mismo
        usuario y misma sesión de audio)."""
        my_rt = (os.environ.get("XDG_RUNTIME_DIR") or "").encode()
        for d in os.listdir("/proc"):
            if not d.isdigit(): continue
            try:
                if os.stat(f"/proc/{d}").st_uid != os.getuid(): continue
                with open(f"/proc/{d}/cmdline", "rb") as f:
                    args = f.read().split(b"\0")
                if os.path.basename(args[0]) != b"pw-loopback": continue
                if not any(a.startswith(cls.PREFIX.encode()) for a in args): continue
                with open(f"/proc/{d}/environ", "rb") as f:
                    if b"XDG_RUNTIME_DIR=" + my_rt not in f.read().split(b"\0"): continue
                os.kill(int(d), signal.SIGTERM)
                log("CLEANUP", f"pw-loopback huérfano {d} terminado")
            except (OSError, ValueError):
                continue

# ======================================================================
# FILTROS DE PIPEWIRE (ecualizador y cambio de voz)
# ======================================================================
# Bandas del ecualizador: (nombre, filtro de PipeWire, frecuencia, Q)
EQ_BANDS = (("low", "bq_lowshelf", 120.0, 0.7),
            ("mid", "bq_peaking", 1200.0, 0.8),
            ("high", "bq_highshelf", 6000.0, 0.7))
EQ_MAX_DB = 12

def ladspa_dirs() -> List[str]:
    dirs = [d for d in (os.environ.get("LADSPA_PATH") or "").split(":") if d]
    return dirs + ["/usr/lib/ladspa", "/usr/lib/x86_64-linux-gnu/ladspa",
                   "/usr/lib64/ladspa", "/usr/local/lib/ladspa"]

_rubberband_cache = [0.0, False]
def rubberband_available() -> bool:
    """Plugin del cambio de tono (paquete rubberband-ladspa). Se vuelve a
    mirar cada 30 s, por si se instala con la app abierta."""
    if time.time() - _rubberband_cache[0] > 30:
        _rubberband_cache[:] = [time.time(), any(
            os.path.isfile(os.path.join(d, "ladspa-rubberband.so")) for d in ladspa_dirs())]
    return _rubberband_cache[1]

def eq_is_flat(eq) -> bool:
    return not eq or all(abs(float(g)) < 0.05 for g in eq)

def clean_eq(eq) -> List[float]:
    try:
        vals = [max(-EQ_MAX_DB, min(EQ_MAX_DB, round(float(g), 1))) for g in list(eq)[:3]]
    except (TypeError, ValueError):
        vals = []
    return (vals + [0.0, 0.0, 0.0])[:3]

class FilterProcess:
    """Un proceso `pipewire -c <conf>` con module-filter-chain: ecualizador
    (biquads de PipeWire) y, si se pide, cambio de tono (LADSPA rubberband).
    Los mandos se cambian en directo con pw-cli, sin cortar el audio."""
    PREFIX = "korvex_fx_"

    def __init__(self, name: str, capture_target: str, capture_is_sink: bool,
                 playback: dict, channels: int, eq, pitch: float = 0.0):
        self.name = name
        self.node_in = f"{self.PREFIX}{name}_in"
        self.capture_target, self.capture_is_sink = capture_target, capture_is_sink
        self.playback = dict(playback)
        self.playback.setdefault("node.name", f"{self.PREFIX}{name}_out")
        self.channels = channels
        self.eq = clean_eq(eq)
        self.pitch = float(pitch or 0.0)
        self.proc: Optional[subprocess.Popen] = None
        self.started_at = 0.0
        self._node_id: Optional[int] = None

    @staticmethod
    def conf_dir() -> str:
        return os.path.join(os.path.expanduser("~/.cache/korvex-audio-console"), "filters")

    def structure(self) -> tuple:
        """Lo que obliga a reiniciar el proceso si cambia (el resto va en directo)."""
        return (self.capture_target, self.capture_is_sink, tuple(sorted(self.playback.items())),
                self.channels, abs(self.pitch) >= 0.05)

    def _q(self, v) -> str:
        return '"' + str(v).replace("\\", "").replace('"', "") + '"'

    def _conf(self) -> str:
        nodes, links = [], []
        prev = None
        for (band, label, freq, q), gain in zip(EQ_BANDS, self.eq):
            nodes.append(f'{{ type = builtin name = {band} label = {label} '
                         f'control = {{ "Freq" = {freq} "Q" = {q} "Gain" = {gain} }} }}')
            if prev: links.append(f'{{ output = "{prev}:Out" input = "{band}:In" }}')
            prev = band
        if abs(self.pitch) >= 0.05:
            nodes.append('{ type = ladspa name = pitch plugin = ladspa-rubberband '
                         'label = rubberband-live-pitchshifter-mono '
                         f'control = {{ "Semitones" = {self.pitch} }} }}')
            links.append(f'{{ output = "{prev}:Out" input = "pitch:Input" }}')
        pos = "[ MONO ]" if self.channels == 1 else "[ FL FR ]"
        cap = (f'node.name = {self._q(self.node_in)} target.object = {self._q(self.capture_target)} '
               f'stream.capture.sink = {"true" if self.capture_is_sink else "false"} '
               f'node.dont-reconnect = true node.passive = true '
               f'audio.channels = {self.channels} audio.position = {pos}')
        play = " ".join(f"{k} = {self._q(v)}" for k, v in self.playback.items())
        play += f' node.dont-reconnect = true audio.channels = {self.channels} audio.position = {pos}'
        return f"""# Generado por KORVEX Audio Console: no editar
context.properties = {{ log.level = 1 }}
context.spa-libs = {{
    audio.convert.* = audioconvert/libspa-audioconvert
    support.*       = support/libspa-support
}}
context.modules = [
    {{ name = libpipewire-module-rt flags = [ ifexists nofail ] }}
    {{ name = libpipewire-module-protocol-native }}
    {{ name = libpipewire-module-client-node }}
    {{ name = libpipewire-module-adapter }}
    {{ name = libpipewire-module-filter-chain
      args = {{
        node.description = {self._q("KORVEX " + self.name)}
        media.name = {self._q("KORVEX " + self.name)}
        filter.graph = {{
          nodes = [ {" ".join(nodes)} ]
          links = [ {" ".join(links)} ]
        }}
        capture.props = {{ {cap} }}
        playback.props = {{ {play} }}
      }}
    }}
]
"""

    def start(self) -> bool:
        self.started_at = time.time(); self._node_id = None
        try:
            os.makedirs(self.conf_dir(), exist_ok=True)
            path = os.path.join(self.conf_dir(), f"{self.name}.conf")
            with open(path, "w", encoding="utf-8") as f: f.write(self._conf())
            self.proc = subprocess.Popen(["pipewire", "-c", path],
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                         start_new_session=True)
            return True
        except OSError as e:
            log("FX", f"{self.name}: {e}")
            self.proc = None
            return False

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def stop(self):
        if self.proc is None: return
        try:
            self.proc.terminate()
            try: self.proc.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                self.proc.kill(); self.proc.wait(timeout=1.0)
        except Exception:
            pass
        self.proc = None

    def _find_node(self) -> Optional[int]:
        if self._node_id is not None: return self._node_id
        try:
            out = subprocess.run(["pw-dump"], capture_output=True, text=True, timeout=3).stdout
            for o in json.loads(out or "[]"):
                if o.get("type") == "PipeWire:Interface:Node" and \
                        (o.get("info") or {}).get("props", {}).get("node.name") == self.node_in:
                    self._node_id = int(o["id"]); break
        except Exception as e:
            log_once("FX", f"pw-dump: {e}")
        return self._node_id

    def set_params(self, eq, pitch: float) -> bool:
        """Cambia los mandos en directo. False si hace falta reiniciar
        (p. ej. activar/quitar el cambio de tono)."""
        eq = clean_eq(eq); pitch = float(pitch or 0.0)
        if (abs(pitch) >= 0.05) != (abs(self.pitch) >= 0.05): return False
        nid = self._find_node()
        if nid is None: return False
        params = " ".join(f'"{band}:Gain" {g}' for (band, *_), g in zip(EQ_BANDS, eq))
        if abs(pitch) >= 0.05: params += f' "pitch:Semitones" {pitch}'
        try:
            r = subprocess.run(["pw-cli", "s", str(nid), "Props", f"{{ params = [ {params} ] }}"],
                               capture_output=True, text=True, timeout=3)
            if r.returncode != 0: return False
        except Exception:
            return False
        self.eq, self.pitch = eq, pitch
        return True

    @classmethod
    def kill_orphans(cls):
        """Filtros de una sesión anterior que se cerró de golpe."""
        conf_dir = cls.conf_dir().encode()
        my_rt = (os.environ.get("XDG_RUNTIME_DIR") or "").encode()
        for d in os.listdir("/proc"):
            if not d.isdigit(): continue
            try:
                if os.stat(f"/proc/{d}").st_uid != os.getuid(): continue
                with open(f"/proc/{d}/cmdline", "rb") as f:
                    args = f.read().split(b"\0")
                if os.path.basename(args[0]) != b"pipewire" or b"-c" not in args: continue
                if not any(a.startswith(conf_dir) for a in args): continue
                with open(f"/proc/{d}/environ", "rb") as f:
                    if b"XDG_RUNTIME_DIR=" + my_rt not in f.read().split(b"\0"): continue
                os.kill(int(d), signal.SIGTERM)
                log("CLEANUP", f"filtro huérfano {d} terminado")
            except (OSError, ValueError):
                continue

# ======================================================================
# AUDIO WORKER
# ======================================================================
class AudioWorker(QObject):
    state_updated = pyqtSignal(object)
    peaks_updated = pyqtSignal(dict)
    error_occurred = pyqtSignal(str)
    operation_finished = pyqtSignal(bool, str)
    finished = pyqtSignal()

    MASTER_SINK_NAME = "korvex_master"
    MASTER2_SINK_NAME = "korvex_master2"     # mezcla de la segunda salida
    CHANNEL_PREFIX = "korvex_ch_"
    OUR_PREFIX = "korvex_"
    ROUTES = ("both", "main", "second")
    MIC_SOURCE = "korvex_mic"                # micrófono virtual que ven Discord/OBS
    # Propiedades del flujo que traen el id de la app (= nombre de su .desktop)
    APP_ID_PROPS = ("application.id", "pipewire.access.portal.app_id",
                    "flatpak.app-id", "snap.name", "window.x11.class")
    DUCK_THRESHOLD = 0.04                    # nivel del canal que activa el ducking
    DUCK_HOLD = 0.9                          # s de silencio antes de volver a subir
    SYSTEM_CHANNEL_VISIBLE_NAME = "System"

    def __init__(self, config_path: str):
        super().__init__()
        self.config_path = config_path
        self.pulse: Optional[pulsectl.Pulse] = None
        self._running = False; self._stopping = False; self._reconnecting = False
        self._reconnect_attempts = 0
        self._reconnect_timer: Optional[QTimer] = None
        self._save_timer: Optional[QTimer] = None
        self._config_dirty = False
        self._ops_lock = threading.Lock()
        self._module_ids: Dict[str, int] = {}
        self._sink_name_to_index: Dict[str, int] = {}
        self._channel_volumes: Dict[str, int] = {}
        self._channel_mutes: Dict[str, bool] = {}
        # OJO: después de inicializar los dicts de arriba. Antes se cargaba al
        # principio y la línea anterior lo machacaba: los volúmenes y mutes
        # guardados nunca se restauraban (todo volvía al 100 % al reiniciar).
        self.config = self._load_config()
        self._move_attempts: Dict[int, tuple] = {}   # si -> (intentos, último)
        self._resolver = AppResolver()
        self._volume_checked: set = set()   # flujos ya revisados por _restore_app_volumes
        self._last_sink_set: Dict[str, float] = {}   # sink -> cuándo le pusimos vol/mute
        self._graph_ready_at = 0.0
        self._lb_extra = ""   # argumentos extra de module-loopback (ver _detect_server)
        self._output_retry_at = 0.0
        self._second_retry_at = 0.0
        self._meter_mode = "channels"   # qué vúmetros se leen (ver set_meter_mode)
        self._last_peaks: dict = {}
        self._peak_cache: Dict[str, float] = {}
        self._peak_lock = threading.Lock()
        self._peak_readers: Dict[str, PeakReader] = {}
        self._original_default_sink_name: Optional[str] = None
        self._active_output: str = ""      # dispositivo físico al que va el Master
        self._active_second: str = ""      # dispositivo de la segunda salida (si suena)
        self._links: Dict[str, LoopbackProcess] = {}   # enlaces con retardo
        self._fx: Dict[str, FilterProcess] = {}        # filtros (EQ de canales, micro)
        self._mic_set_at = 0.0
        self._mic_monitor_target = ""
        self._duck_factor = 1.0                        # 1 = sin ducking
        self._duck_last_voice = 0.0
        self._duck_timer: Optional[QTimer] = None
        self._has_pw_loopback = False
        self._has_fx = False
        self._poll_timer: Optional[QTimer] = None
        self._peak_timer: Optional[QTimer] = None
        log("INIT", f"pw-metadata={_HAS_PW_METADATA} pactl={_HAS_PACTL} "
                    f"pw-dump={_HAS_PW_DUMP} parec={_HAS_PAREC}")

    def _detect_server(self):
        """PipeWire no añade búfer en los loopbacks; PulseAudio clásico mete
        200 ms por loopback si no se le dice nada (y aquí hay dos en serie:
        canal -> Master -> salida), así que ahí se pide latencia baja."""
        try:
            name = self.pulse.server_info().server_name or ""
        except Exception:
            name = ""
        is_pw = "pipewire" in name.lower()
        self._lb_extra = "" if is_pw else " latency_msec=30"
        self._has_pw_loopback = is_pw and shutil.which("pw-loopback") is not None
        # Se mira una vez por conexión (antes, varias veces en cada sondeo)
        self._has_fx = self._has_pw_loopback and shutil.which("pipewire") is not None \
            and shutil.which("pw-cli") is not None
        log("INIT", f"Servidor de audio: {name or '?'}")

    @property
    def _meters_enabled(self) -> bool:
        return self._meter_mode != "off"

    @pyqtSlot(str)
    def set_meter_mode(self, mode: str):
        """Qué vúmetros se leen: "channels" (Mezclador), "apps" (Aplicaciones)
        u "off" (ventana oculta/minimizada u otra pestaña). Cada vúmetro es un
        parec con 50 lecturas/s: solo se leen los que se están viendo."""
        if mode not in ("channels", "apps", "mic", "off") or mode == self._meter_mode: return
        old, self._meter_mode = self._meter_mode, mode
        # Lo que deja de verse: se para y se pone a 0 (que al volver no se vea
        # el último nivel congelado). El lector del ducking sigue siempre.
        zero = {}
        for key in list(self._peak_readers):
            kind = self._reader_kind(key)
            if kind != "duck" and kind != mode:
                self._stop_peak_reader(key); zero[key] = 0.0
        if old == "channels" or mode == "off":
            zero.update({sn: 0.0 for sn in self._channel_volumes})
        self._last_peaks = {}
        if zero: self.peaks_updated.emit(zero)
        if mode == "off":
            if self._peak_timer: self._peak_timer.stop()
            return
        # (los del micro arrancan en el siguiente sondeo, en _sync_mic)
        if self._running and not self._reconnecting:
            if self._peak_timer: self._peak_timer.start()
            if mode == "channels":
                for sn in list(self._channel_volumes):
                    if self._sink_exists(sn): self._start_peak_reader(sn)
            # los de apps arrancan en el siguiente sondeo (_sync_app_meters)

    @pyqtSlot(bool)
    def set_meters_enabled(self, enabled: bool):
        """Compatibilidad: True = vúmetros del mezclador, False = ninguno."""
        self.set_meter_mode("channels" if enabled else "off")

    @staticmethod
    def _reader_kind(key: str) -> str:
        if key.startswith("app:"): return "apps"
        if key.startswith("duck:"): return "duck"
        if key == "mic": return "mic"
        return "channels"

    def _start_peak_reader(self, sink_name: str, stream_index: Optional[int] = None,
                           device: Optional[str] = None, kind: Optional[str] = None):
        if not _HAS_PAREC: return
        kind = kind or ("apps" if stream_index is not None else "channels")
        # El del ducking va siempre; el resto, solo si se está viendo
        if kind != "duck" and self._meter_mode != kind: return
        old = self._peak_readers.get(sink_name)
        if old is not None:
            if old.stream_index != stream_index or old.device != device:
                self._stop_peak_reader(sink_name)       # la app cambió de flujo principal
            elif old.is_alive():
                return
            # parec murió (p. ej. el sink se suspendió o se recreó): se relanza,
            # pero como mucho una vez cada 5 s para no entrar en bucle.
            elif time.time() - old.started_at < 5.0:
                return
            else:
                self._peak_readers.pop(sink_name, None)
        reader = PeakReader(sink_name, self._peak_cache, self._peak_lock, stream_index, device)
        reader.start()
        self._peak_readers[sink_name] = reader

    def _sync_app_meters(self, principals: Dict[str, int]):
        """Un vúmetro por app (el de su flujo principal) mientras se ve la
        pestaña Aplicaciones."""
        if self._meter_mode != "apps":
            return
        for key in [k for k in self._peak_readers if k.startswith("app:")]:
            if key[4:] not in principals: self._stop_peak_reader(key)
        for app_key, si_idx in principals.items():
            self._start_peak_reader(f"app:{app_key}", si_idx)

    def _stop_peak_reader(self, sink_name: str):
        reader = self._peak_readers.pop(sink_name, None)
        if reader: reader.stop()
        with self._peak_lock: self._peak_cache.pop(sink_name, None)

    def _stop_all_peak_readers(self):
        for sn in list(self._peak_readers.keys()):
            self._stop_peak_reader(sn)

    @pyqtSlot()
    def start(self):
        if self._running: return
        try:
            self.pulse = pulsectl.Pulse('korvex-worker')
            self._detect_server()
            self._original_default_sink_name = self.pulse.server_info().default_sink_name
            if (self._original_default_sink_name or "").startswith(("korvex_", self.CHANNEL_PREFIX)):
                self._original_default_sink_name = None   # restos de una sesión anterior
            log("START", f"Default sink: {self._original_default_sink_name}")
            self._cleanup_ghost_modules()
            self._ensure_audio_graph()
            self._running = True; self._stopping = False
            self._reconnecting = False; self._reconnect_attempts = 0
            if self._poll_timer is None:
                self._poll_timer = QTimer(self)
                self._poll_timer.setInterval(250)
                self._poll_timer.timeout.connect(self._poll_loop)
            self._poll_timer.start()
            if self._peak_timer is None:
                self._peak_timer = QTimer(self)
                self._peak_timer.setInterval(33)   # 30 fps: igual de fluido, menos CPU
                self._peak_timer.timeout.connect(self._emit_peaks)
            if self._meters_enabled: self._peak_timer.start()
            self._poll_loop()
        except Exception as e:
            log("ERROR", f"Fatal init: {e}")
            self.error_occurred.emit(f"No se pudo preparar el audio: {e}")
            # Deshacer lo que se llegara a crear y devolver la salida del
            # sistema a su sitio (stop() también emite finished)
            self.stop()

    @pyqtSlot()
    def stop(self):
        log("STOP", "Deteniendo worker...")
        self._stopping = True; self._running = False
        if self._poll_timer: self._poll_timer.stop()
        if self._peak_timer: self._peak_timer.stop()
        if self._reconnect_timer:
            self._reconnect_timer.stop()
        if self._save_timer: self._save_timer.stop()
        if self._duck_timer: self._duck_timer.stop()
        self._duck_factor = 1.0
        self._stop_all_peak_readers()
        acquired = self._ops_lock.acquire(timeout=2.0)
        if self.pulse:
            try:
                restore = self._original_default_sink_name
                if not restore or not self._sink_exists(restore):
                    restore = self._active_output
                if restore:
                    try:
                        so = self._get_sink_by_name(restore)
                        if so: self.pulse.default_set(so)
                    except Exception as e:
                        log("STOP", f"no se pudo restaurar el sink por defecto: {e}")
                real_idx = self._get_sink_index(self._original_default_sink_name or "")
                if real_idx is None:
                    phys = [s for s in self.pulse.sink_list()
                            if not s.name.startswith(self.OUR_PREFIX)]
                    if phys: real_idx = phys[0].index
                if real_idx is not None:
                    our = {self.MASTER_SINK_NAME, self.MASTER2_SINK_NAME} | {
                        k.split(':', 1)[1] for k in self._module_ids if k.startswith('sink:')}
                    pend = self.config.setdefault("app_volume_restore", {})
                    for si in self.pulse.sink_input_list():
                        if self._is_our_loopback(si): continue
                        try:
                            so = self.pulse.sink_info(si.sink)
                            if so.name not in our: continue
                            self._compensate_leaving_app(si, so.name, pend)
                            self.pulse.sink_input_move(si.index, real_idx)
                        except Exception: pass   # la app puede haberse cerrado
                    self._config_dirty = True
            except Exception as e:
                log("STOP", f"error devolviendo apps a la salida real: {e}")
            finally:
                self._stop_links()
                self._stop_fx()
                self._unload_all_tracked_modules()
                try: self.pulse.close()
                except Exception: pass
                self.pulse = None
        else:
            # Sin conexión (p. ej. cerrando a mitad de una reconexión): los
            # pw-loopback y filtros son procesos aparte y seguirían vivos
            self._stop_links()
            self._stop_fx()
        self._flush_config()
        if acquired: self._ops_lock.release()
        self.finished.emit()

    def _compensate_leaving_app(self, si, ch_sink: str, pend: dict):
        """Al cerrar KORVEX las apps pasan directas al dispositivo físico y
        perderían la atenuación de su canal (un canal al 20 % sonaría de golpe
        al 100 %). Se baja la app lo mismo que bajaba el canal y se apunta para
        deshacerlo la próxima vez que entre al mezclador."""
        if self._should_ignore_sink_input(si): return
        ch_vol = self._channel_volumes.get(ch_sink, 100)
        ch_mute = bool(self._channel_mutes.get(ch_sink, False))
        if ch_vol >= 100 and not ch_mute: return
        cur_vol = int(round(si.volume.value_flat * 100)) if si.volume else 100
        cur_mute = bool(si.mute)
        # Volúmenes de Pulse: el producto de fracciones equivale a aplicar ambos
        new_vol = int(round(cur_vol * ch_vol / 100.0))
        new_mute = cur_mute or ch_mute
        self._set_app_volume(self.pulse, si, new_vol, new_mute)
        key = self._resolver.resolve(si).key
        if key not in pend:   # varios flujos de la misma app: vale el primero
            pend[key] = {"set": new_vol, "orig": cur_vol,
                         "set_mute": new_mute, "orig_mute": cur_mute, "at": int(time.time())}

    @pyqtSlot()
    def _emit_peaks(self):
        if not self._running or self._stopping or self._reconnecting: return
        with self._peak_lock:
            snapshot = {k: v for k, v in self._peak_cache.items() if not k.startswith("duck:")}
        for sn in list(snapshot.keys()):
            if self._channel_mutes.get(sn, False) or self._channel_volumes.get(sn, 100) == 0:
                snapshot[sn] = 0.0
            else:
                snapshot[sn] = round(snapshot[sn], 3)
        # En silencio no se manda nada: antes eran 50 señales/s con todo a 0
        if snapshot == self._last_peaks: return
        self._last_peaks = snapshot
        try: self.peaks_updated.emit(snapshot)
        except Exception: pass

    def _load_module(self, name, args, key):
        if not self.pulse: return None
        try:
            mid = self.pulse.module_load(name, args)
            self._module_ids[key] = mid
            return mid
        except Exception as e:
            log_once("ERROR", f"Module {key}: {e}")
            return None

    def _unload_module(self, key):
        mid = self._module_ids.pop(key, None)
        if mid and self.pulse:
            try: self.pulse.module_unload(mid)
            except Exception as e:
                if not _is_index_error(e): log("ERROR", f"unload {key}: {e}")

    def _unload_all_tracked_modules(self):
        for k in list(self._module_ids.keys()): self._unload_module(k)

    def _cleanup_ghost_modules(self):
        if not self.pulse: return
        try: LoopbackProcess.kill_orphans()
        except Exception as e: log("CLEANUP", f"pw-loopback: {e}")
        try: FilterProcess.kill_orphans()
        except Exception as e: log("CLEANUP", f"filtros: {e}")
        self._fx.clear()
        try:
            for mod in self.pulse.module_list():
                args = parse_module_args(mod.argument or "")
                name = mod.name or ""
                ours = self.OUR_PREFIX
                is_sink = (name == "module-null-sink" and
                           args.get("sink_name", "").startswith(ours))
                is_lb = (name == "module-loopback" and (
                    (args.get("source", "").startswith(ours)
                     and args.get("source", "").endswith(".monitor")) or
                    args.get("source", "") == self.MIC_SOURCE or      # «Oírme»
                    args.get("sink", "").startswith(ours)))
                if is_sink or is_lb:
                    try: self.pulse.module_unload(mod.index)
                    except Exception as e: log("CLEANUP", f"módulo {mod.index}: {e}")
        except Exception as e:
            log("CLEANUP", f"module_list: {e}")

    def _get_sink_by_name(self, name):
        if not self.pulse: return None
        try:
            for s in self.pulse.sink_list():
                if s.name == name: return s
        except Exception as e:
            log_once("ERROR", f"sink_list: {e}")
        return None

    def _create_null_sink(self, sink_name: str, description: str):
        description = sanitize_channel_name(description)
        # Las comillas dobles exteriores hacen falta para que PipeWire no corte el
        # nombre en el primer espacio ("Mi Canal" acababa como "Mi").
        args = f"sink_name={sink_name} sink_properties=\"device.description='{description}'\""
        return self._load_module("module-null-sink", args, f"sink:{sink_name}")

    def _track_existing_sink_module(self, sink_name: str):
        try:
            for mod in self.pulse.module_list():
                if mod.name == "module-null-sink" and \
                   parse_module_args(mod.argument).get("sink_name") == sink_name:
                    self._module_ids[f"sink:{sink_name}"] = mod.index
                    return
        except Exception as e:
            log("ERROR", f"module_list ({sink_name}): {e}")

    def _migrate_truncated_assignments(self, name: str):
        """Versiones anteriores creaban el sink con el nombre cortado en el primer
        espacio, y las asignaciones se guardaban con ese nombre cortado. Se
        reasignan al nombre completo para no perder el enrutado de las apps."""
        short = name.split(" ")[0]
        if short == name: return
        if any(c.get("name") == short for c in self.config.get("channels", [])): return
        for b, c in self.config.get("assignments", {}).items():
            if c == short: self.config["assignments"][b] = name

    def _ensure_audio_graph(self):
        if not self._sink_exists(self.MASTER_SINK_NAME):
            self._create_null_sink(self.MASTER_SINK_NAME, "KORVEX Master Mix")
        else:
            self._track_existing_sink_module(self.MASTER_SINK_NAME)
        self._ensure_second_mix()
        sys_sink = f"{self.CHANNEL_PREFIX}system"
        if not self._sink_exists(sys_sink):
            self._create_null_sink(sys_sink, self.SYSTEM_CHANNEL_VISIBLE_NAME)
        else:
            self._track_existing_sink_module(sys_sink)
        for ch_cfg in self.config.get("channels", []):
            name = ch_cfg["name"]
            if name == self.SYSTEM_CHANNEL_VISIBLE_NAME: continue
            clean = sanitize_channel_name(name)
            if clean != name:
                # Nombre antiguo con comillas: se normaliza también en las asignaciones
                ch_cfg["name"] = clean
                for b, c in self.config.get("assignments", {}).items():
                    if c == name: self.config["assignments"][b] = clean
                name = clean
            self._migrate_truncated_assignments(name)
            sink_name = ch_cfg.get("sink_name", generate_sink_name(name))
            if not sink_name.startswith(self.CHANNEL_PREFIX):
                sink_name = generate_sink_name(name)
            if not self._sink_exists(sink_name):
                mid = self._create_null_sink(sink_name, name)
                if mid: ch_cfg["sink_name"] = sink_name
            else:
                self._track_existing_sink_module(sink_name)
        self._sink_name_to_index.clear()
        for sn in self._get_current_channels_raw():
            # Volumen y mute guardados -> sink (si no, tras reiniciar quedaba al 100 %)
            self._apply_channel_sink_state(sn)
        self._recreate_channel_loopbacks()
        self._update_output_routing()
        self._update_second_routing()
        try:
            so = self._get_sink_by_name(sys_sink)
            if so: self.pulse.default_set(so)
        except Exception as e:
            log("ERROR", f"default_set System: {e}")
        for sn in self._get_current_channels_raw().keys():
            self._start_peak_reader(sn)
        self._graph_ready_at = time.time()
        self._save_config()

    # ------------------------------------------------------------------
    # SALIDAS: principal y segunda (opcional)
    # Cada canal entra en el Master Mix (salida principal), en el Second Mix
    # (segunda salida) o en los dos, según su "route". Cada mezcla va a su
    # dispositivo con un loopback (o pw-loopback si lleva retardo).
    # ------------------------------------------------------------------
    def _second_cfg(self) -> dict:
        sc = self.config.get("second_output")
        sc = sc if isinstance(sc, dict) else {}
        def num(k, d, lo, hi):
            try: return max(lo, min(hi, int(sc.get(k, d))))
            except (TypeError, ValueError): return d
        return {"enabled": bool(sc.get("enabled")), "sink": str(sc.get("sink") or ""),
                "desc": str(sc.get("desc") or ""), "volume": num("volume", 100, 0, 100),
                "delay_ms": num("delay_ms", 0, 0, 1000)}

    def _second_enabled(self) -> bool:
        sc = self._second_cfg()
        return sc["enabled"] and bool(sc["sink"])

    def _main_delay(self) -> int:
        try: return max(0, min(1000, int(self.config.get("main_delay_ms", 0) or 0)))
        except (TypeError, ValueError): return 0

    def _channel_route(self, sink_name: str) -> str:
        for c in self.config.get("channels", []):
            if c.get("sink_name") == sink_name:
                r = c.get("route", "both")
                return r if r in self.ROUTES else "both"
        return "both"

    def _wanted_mixes(self, sink_name: str) -> set:
        if not self._second_enabled(): return {"master"}
        r = self._channel_route(sink_name)
        return {"master", "master2"} if r == "both" else ({"master"} if r == "main" else {"master2"})

    def _sync_channel_links(self, only: Optional[str] = None) -> bool:
        """Crea/quita los loopbacks canal -> mezcla según la ruta de cada canal.
        Devuelve False si alguno que hacía falta no se pudo crear."""
        if not self.pulse: return False
        try: existing = {s.name for s in self.pulse.sink_list()}
        except Exception: existing = set()
        ok = True
        chans = [only] if only else list(self._get_current_channels_raw().keys())
        for sn in chans:
            want = self._wanted_mixes(sn)
            eq = self._channel_eq(sn)
            use_fx = not eq_is_flat(eq) and self._fx_supported()
            for mix, mix_sink in (("master", self.MASTER_SINK_NAME),
                                  ("master2", self.MASTER2_SINK_NAME)):
                key = f"lb:{sn}->{mix}"
                if mix in want and mix_sink in existing:
                    if use_fx:
                        # Con ecualizador: el enlace es un filtro de PipeWire
                        self._unload_module(key)
                        fx = self._fx.get(key)
                        new = FilterProcess(f"{sn[len(self.CHANNEL_PREFIX):]}_{mix}", sn, True,
                                            {"target.object": mix_sink}, 2, eq)
                        if fx is None or fx.structure() != new.structure() or not fx.alive():
                            if fx: fx.stop()
                            if new.start(): self._fx[key] = new
                            else: ok = False
                        elif fx.eq != clean_eq(eq) and not fx.set_params(eq, 0):
                            fx.stop()
                            if new.start(): self._fx[key] = new
                            else: ok = False
                    else:
                        fx = self._fx.pop(key, None)
                        if fx: fx.stop()
                        if key not in self._module_ids:
                            if self._load_module("module-loopback",
                                    f"source={sn}.monitor sink={mix_sink} "
                                    f"source_dont_move=true sink_dont_move=true{self._lb_extra}",
                                    key) is None:
                                ok = False
                else:
                    if key in self._module_ids: self._unload_module(key)
                    fx = self._fx.pop(key, None)
                    if fx: fx.stop()
        return ok

    def _fx_supported(self) -> bool:
        """Los filtros (EQ, micro) necesitan PipeWire con sus herramientas."""
        return self._has_fx

    def _stop_fx(self, prefix: str = ""):
        for k in [k for k in self._fx if k.startswith(prefix)]:
            self._fx.pop(k).stop()

    def _channel_eq(self, sink_name: str) -> List[float]:
        for c in self.config.get("channels", []):
            if c.get("sink_name") == sink_name:
                return clean_eq(c.get("eq"))
        return [0.0, 0.0, 0.0]

    def _recreate_channel_loopbacks(self):
        if not self.pulse: return
        for k in [k for k in self._module_ids
                  if k.startswith("lb:") and (k.endswith("->master") or k.endswith("->master2"))]:
            self._unload_module(k)
        self._stop_fx("lb:")
        self._sync_channel_links()

    def _ensure_second_mix(self):
        """Crea (o quita) la mezcla de la segunda salida."""
        if self._second_enabled():
            if not self._sink_exists(self.MASTER2_SINK_NAME):
                self._create_null_sink(self.MASTER2_SINK_NAME, "KORVEX Second Mix")
            else:
                self._track_existing_sink_module(self.MASTER2_SINK_NAME)
            self._apply_second_volume()
        else:
            for k in [k for k in self._module_ids if k.endswith("->master2")]:
                self._unload_module(k)
            for k in [k for k in self._fx if k.endswith("->master2")]:
                self._fx.pop(k).stop()
            self._set_output_link("second", self.MASTER2_SINK_NAME, "", 0)
            self._unload_module(f"sink:{self.MASTER2_SINK_NAME}")
            self._active_second = ""

    def _apply_second_volume(self):
        idx = self._get_sink_index(self.MASTER2_SINK_NAME)
        if idx is None: return
        try:
            info = self.pulse.sink_info(idx)
            n = len(info.volume.values) if info.volume and info.volume.values else 2
            self._last_sink_set[self.MASTER2_SINK_NAME] = time.time()
            self.pulse.sink_volume_set(idx, pulsectl.PulseVolumeInfo(
                [self._second_cfg()["volume"] / 100.0] * n))
        except Exception as e:
            if not _is_index_error(e): log("ERROR", f"volumen segunda salida: {e}")

    def _stop_links(self):
        for link in self._links.values(): link.stop()
        self._links.clear()

    def _set_output_link(self, which: str, mix_sink: str, target: str, delay_ms: int) -> bool:
        """Mezcla -> dispositivo. Sin retardo: module-loopback (lo de siempre);
        con retardo: pw-loopback. target vacío = quitar el enlace."""
        key = "lb:master->output" if which == "main" else "lb:master2->output"
        link = self._links.get(which)
        if not target:
            self._unload_module(key)
            if link: link.stop(); self._links.pop(which, None)
            return False
        if delay_ms > 0 and self._has_pw_loopback:
            self._unload_module(key)
            if link and link.matches(mix_sink, target, delay_ms) and link.alive():
                return True
            if link: link.stop()
            link = LoopbackProcess(which, mix_sink, target, delay_ms)
            if link.start():
                self._links[which] = link
                return True
            self._links.pop(which, None)
            return False
        if link: link.stop(); self._links.pop(which, None)
        self._unload_module(key)
        return self._load_module("module-loopback",
            f"source={mix_sink}.monitor sink={target} "
            f"source_dont_move=true sink_dont_move=true{self._lb_extra}", key) is not None

    def _second_target(self, phys_names: List[str]) -> str:
        """Dispositivo de la segunda salida si está conectado y no es el mismo
        al que ya va la principal (sonaría todo dos veces)."""
        if not self._second_enabled(): return ""
        sink = self._second_cfg()["sink"]
        return sink if sink in phys_names and sink != self._active_output else ""

    def _update_second_routing(self):
        if not self.pulse: return
        phys = [d["name"] for d in self._get_physical_sinks_raw()]
        target = self._second_target(phys)
        ok = self._set_output_link("second", self.MASTER2_SINK_NAME, target,
                                   self._second_cfg()["delay_ms"])
        self._active_second = target if ok else ""
        if self._second_enabled() and not target:
            log_once("OUTPUT", f"Segunda salida '{self._second_cfg()['sink']}' no conectada")

    def _pick_output_target(self, physical: List[dict]) -> str:
        """La salida elegida si está conectada; si no (p. ej. auriculares
        Bluetooth apagados), un respaldo para no quedarse sin sonido: la que
        sonaba, la que había por defecto o, si no, la que elegiría WirePlumber
        (dispositivo real con más prioridad, no un sink virtual)."""
        names = [d["name"] for d in physical]
        preferred = self.config.get("output_sink", "")
        if preferred in names: return preferred
        if self._second_enabled():
            # De respaldo nunca el de la segunda salida: sonaría todo dos veces
            second = self._second_cfg()["sink"]
            physical = [d for d in physical if d["name"] != second]
            names = [d["name"] for d in physical]
        for cand in (self._active_output, self._original_default_sink_name):
            if cand and cand in names: return cand
        if not physical: return ""
        return max(physical, key=lambda d: d.get("rank", (0, 0)))["name"]

    @staticmethod
    def _sink_rank(s) -> tuple:
        pl = s.proplist or {}
        virtual = (s.name == "auto_null" or
                   (not pl.get("device.api") and
                    "null" in (pl.get("factory.name", "") or "")))
        try: prio = int(pl.get("priority.session", "0") or 0)
        except ValueError: prio = 0
        return (0 if virtual else 1, prio)

    def _update_output_routing(self):
        if not self.pulse: return
        target = self._pick_output_target(self._get_physical_sinks_raw())
        self._active_output = ""
        ok = self._set_output_link("main", self.MASTER_SINK_NAME, target, self._main_delay())
        if target:
            if ok:
                self._active_output = target
            if not self.config.get("output_sink"):
                # Primera vez: se guarda como preferida. Un respaldo temporal
                # NO sobrescribe la preferencia del usuario.
                self.config["output_sink"] = target
                self._save_config()
        preferred = self.config.get("output_sink", "")
        if preferred and target and preferred != target:
            log("OUTPUT", f"'{preferred}' no está conectada; usando '{target}' de respaldo")
        elif not target:
            log("OUTPUT", "No hay ningún dispositivo de salida físico disponible")

    def _enforce_default_sink(self, current: Optional[str] = None):
        """Las apps deben entrar por un canal. Si la salida por defecto acaba en
        el Master o en un dispositivo físico (WirePlumber la cambia sola al
        desconectar/conectar auriculares), se devuelve a System."""
        if current is None:
            try:
                current = self.pulse.server_info().default_sink_name or ""
            except Exception as e:
                log_once("POLL", f"server_info: {e}"); return
        if current.startswith(self.CHANNEL_PREFIX): return
        so = self._get_sink_by_name(f"{self.CHANNEL_PREFIX}system")
        if so:
            try:
                self.pulse.default_set(so)
                if time.time() - self._graph_ready_at > 2.0:   # al arrancar no es noticia
                    log("OUTPUT", f"Salida del sistema '{current}' -> System")
            except Exception as e:
                log_once("POLL", f"default_set: {e}")

    def _sink_exists(self, name):
        if not self.pulse: return False
        try: return any(s.name == name for s in self.pulse.sink_list())
        except Exception: return False

    def _get_sink_index(self, name):
        idx = self._sink_name_to_index.get(name)
        if idx is not None: return idx
        if not self.pulse: return None
        try:
            for s in self.pulse.sink_list():
                if s.name == name:
                    self._sink_name_to_index[name] = s.index
                    return s.index
        except Exception as e:
            log_once("ERROR", f"sink_list: {e}")
        return None

    def _sink_input_exists(self, si_index) -> bool:
        if not self.pulse: return False
        try:
            for si in self.pulse.sink_input_list():
                if si.index == si_index: return True
        except Exception: pass
        return False

    def _is_our_loopback(self, si) -> bool:
        try:
            nn = (si.proplist.get("node.name", "") or "").lower()
            mn = (si.proplist.get("media.name", "") or "").lower()
            sn_ = (si.name or "").lower()
            an = (si.proplist.get("application.name", "") or "").lower()
            if nn.startswith("loopback-"): return True
            if LoopbackProcess.PREFIX in nn: return True     # enlaces con retardo
            if nn.startswith(FilterProcess.PREFIX): return True   # ecualizadores
            if "loopback" in nn and "output" in nn: return True
            if sn_.startswith("loopback from"): return True
            if mn.startswith("loopback from"): return True
            if "loopback" in an and "korvex" in (nn + an): return True
        except Exception: pass
        return False

    # ✅ NUEVO: filtrar streams internos del sistema que no son apps de usuario
    def _should_ignore_sink_input(self, si) -> bool:
        """Ignora streams del sistema que no queremos mostrar."""
        try:
            binary = (si.proplist.get("application.process.binary", "") or "").lower()
            app_name = (si.proplist.get("application.name", "") or "").lower()
            node_name = (si.proplist.get("node.name", "") or "").lower()

            # speech-dispatcher y sus drivers (dummy, espeak, festival, etc.)
            if binary.startswith("sd_") or app_name.startswith("speech-dispatcher"):
                return True
            if "speech-dispatcher" in node_name:
                return True

            # Otros streams internos comunes que no aportan nada al usuario
            ignored_binaries = {
                "pipewire", "wireplumber", "pulseaudio",
                "gnome-shell", "plasmashell",
            }
            if binary in ignored_binaries:
                return True
        except Exception:
            pass
        return False

    def _move_stream(self, si_index: int, target_sink_name: str) -> bool:
        si_info = None
        try:
            for si in self.pulse.sink_input_list():
                if si.index == si_index: si_info = si; break
        except Exception: return False
        if si_info is None: return False
        moved = False
        if _HAS_PACTL:
            try:
                r = subprocess.run(
                    ["pactl", "move-sink-input", str(si_index), target_sink_name],
                    capture_output=True, text=True, timeout=3)
                if r.returncode == 0: moved = True
            except Exception: pass
        if not moved:
            idx = self._get_sink_index(target_sink_name)
            if idx is not None:
                try:
                    self.pulse.sink_input_move(si_index, idx)
                    moved = True
                except Exception as e:
                    if not _is_index_error(e):
                        log_once("MOVE", f"{si_index} -> {target_sink_name}: {e}")
        return moved

    def _get_current_channels_raw(self, sinks=None):
        res = {}
        if not self.pulse: return res
        for s in (sinks if sinks is not None else self.pulse.sink_list()):
            if s.name != self.MASTER_SINK_NAME and s.name.startswith(self.CHANNEL_PREFIX):
                res[s.name] = {"sink_name": s.name, "sink_index": s.index,
                               "description": s.description}
        return res

    def _get_physical_sinks_raw(self, sinks=None):
        if not self.pulse: return []
        return [{"name": s.name, "description": s.description, "rank": self._sink_rank(s)}
                for s in (sinks if sinks is not None else self.pulse.sink_list())
                if not s.name.startswith(self.OUR_PREFIX)]

    # ------------------------------------------------------------------
    # MODELO DE VOLUMEN
    # El fader y el MUTE de un canal actúan SOLO sobre su sink (korvex_ch_*).
    # Antes se aplicaban también a cada app: el volumen contaba dos veces
    # (30 % sonaba como 9 %) y, tras reiniciar, el sink volvía al 100 % y el
    # canal sonaba de golpe más fuerte. El volumen propio de cada app ya no
    # se toca (salvo para deshacer lo que hicieron versiones anteriores o el
    # cierre de la app; ver _restore_app_volumes).
    # ------------------------------------------------------------------
    def _apply_channel_sink_state(self, sink_name: str):
        """Pone el sink del canal al volumen/mute guardados."""
        if not self.pulse or sink_name not in self._channel_volumes: return
        idx = self._get_sink_index(sink_name)
        if idx is None: return
        try:
            info = self.pulse.sink_info(idx)
            n = len(info.volume.values) if info.volume and info.volume.values else 2
            cap = self._volume_cap()
            if cap and self._channel_volumes.get(sink_name, 100) > cap:
                self._channel_volumes[sink_name] = cap
            vol = self._effective_volume(sink_name) / 100.0
            self._last_sink_set[sink_name] = time.time()
            self.pulse.sink_volume_set(idx, pulsectl.PulseVolumeInfo([vol] * n))
            self.pulse.sink_mute(idx, bool(self._channel_mutes.get(sink_name, False)))
        except Exception as e:
            if not _is_index_error(e): log("ERROR", f"vol/mute {sink_name}: {e}")

    def _sync_channel_from_sink(self, sink_name: str, so, now: float):
        """Compara el sink con lo guardado. Nada más crear los sinks, WirePlumber
        les pone el último volumen que recuerda: durante unos segundos manda lo
        guardado. Después, un cambio hecho fuera (control de volumen de KDE,
        pavucontrol…) se adopta para que el fader lo refleje."""
        # OJO: pulse.sink_mute(idx) con un solo argumento MUTEA: el estado se
        # lee siempre del objeto sink.
        svol = max(0, min(100, int(round(so.volume.value_flat * 100)))) if so.volume else 100
        smute = bool(so.mute)
        if sink_name not in self._channel_volumes:
            self._channel_volumes[sink_name] = svol
            self._channel_mutes[sink_name] = smute
            self._save_config(); return
        want_vol = self._effective_volume(sink_name)
        want_mute = bool(self._channel_mutes.get(sink_name, False))
        if abs(svol - want_vol) <= (1 if want_vol != self._channel_volumes[sink_name] else 0) \
                and smute == want_mute: return
        if now - max(self._graph_ready_at, self._last_sink_set.get(sink_name, 0.0)) < 5.0 \
                or want_vol != self._channel_volumes[sink_name]:
            # (durante el ducking el sink está bajado a propósito: no es un cambio externo)
            self._apply_channel_sink_state(sink_name)
        else:
            cap = self._volume_cap()
            log("VOLUME", f"{sink_name}: cambiado desde fuera -> {svol}%"
                          f"{' (mute)' if smute else ''}"
                          f"{f' (tope {cap}%)' if cap and svol > cap else ''}")
            self._channel_volumes[sink_name] = min(svol, cap) if cap else svol
            self._channel_mutes[sink_name] = smute
            self._save_config()
            if cap and svol > cap: self._apply_channel_sink_state(sink_name)

    @staticmethod
    def _set_app_volume(pulse, si, vol_pct: Optional[int] = None, mute: Optional[bool] = None):
        if vol_pct is not None:
            n = len(si.volume.values) if si.volume and si.volume.values else 2
            pulse.sink_input_volume_set(si.index,
                pulsectl.PulseVolumeInfo([max(0, vol_pct) / 100.0] * n))
        if mute is not None:
            pulse.sink_input_mute(si.index, bool(mute))

    def _restore_app_volumes(self, si, key: str, ch_sink: str, done: set):
        """Deshace, una sola vez por app, cambios de volumen que no son del
        usuario: (1) al cerrar KORVEX se bajó la app para que siguiera sonando
        igual fuera del mezclador; (2) versiones <= 1.2.2 copiaban el volumen
        del canal en cada app. Si el usuario cambió ese volumen, se respeta."""
        cur_vol = int(round(si.volume.value_flat * 100)) if si.volume else 100
        cur_mute = bool(si.mute)
        pend = self.config.get("app_volume_restore", {})
        entry = pend.get(key)
        if entry is not None:
            new_vol = entry["orig"] if abs(cur_vol - entry["set"]) <= 1 else None
            new_mute = (entry["orig_mute"] if cur_mute == entry["set_mute"]
                        and entry["set_mute"] != entry["orig_mute"] else None)
            if new_vol is not None or new_mute is not None:
                self._set_app_volume(self.pulse, si, new_vol, new_mute)
                what = [f"volumen {cur_vol}% -> {new_vol}%"] if new_vol is not None else []
                if new_mute is not None: what.append("mute restaurado")
                log("VOLUME", f"{key}: restaurado tras el cierre anterior: {', '.join(what)}")
            done.add(("restore", key))
            return
        legacy = self.config.get("legacy_channel_volumes")
        if legacy is None or key in self.config.get("legacy_fixed", []): return
        lv = legacy.get(ch_sink)
        if lv is None: return
        new_vol = 100 if (lv["vol"] != 100 and abs(cur_vol - lv["vol"]) <= 1) else None
        new_mute = False if (lv["mute"] and cur_mute) else None
        if new_vol is not None or new_mute is not None:
            self._set_app_volume(self.pulse, si, new_vol, new_mute)
            what = [f"volumen {cur_vol}% -> 100%"] if new_vol is not None else []
            if new_mute is not None: what.append("quitado el mute por app (el canal sigue muteado)")
            log("VOLUME", f"{key}: normalizado desde 1.2.2: {', '.join(what)}")
        done.add(("legacy", key))

    def _poll_loop(self):
        if not self._running or self._stopping or self._reconnecting: return
        if not self._ops_lock.acquire(timeout=0.1): return
        released = False
        try:
            if not self.pulse: raise PulseError("No connection")
            self.state_updated.emit(self._collect_state())
        except Exception as e:
            # Solo se reconecta si el servidor no responde de verdad: un error
            # suelto (un flujo que desaparece a mitad de sondeo, un proceso de
            # /proc que acaba de terminar…) no es una desconexión, y rehacer el
            # grafo cortaría el audio. Y al revés: pulsectl no siempre avisa de
            # la desconexión con PulseError (a veces es un CallError).
            if self._pulse_alive():
                log_once("POLL", f"{type(e).__name__}: {e}")
                return
            self._ops_lock.release(); released = True
            self._handle_pulse_disconnect(); return
        finally:
            if not released:
                try: self._ops_lock.release()
                except Exception: pass

    def _pulse_alive(self) -> bool:
        if not self.pulse or getattr(self.pulse, "connected", None) is False: return False
        try:
            self.pulse.server_info(); return True
        except Exception:
            return False

    def _handle_pulse_disconnect(self):
        if self._reconnecting or self._stopping: return
        self._reconnecting = True
        if self._poll_timer: self._poll_timer.stop()
        if self._peak_timer: self._peak_timer.stop()
        zero = {k: 0.0 for k in list(self._peak_readers) + list(self._channel_volumes)}
        self._stop_all_peak_readers()
        if self.pulse:
            try: self.pulse.close()
            except Exception: pass
        self.pulse = None; self._module_ids.clear()
        # Los índices de sinks/flujos no sobreviven a un reinicio del servidor:
        # si se conservan, un flujo nuevo con un índice reutilizado heredaría el
        # estado de otro (p. ej. no se le aplicaría el volumen del canal).
        self._sink_name_to_index.clear()
        self._volume_checked.clear(); self._move_attempts.clear()
        self._mic_monitor_target = ""; self._mic_set_at = 0.0
        self._last_peaks = {}
        try: self.peaks_updated.emit(zero)
        except Exception: pass
        log("PULSE", "Conexión perdida con el servidor de audio; reconectando…")
        wait_time = min(0.5 * (2 ** self._reconnect_attempts), 5.0)
        self._reconnect_attempts += 1
        self._schedule_reconnect(int(wait_time * 1000))

    def _schedule_reconnect(self, ms: int):
        # Un solo timer reutilizado (antes se creaba uno nuevo en cada intento)
        if self._reconnect_timer is None:
            self._reconnect_timer = QTimer(self)
            self._reconnect_timer.setSingleShot(True)
            self._reconnect_timer.timeout.connect(self._attempt_reconnect)
        self._reconnect_timer.start(ms)

    def _attempt_reconnect(self):
        if self._stopping: return
        try:
            self.pulse = pulsectl.Pulse('korvex-reconnect')
            self._detect_server()
            self._module_ids.clear()   # restos de un intento anterior a medias
            self._cleanup_ghost_modules()
            self._ensure_audio_graph()
            self._reconnecting = False; self._reconnect_attempts = 0
            self._running = True
            log("PULSE", "Reconectado")
            if self._poll_timer: self._poll_timer.start()
            if self._peak_timer and self._meters_enabled: self._peak_timer.start()
        except Exception as e:
            log_once("ERROR", f"reconnect: {e}")
            if self.pulse:
                try: self.pulse.close()
                except Exception: pass
                self.pulse = None
            self._schedule_reconnect(1000)

    def _collect_state(self):
        state = AppState()
        now = time.time()
        all_sinks_list = self.pulse.sink_list()   # una sola consulta por sondeo
        server_default = self.pulse.server_info().default_sink_name or ""
        raw = self._get_current_channels_raw(all_sinks_list)
        assignments = self.config.get("assignments", {})
        all_sinks_by_idx = {s.index: s for s in all_sinks_list}
        all_sinks_by_name = {s.name: s for s in all_sinks_list}
        self._sink_name_to_index = {s.name: s.index for s in all_sinks_list}

        sink_inputs = self.pulse.sink_input_list()
        current_si_idx = {si.index for si in sink_inputs}
        for k in [k for k in self._move_attempts if k not in current_si_idx]:
            del self._move_attempts[k]

        for sn in raw.keys():
            self._start_peak_reader(sn)   # arranca o relanza si parec murió

        for sink_name, info in raw.items():
            so = all_sinks_by_name.get(sink_name)
            if so is not None:
                self._sync_channel_from_sink(sink_name, so, now)
            vol = self._channel_volumes.get(sink_name, 100)
            mute = self._channel_mutes.get(sink_name, False)
            with self._peak_lock:
                peak = self._peak_cache.get(sink_name, 0.0)
            if mute or vol == 0: peak = 0.0
            is_sys = info["description"] == self.SYSTEM_CHANNEL_VISIBLE_NAME
            state.channels[sink_name] = ChannelInfo(
                sink_name=sink_name, name=info["description"],
                sink_index=info["sink_index"],
                volume=vol, mute=mute, peak=min(1.0, peak), is_system=is_sys)
            if is_sys: state.system_channel_sink_name = sink_name

        groups: Dict[str, dict] = {}
        restore_done: set = set()
        cap = self._volume_cap()
        self._volume_checked &= current_si_idx
        live_pids = set()
        for si in sink_inputs:
            if self._is_our_loopback(si): continue
            if self._should_ignore_sink_input(si): continue
            so = all_sinks_by_idx.get(si.sink)
            ch_sink = so.name if (so and so.name in raw) else "unknown"
            ident = self._resolver.resolve(si)
            declared = si.proplist.get("application.process.id", "")
            if declared.isdigit(): live_pids.add(int(declared))
            g = groups.setdefault(ident.key, {"ident": ident, "streams": [],
                "icon_name": si.proplist.get("application.icon_name", "") or "",
                # Id de la app (Flatpak/Snap/portal) = nombre de su .desktop
                "hints": tuple(dict.fromkeys(ident.icon_hints + tuple(
                    v for v in (si.proplist.get(k2, "") for k2 in self.APP_ID_PROPS) if v)))})
            g["streams"].append((si, ch_sink))
            if cap and si.volume and si.volume.value_flat > 1.005:
                # Con tope de seguridad, ninguna app por encima del 100 %
                # (pavucontrol permite subirlas hasta el 150 %)
                try: self._set_app_volume(self.pulse, si, 100)
                except Exception as e:
                    if not _is_index_error(e): log_once("VOLUME", f"tope {ident.key}: {e}")
            # OJO: el estado (volumen/mute) se lee del objeto de sink_input_list();
            # pulse.sink_input_mute(idx) con un solo argumento MUTEA la app.

            # Asignación: primero la de la app concreta (p. ej. steam:1144200);
            # si no hay, la antigua por binario (p. ej. "wine64-preloader": Gaming
            # sigue valiendo para todos los juegos de Proton sin asignación propia).
            tv = assignments.get(ident.key)
            for alias in ident.aliases:          # p. ej. "app:Unreal Engine" de antes
                if tv is None: tv = assignments.get(alias)
            if tv is None and ident.binary != ident.key:
                tv = assignments.get(ident.binary)
            target_sink_name = next((sn for sn, ci in raw.items()
                                     if ci["description"] == tv), None) if tv else None
            # Restaurar/normalizar el volumen propio de la app (una vez por flujo),
            # pero solo cuando ya está en su canal definitivo: al arrancar puede
            # pasar un instante por System antes de ir a su canal asignado.
            if ch_sink != "unknown" and si.index not in self._volume_checked \
                    and (target_sink_name is None or ch_sink == target_sink_name):
                self._volume_checked.add(si.index)
                try: self._restore_app_volumes(si, ident.key, ch_sink, restore_done)
                except Exception as e:
                    if not _is_index_error(e): log_once("VOLUME", f"{ident.key}: {e}")
            if target_sink_name:
                if ch_sink == target_sink_name:
                    self._move_attempts.pop(si.index, None)
                else:
                    # Se reintenta si algo (WirePlumber, el propio juego) lo saca
                    # del canal, pero con límite para no pelearse indefinidamente.
                    tries, last = self._move_attempts.get(si.index, (0, 0.0))
                    if tries < 5 and now - last >= 1.5 * tries:
                        self._move_attempts[si.index] = (tries + 1, now)
                        self._move_stream(si.index, target_sink_name)
                        if tries + 1 == 5:
                            log("MOVE", f"{ident.name}: no se queda en {target_sink_name}; "
                                        "otro programa lo está moviendo")

        self._resolver.prune(live_pids)
        if restore_done:
            pend = self.config.get("app_volume_restore", {})
            fixed = self.config.setdefault("legacy_fixed", [])
            for kind, key in restore_done:
                if kind == "restore": pend.pop(key, None)
                elif key not in fixed: fixed.append(key)
            self._save_config()

        # Salida física: seguir a la preferida cuando se conecta/desconecta
        physical = self._get_physical_sinks_raw(all_sinks_list)
        phys_names = [d["name"] for d in physical]
        main_link = self._links.get("main")
        link_dead = main_link is not None and not main_link.alive() and \
            now - main_link.started_at > 5.0      # pw-loopback caído: relanzar
        if (self._pick_output_target(physical) != self._active_output
                or (self._active_output and self._active_output not in phys_names)
                or link_dead) \
                and now >= self._output_retry_at:
            self._update_output_routing()
            # Si no se pudo enrutar (p. ej. dispositivo ocupado), reintentar
            # cada 5 s en vez de en cada sondeo
            self._output_retry_at = 0.0 if self._active_output else now + 5.0
        second_link = self._links.get("second")
        second_dead = second_link is not None and not second_link.alive() and \
            now - second_link.started_at > 5.0
        if (self._second_target(phys_names) != self._active_second or second_dead) \
                and now >= self._second_retry_at:
            self._update_second_routing()
            self._second_retry_at = 0.0 if self._active_second or \
                not self._second_target(phys_names) else now + 5.0
        if self._second_enabled():
            m2 = all_sinks_by_name.get(self.MASTER2_SINK_NAME)
            if m2 is not None and m2.volume:
                # Igual que los canales: nada más crearla WirePlumber le pone el
                # último volumen que recuerda (manda lo guardado unos segundos);
                # después, un cambio hecho desde fuera (KDE) se adopta.
                v = max(0, min(100, int(round(m2.volume.value_flat * 100))))
                if v != self._second_cfg()["volume"]:
                    if now - self._last_sink_set.get(self.MASTER2_SINK_NAME, 0.0) < 5.0:
                        self._apply_second_volume()
                    else:
                        self.config.setdefault("second_output", {})["volume"] = v
                        self._save_config()
        # Filtros de EQ caídos: relanzar (como mucho cada 5 s)
        for key, fx in list(self._fx.items()):
            if key.startswith("lb:") and not fx.alive() and now - fx.started_at > 5.0:
                log("FX", f"{fx.name}: el filtro se cerró; se relanza")
                fx.start()
        try: sources = self.pulse.source_list()
        except Exception: sources = []
        self._sync_mic(sources, now)
        self._sync_ducking(set(raw))
        state.sources = self._physical_sources(sources)
        mic = self._mic_cfg()
        mic["active"] = any(so.name == self.MIC_SOURCE for so in sources)
        state.mic = mic
        state.ducking = self._duck_cfg()
        state.fx_supported = self._fx_supported()
        state.pitch_supported = rubberband_available()
        # En cada sondeo (250 ms): al conectar unos auriculares Bluetooth,
        # WirePlumber los pone por defecto y se lleva allí las apps, que sonarían
        # sin pasar por su canal (sin su volumen) hasta devolverlo a System.
        self._enforce_default_sink(server_default)
        principals: Dict[str, int] = {}
        for key, g in groups.items():
            ident = g["ident"]
            psi, pch = pick_principal_stream(g["streams"])
            principals[key] = psi.index
            state.processes.append(ProcessInfo(
                index=psi.index, name=ident.name, binary=ident.binary,
                icon_name=g["icon_name"], current_channel_sink_name=pch,
                volume=int(round(psi.volume.value_flat * 100)) if psi.volume else 100,
                # muteada si lo están todos sus flujos (el botón actúa sobre todos)
                mute=all(bool(s.mute) for s, _ in g["streams"]),
                app_key=key, icon_path=ident.icon_path, icon_hints=g["hints"],
                stream_count=len(g["streams"]),
                mixed_channels=len({ch for _, ch in g["streams"]}) > 1))
        self._sync_app_meters(principals)

        state.channel_order = self._channel_order(list(state.channels))
        state.volume_cap = self._volume_cap()
        sc = self._second_cfg()
        sc["active"] = bool(self._active_second)
        state.second_output = sc
        state.main_delay_ms = self._main_delay()
        state.delay_supported = self._has_pw_loopback
        for sn, ci in state.channels.items():
            ci.route = self._channel_route(sn)
            ci.eq = self._channel_eq(sn)
        state.physical_sinks = physical
        state.current_output_sink = self._active_output
        state.preferred_output_sink = self.config.get("output_sink", "")
        state.preferred_output_desc = self.config.get("output_sink_desc", "")
        state.assignments = assignments.copy()
        return state

    def _load_config(self):
        os.makedirs(self.config_path, exist_ok=True)
        fpath = os.path.join(self.config_path, "config.json")
        default = {"channels": [], "assignments": {}, "output_sink": "",
                   "channel_volumes": {}, "channel_mutes": {}}
        if os.path.exists(fpath):
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, dict): raise ValueError("no es un objeto JSON")
                default.update(data)
            except Exception as e:
                # No machacar la config del usuario: se guarda una copia antes de
                # seguir con los valores por defecto.
                backup = f"{fpath}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}"
                try: shutil.copy2(fpath, backup)
                except Exception: backup = "(no se pudo copiar)"
                log("ERROR", f"config.json ilegible ({e}). Copia en {backup}")
        # Valores sanos aunque el JSON se haya editado a mano
        vols, mutes = {}, {}
        for sn, v in (default.get("channel_volumes") or {}).items():
            try: vols[str(sn)] = max(0, min(100, int(v)))
            except (TypeError, ValueError): pass
        for sn, m in (default.get("channel_mutes") or {}).items():
            mutes[str(sn)] = bool(m)
        if not isinstance(default.get("assignments"), dict): default["assignments"] = {}
        if not isinstance(default.get("channels"), list): default["channels"] = []
        default["channels"] = [c for c in default["channels"]
                               if isinstance(c, dict) and isinstance(c.get("name"), str)]
        if not isinstance(default.get("app_volume_restore"), dict):
            default["app_volume_restore"] = {}
        # Apps que bajamos al cerrar y no han vuelto a abrirse en 60 días: se
        # olvidan (si no, la lista crecía para siempre). Las de versiones
        # anteriores, sin fecha, cuentan desde hoy.
        now = int(time.time())
        pend = default["app_volume_restore"]
        for key in list(pend):
            e = pend[key]
            if not isinstance(e, dict) or not {"set", "orig", "set_mute", "orig_mute"} <= set(e):
                pend.pop(key); continue
            e.setdefault("at", now)
            if now - int(e.get("at") or now) > 60 * 86400: pend.pop(key)
        if not any(c.get("name") == self.SYSTEM_CHANNEL_VISIBLE_NAME
                   for c in default.get("channels", [])):
            default.setdefault("channels", []).insert(0,
                {"name": self.SYSTEM_CHANNEL_VISIBLE_NAME,
                 "sink_name": f"{self.CHANNEL_PREFIX}system"})
        self._channel_volumes, self._channel_mutes = vols, mutes
        if default.get("volume_model") != 2:
            # Config de una versión <= 1.2.2: esas versiones copiaban el volumen
            # del canal en cada app. Se apunta qué tenía cada canal para devolver
            # esas apps al 100 % cuando aparezcan (ver _restore_app_volumes).
            default["legacy_channel_volumes"] = {
                sn: {"vol": int(self._channel_volumes.get(sn, 100)),
                     "mute": bool(self._channel_mutes.get(sn, False))}
                for sn in set(self._channel_volumes) | set(self._channel_mutes)
                if int(self._channel_volumes.get(sn, 100)) != 100
                or self._channel_mutes.get(sn, False)}
            default["volume_model"] = 2
            self._config_dirty = True
        default.setdefault("app_volume_restore", {})
        return default

    def _save_config(self):
        self.config["channel_volumes"] = self._channel_volumes
        self.config["channel_mutes"] = self._channel_mutes
        self._config_dirty = True
        if self._save_timer is None:
            self._save_timer = QTimer(self)
            self._save_timer.setSingleShot(True)
            self._save_timer.timeout.connect(self._flush_config)
        if not self._save_timer.isActive():
            self._save_timer.start(500)

    @pyqtSlot()
    def _flush_config(self):
        if not self._config_dirty: return
        fpath = os.path.join(self.config_path, "config.json")
        tmp = fpath + ".tmp"
        try:
            # Escritura atómica: si se corta a mitad, config.json sigue intacto
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=4, ensure_ascii=False)
                f.flush(); os.fsync(f.fileno())
            os.replace(tmp, fpath)
            self._config_dirty = False
        except Exception as e:
            log("ERROR", f"config save: {e}")

    def _try_lock(self, timeout=2.0):
        if not self._running or self._reconnecting or self._stopping: return False
        return self._ops_lock.acquire(timeout=timeout)

    def _check_lock(self):
        if not self._running or self._reconnecting or self._stopping:
            self.operation_finished.emit(False, "Sistema no listo"); return False
        if not self._ops_lock.acquire(timeout=2.0):
            self.operation_finished.emit(False, "Sistema ocupado"); return False
        if not self.pulse:
            self._ops_lock.release()
            self.operation_finished.emit(False, "Sin conexión"); return False
        return True

    def _unlock(self):
        try: self._ops_lock.release()
        except Exception: pass

    @pyqtSlot(str, int)
    def set_volume(self, sink_name, volume):
        if not self._try_lock(timeout=2.0): return
        try:
            volume = max(0, min(self._volume_cap() or 100, int(volume)))
            self._channel_volumes[sink_name] = volume
            self._save_config()
            self._apply_channel_sink_state(sink_name)
        except Exception as e:
            log("ERROR", f"set_volume: {e}")
        finally: self._unlock()

    @pyqtSlot(str)
    def toggle_mute(self, sink_name):
        if not self._try_lock(timeout=2.0): return
        try:
            new_mute = not self._channel_mutes.get(sink_name, False)
            self._channel_mutes[sink_name] = new_mute
            self._channel_volumes.setdefault(sink_name, 100)
            self._save_config()
            self._apply_channel_sink_state(sink_name)
        except Exception as e:
            log("ERROR", f"toggle_mute: {e}")
        finally: self._unlock()

    # ------------------------------------------------------------------
    # Volumen propio de cada app (pestaña Aplicaciones)
    # ------------------------------------------------------------------
    def _app_streams(self, app_key: str) -> list:
        return [si for si in self.pulse.sink_input_list()
                if not self._is_our_loopback(si) and not self._should_ignore_sink_input(si)
                and self._resolver.resolve(si).key == app_key]

    @pyqtSlot(str, int)
    def set_app_volume(self, app_key, volume):
        """Volumen de la app (todos sus flujos). El fader del canal se aplica
        encima: suena a app × canal."""
        if not self._try_lock(timeout=1.0): return
        try:
            volume = max(0, min(100, int(volume)))
            for si in self._app_streams(app_key):
                try: self._set_app_volume(self.pulse, si, volume)
                except Exception as e:
                    if not _is_index_error(e): log_once("VOLUME", f"{app_key}: {e}")
        except Exception as e:
            if not _is_index_error(e): log("ERROR", f"set_app_volume: {e}")
        finally: self._unlock()

    @pyqtSlot(str)
    def toggle_app_mute(self, app_key):
        if not self._try_lock(timeout=1.0): return
        try:
            streams = self._app_streams(app_key)
            new_mute = not all(bool(si.mute) for si in streams)
            for si in streams:
                try: self._set_app_volume(self.pulse, si, None, new_mute)
                except Exception as e:
                    if not _is_index_error(e): log_once("VOLUME", f"{app_key}: {e}")
        except Exception as e:
            if not _is_index_error(e): log("ERROR", f"toggle_app_mute: {e}")
        finally: self._unlock()

    # ------------------------------------------------------------------
    # Orden de los canales y tope de volumen
    # ------------------------------------------------------------------
    def _channel_order(self, sinks: List[str]) -> List[str]:
        """System primero; después el orden guardado (config["channels"]) y,
        al final, cualquier canal que no esté en la config."""
        sys_sink = f"{self.CHANNEL_PREFIX}system"
        order = [sys_sink] if sys_sink in sinks else []
        for c in self.config.get("channels", []):
            sn = c.get("sink_name", "")
            if sn in sinks and sn not in order: order.append(sn)
        order += sorted(sn for sn in sinks if sn not in order)
        return order

    @pyqtSlot(list)
    def reorder_channels(self, order):
        """Nuevo orden de los canales (arrastrar en el Mezclador). System no se mueve."""
        try:
            sys_sink = f"{self.CHANNEL_PREFIX}system"
            rank = {sn: i for i, sn in enumerate(o for o in order if o != sys_sink)}
            chans = self.config.get("channels", [])
            system = [c for c in chans if c.get("sink_name") == sys_sink or
                      c.get("name") == self.SYSTEM_CHANNEL_VISIBLE_NAME]
            rest = [c for c in chans if c not in system]
            rest.sort(key=lambda c: rank.get(c.get("sink_name", ""), len(rank)))
            if system + rest != chans:
                self.config["channels"] = system + rest
                self._save_config()
        except Exception as e:
            log("ERROR", f"reorder_channels: {e}")

    def _volume_cap(self) -> int:
        try: cap = int(self.config.get("volume_cap", 0) or 0)
        except (TypeError, ValueError): cap = 0
        return cap if 10 <= cap <= 100 else 0

    @pyqtSlot(int)
    def set_volume_cap(self, cap):
        """Tope de seguridad: ningún canal puede pasar de `cap` % (0 = sin tope)."""
        if not self._try_lock(timeout=2.0):
            self.config["volume_cap"] = int(cap); self._save_config(); return
        try:
            self.config["volume_cap"] = int(cap)
            cap = self._volume_cap()
            if cap:
                for sn, v in list(self._channel_volumes.items()):
                    if v > cap:
                        self._channel_volumes[sn] = cap
                        self._apply_channel_sink_state(sn)
                log("VOLUME", f"Tope de volumen: {cap}%")
            self._save_config()
        except Exception as e:
            log("ERROR", f"set_volume_cap: {e}")
        finally: self._unlock()

    @pyqtSlot(str, str)
    def channel_action(self, action, channel):
        """Atajos de teclado y --action: "mute", "up" o "down" sobre un canal
        (por nombre visible o sink); canal "*" + "mute" = mutear/desmutear todos."""
        sinks = list(self._channel_volumes)
        if channel == "*" and action == "mute":
            targets = sinks
        else:
            targets = [sn for sn in sinks if sn == channel] or \
                [sn for sn, d in self._channel_descriptions().items()
                 if d.lower() == (channel or "").lower()]
        if not targets:
            log("ACTION", f"canal desconocido: {channel!r}"); return
        if action == "mute":
            if channel == "*":
                new = not all(self._channel_mutes.get(sn, False) for sn in targets)
                for sn in targets:
                    if self._channel_mutes.get(sn, False) != new: self.toggle_mute(sn)
            else:
                self.toggle_mute(targets[0])
        elif action in ("up", "down"):
            sn = targets[0]
            cur = self._channel_volumes.get(sn, 100)
            self.set_volume(sn, cur + (5 if action == "up" else -5))
        else:
            log("ACTION", f"acción desconocida: {action!r}")

    def _channel_descriptions(self) -> Dict[str, str]:
        res = {}
        for c in self.config.get("channels", []):
            if c.get("sink_name"): res[c["sink_name"]] = c.get("name", "")
        res.setdefault(f"{self.CHANNEL_PREFIX}system", self.SYSTEM_CHANNEL_VISIBLE_NAME)
        return res

    # ------------------------------------------------------------------
    # Ducking: bajar unos canales mientras suena otro (p. ej. Discord)
    # ------------------------------------------------------------------
    def _duck_cfg(self) -> dict:
        d = self.config.get("ducking")
        d = d if isinstance(d, dict) else {}
        try: level = max(0, min(100, int(d.get("level", 30))))
        except (TypeError, ValueError): level = 30
        targets = [t for t in (d.get("targets") or []) if isinstance(t, str)]
        return {"enabled": bool(d.get("enabled")), "trigger": str(d.get("trigger") or ""),
                "targets": targets, "level": level}

    def _effective_volume(self, sink_name: str) -> int:
        vol = self._channel_volumes.get(sink_name, 100)
        if self._duck_factor < 1.0:
            d = self._duck_cfg()
            if d["enabled"] and sink_name in d["targets"] and sink_name != d["trigger"]:
                vol = int(round(vol * self._duck_factor))
        return vol

    def _sync_ducking(self, channels):
        """Arranca/para lo que necesita el ducking según la configuración."""
        d = self._duck_cfg()
        on = d["enabled"] and d["trigger"] in channels and bool(d["targets"])
        key = f"duck:{d['trigger']}"
        for k in [k for k in self._peak_readers if k.startswith("duck:") and (not on or k != key)]:
            self._stop_peak_reader(k)
        if on:
            self._start_peak_reader(key, device=f"{d['trigger']}.monitor", kind="duck")
            if self._duck_timer is None:
                self._duck_timer = QTimer(self); self._duck_timer.setInterval(50)
                self._duck_timer.timeout.connect(self._duck_tick)
            if not self._duck_timer.isActive(): self._duck_timer.start()
        else:
            if self._duck_timer: self._duck_timer.stop()
            if self._duck_factor < 1.0: self._set_duck_factor(1.0, channels)

    def _set_duck_factor(self, f: float, channels=None):
        self._duck_factor = f
        d = self._duck_cfg()
        for sn in d["targets"]:
            if sn != d["trigger"] and (channels is None or sn in channels):
                self._apply_channel_sink_state(sn)

    @pyqtSlot()
    def _duck_tick(self):
        if not self._running or self._stopping or self._reconnecting: return
        if not self._ops_lock.acquire(blocking=False): return   # ocupado: siguiente tick
        try:
            d = self._duck_cfg()
            if not d["enabled"]: return
            now = time.time()
            with self._peak_lock:
                level = self._peak_cache.get(f"duck:{d['trigger']}", 0.0)
            if level > self.DUCK_THRESHOLD and not self._channel_mutes.get(d["trigger"], False):
                self._duck_last_voice = now
            target = d["level"] / 100.0 if now - self._duck_last_voice < self.DUCK_HOLD else 1.0
            f = self._duck_factor
            # Baja rápido (~100 ms) y vuelve suave (~0,8 s)
            f = max(target, f - 0.35) if target < f else min(target, f + 0.06)
            if abs(f - self._duck_factor) > 1e-3:
                self._set_duck_factor(f)
        except Exception as e:
            log_once("DUCK", f"{e}")
        finally:
            self._ops_lock.release()

    @pyqtSlot(dict)
    def set_ducking(self, cfg):
        if not self._try_lock(timeout=2.0): return
        try:
            d = self.config.setdefault("ducking", {})
            for k in ("enabled", "trigger", "targets", "level"):
                if k in cfg: d[k] = cfg[k]
            self._save_config()
            self._sync_ducking(set(self._channel_volumes))
        except Exception as e:
            log("ERROR", f"set_ducking: {e}")
        finally: self._unlock()

    # ------------------------------------------------------------------
    # Micrófono: fuente real -> filtro (EQ + tono) -> «KORVEX Mic» (virtual)
    # ------------------------------------------------------------------
    def _mic_cfg(self) -> dict:
        m = self.config.get("mic")
        m = m if isinstance(m, dict) else {}
        def num(k, dflt, lo, hi):
            try: return max(lo, min(hi, int(m.get(k, dflt))))
            except (TypeError, ValueError): return dflt
        try: pitch = max(-12.0, min(12.0, float(m.get("pitch", 0) or 0)))
        except (TypeError, ValueError): pitch = 0.0
        return {"enabled": bool(m.get("enabled")), "source": str(m.get("source") or ""),
                "desc": str(m.get("desc") or ""), "volume": num("volume", 100, 0, 100),
                "mute": bool(m.get("mute")), "eq": clean_eq(m.get("eq")),
                "pitch": pitch, "monitor": bool(m.get("monitor"))}

    def _physical_sources(self, sources) -> List[dict]:
        res = []
        for so in sources:
            if so.name.startswith(self.OUR_PREFIX) or so.name.endswith(".monitor"): continue
            if getattr(so, "monitor_of_sink", 0xFFFFFFFF) not in (0xFFFFFFFF, -1, None): continue
            res.append({"name": so.name, "description": so.description})
        return res

    def _sync_mic(self, sources, now: float):
        cfg = self._mic_cfg()
        by_name = {so.name: so for so in sources}
        phys = [d["name"] for d in self._physical_sources(sources)]
        target = cfg["source"] if cfg["source"] in phys else ""
        if cfg["enabled"] and not cfg["source"] and phys:
            # Primera vez: el micro por defecto del sistema
            try: dflt = self.pulse.server_info().default_source_name or ""
            except Exception: dflt = ""
            target = dflt if dflt in phys else phys[0]
            m = self.config.setdefault("mic", {})
            m["source"] = target
            m["desc"] = next((so.description for so in sources if so.name == target), target)
            self._save_config()
        fx = self._fx.get("mic")
        if not (cfg["enabled"] and target and self._fx_supported()):
            if fx: self._fx.pop("mic").stop()
            self._unload_module("lb:mic->monitor"); self._mic_monitor_target = ""
            self._stop_peak_reader("mic")
            return
        pitch = cfg["pitch"] if rubberband_available() else 0.0
        new = FilterProcess("mic", target, False,
                            {"node.name": self.MIC_SOURCE, "media.class": "Audio/Source",
                             "node.description": "KORVEX Mic"}, 1, cfg["eq"], pitch)
        if fx is None or fx.structure() != new.structure() or \
                (not fx.alive() and now - fx.started_at > 5.0):
            if fx: fx.stop()
            if new.start():
                self._fx["mic"] = new
                self._mic_set_at = 0.0
                log("MIC", f"KORVEX Mic desde '{target}'")
            return
        elif fx.eq != cfg["eq"] or abs(fx.pitch - pitch) >= 0.05:
            if not fx.set_params(cfg["eq"], pitch):
                fx.stop(); self._fx.pop("mic", None)   # se recrea en el siguiente sondeo
                return
        src = by_name.get(self.MIC_SOURCE)
        if src is None: return
        # Volumen/mute del micro virtual (Discord puede tocarlo: se adopta)
        svol = max(0, min(100, int(round(src.volume.value_flat * 100)))) if src.volume else 100
        if svol != cfg["volume"] or bool(src.mute) != cfg["mute"]:
            if self._mic_set_at == 0.0 or now - self._mic_set_at < 5.0:
                self._apply_mic_state(src)
            else:
                m = self.config.setdefault("mic", {})
                m["volume"], m["mute"] = svol, bool(src.mute)
                self._save_config()
        # Oírse (monitor) por la salida principal
        want = self._active_output if cfg["monitor"] else ""
        if want != getattr(self, "_mic_monitor_target", ""):
            self._unload_module("lb:mic->monitor")
            self._mic_monitor_target = ""
            if want and self._load_module("module-loopback",
                    f"source={self.MIC_SOURCE} sink={want} latency_msec=20 "
                    f"source_dont_move=true sink_dont_move=true", "lb:mic->monitor") is not None:
                self._mic_monitor_target = want
        if self._meter_mode == "mic":
            self._start_peak_reader("mic", device=self.MIC_SOURCE, kind="mic")

    def _apply_mic_state(self, src=None):
        try:
            if src is None:
                src = next((so for so in self.pulse.source_list()
                            if so.name == self.MIC_SOURCE), None)
            if src is None: return
            cfg = self._mic_cfg()
            n = len(src.volume.values) if src.volume and src.volume.values else 1
            self._mic_set_at = time.time()
            self.pulse.source_volume_set(src.index, pulsectl.PulseVolumeInfo([cfg["volume"] / 100.0] * n))
            self.pulse.source_mute(src.index, cfg["mute"])
        except Exception as e:
            if not _is_index_error(e): log_once("MIC", f"volumen: {e}")

    @pyqtSlot(dict)
    def set_mic(self, changes):
        """Cambia la config del micro (solo las claves que vengan)."""
        if not self._try_lock(timeout=2.0): return
        try:
            m = self.config.setdefault("mic", {})
            for k in ("enabled", "source", "desc", "volume", "mute", "eq", "pitch", "monitor"):
                if k in changes: m[k] = changes[k]
            if "source" in changes:
                so = next((x for x in self.pulse.source_list() if x.name == changes["source"]), None)
                if so: m["desc"] = so.description
            self._save_config()
            if "volume" in changes or "mute" in changes: self._apply_mic_state()
            self._sync_mic(self.pulse.source_list(), time.time())
        except Exception as e:
            log("ERROR", f"set_mic: {e}")
        finally: self._unlock()

    @pyqtSlot(str, list)
    def set_channel_eq(self, sink_name, eq):
        if not self._try_lock(timeout=2.0): return
        try:
            for c in self.config.get("channels", []):
                if c.get("sink_name") == sink_name:
                    c["eq"] = clean_eq(eq); break
            self._save_config()
            self._sync_channel_links(only=sink_name)
        except Exception as e:
            log("ERROR", f"set_channel_eq: {e}")
        finally: self._unlock()

    # ------------------------------------------------------------------
    # Segunda salida, retardos y ruta de cada canal
    # ------------------------------------------------------------------
    @pyqtSlot(bool, str)
    def set_second_output(self, enabled, sink_name):
        if not self._check_lock(): return
        try:
            if sink_name and sink_name.startswith(self.OUR_PREFIX):
                raise ValueError("No se puede usar un canal virtual como salida")
            so = self._get_sink_by_name(sink_name) if sink_name else None
            sc = self.config.setdefault("second_output", {})
            sc["enabled"] = bool(enabled)
            if sink_name:
                sc["sink"] = sink_name
                sc["desc"] = so.description if so else sc.get("desc", sink_name)
            self._save_config()
            self._ensure_second_mix()
            self._sync_channel_links()
            self._update_second_routing()
            log("OUTPUT", f"Segunda salida: {'activada' if enabled else 'desactivada'}"
                          f"{f' -> {sink_name}' if enabled and sink_name else ''}")
        except Exception as e:
            log("ERROR", f"set_second_output: {e}")
            self.operation_finished.emit(False, str(e))
        finally: self._unlock()

    @pyqtSlot(int)
    def set_second_volume(self, volume):
        if not self._try_lock(timeout=1.0): return
        try:
            self.config.setdefault("second_output", {})["volume"] = max(0, min(100, int(volume)))
            self._save_config()
            if self._second_enabled(): self._apply_second_volume()
        except Exception as e:
            log("ERROR", f"set_second_volume: {e}")
        finally: self._unlock()

    @pyqtSlot(str, int)
    def set_output_delay(self, which, ms):
        """Retardo (ms) de la salida "main" o "second" para sincronizarlas."""
        if not self._try_lock(timeout=2.0): return
        try:
            ms = max(0, min(1000, int(ms)))
            if which == "main":
                self.config["main_delay_ms"] = ms
                self._save_config()
                self._update_output_routing()
            elif which == "second":
                self.config.setdefault("second_output", {})["delay_ms"] = ms
                self._save_config()
                self._update_second_routing()
        except Exception as e:
            log("ERROR", f"set_output_delay: {e}")
        finally: self._unlock()

    @pyqtSlot(str, str)
    def set_channel_route(self, sink_name, route):
        if route not in self.ROUTES: return
        if not self._try_lock(timeout=2.0): return
        try:
            for c in self.config.get("channels", []):
                if c.get("sink_name") == sink_name:
                    c["route"] = route; break
            self._save_config()
            self._sync_channel_links(only=sink_name)
        except Exception as e:
            log("ERROR", f"set_channel_route: {e}")
        finally: self._unlock()

    @pyqtSlot(str, str)
    def move_app(self, app_key, target_sink_name):
        """Mueve TODOS los flujos de una app al canal y recuerda la asignación."""
        if not self._try_lock(timeout=1.0): return
        try:
            raw = self._get_current_channels_raw()
            target_info = raw.get(target_sink_name)
            if not target_info: return
            for si in self.pulse.sink_input_list():
                if self._is_our_loopback(si) or self._should_ignore_sink_input(si):
                    continue
                if self._resolver.resolve(si).key != app_key:
                    continue
                self._move_attempts.pop(si.index, None)
                self._move_stream(si.index, target_sink_name)
            self.config.setdefault("assignments", {})[app_key] = target_info["description"]
            self._save_config()
        except Exception as e:
            if not _is_index_error(e): log("ERROR", f"move_app: {e}")
        finally: self._unlock()

    @pyqtSlot(str)
    def add_channel(self, visible_name):
        visible_name = sanitize_channel_name(visible_name)
        if not visible_name:
            self.operation_finished.emit(False, "Nombre vacío"); return
        if not self._check_lock(): return
        try:
            raw = self._get_current_channels_raw()
            if any(i["description"] == visible_name for i in raw.values()):
                raise ValueError("Ya existe un canal con ese nombre")
            sn = generate_sink_name(visible_name)
            if self._sink_exists(sn):
                b, i = sn, 2
                while self._sink_exists(f"{b}_{i}"): i += 1
                sn = f"{b}_{i}"
            mid = self._create_null_sink(sn, visible_name)
            if mid is None: raise RuntimeError("No se pudo crear sink")
            if not self._sync_channel_links(only=sn):
                for k in (f"lb:{sn}->master", f"lb:{sn}->master2", f"sink:{sn}"):
                    self._unload_module(k)
                raise RuntimeError("No se pudo crear loopback")
            self.config.setdefault("channels", []).append(
                {"name": visible_name, "sink_name": sn})
            self._channel_volumes[sn] = 100
            self._channel_mutes[sn] = False
            self._save_config()
            self._apply_channel_sink_state(sn)
            self._start_peak_reader(sn)
            self.operation_finished.emit(True, "Canal creado")
        except Exception as e:
            log("ERROR", f"add_channel: {e}")
            self.operation_finished.emit(False, str(e))
        finally: self._unlock()

    @pyqtSlot(str)
    def remove_channel(self, sink_name):
        if not self._check_lock(): return
        try:
            raw = self._get_current_channels_raw()
            info = raw.get(sink_name)
            if not info: raise ValueError("Canal no encontrado")
            if info["description"] == self.SYSTEM_CHANNEL_VISIBLE_NAME:
                raise ValueError("No se puede borrar System")
            sys_sink_name = f"{self.CHANNEL_PREFIX}system"
            sys_idx = self._get_sink_index(sys_sink_name)
            if sys_idx is not None:
                for si in self.pulse.sink_input_list():
                    if self._is_our_loopback(si): continue
                    if self._should_ignore_sink_input(si): continue
                    if si.sink == info["sink_index"]:
                        if self._sink_input_exists(si.index):
                            try: self.pulse.sink_input_move(si.index, sys_idx)
                            except Exception as e:
                                if not _is_index_error(e):
                                    log("ERROR", f"mover {si.index} a System: {e}")
            dead_name = info["description"]
            for b, c in list(self.config.get("assignments", {}).items()):
                if c == dead_name:
                    self.config["assignments"][b] = self.SYSTEM_CHANNEL_VISIBLE_NAME
            # El ducking no puede seguir apuntando a un canal que ya no existe
            # (si luego se creaba otro con el mismo nombre, heredaba el papel)
            duck = self.config.get("ducking")
            if isinstance(duck, dict):
                if duck.get("trigger") == sink_name:
                    duck["trigger"] = ""; duck["enabled"] = False
                    self._sync_ducking(set(self._channel_volumes) - {sink_name})
                if isinstance(duck.get("targets"), list):
                    duck["targets"] = [t for t in duck["targets"] if t != sink_name]
            self._stop_peak_reader(sink_name)
            self._unload_module(f"lb:{sink_name}->master")
            self._unload_module(f"lb:{sink_name}->master2")
            self._stop_fx(f"lb:{sink_name}->")
            self._unload_module(f"sink:{sink_name}")
            self.config["channels"] = [c for c in self.config.get("channels", [])
                                       if c.get("sink_name") != sink_name]
            self._channel_volumes.pop(sink_name, None)
            self._channel_mutes.pop(sink_name, None)
            self._save_config()
            self.operation_finished.emit(True, "Canal borrado")
        except Exception as e:
            log("ERROR", f"remove_channel: {e}")
            self.operation_finished.emit(False, str(e))
        finally: self._unlock()

    @pyqtSlot(str, str)
    def rename_channel(self, old_sink_name, new_visible_name):
        new_visible_name = sanitize_channel_name(new_visible_name)
        if not new_visible_name:
            self.operation_finished.emit(False, "Nombre vacío"); return
        if not self._check_lock(): return
        try:
            raw = self._get_current_channels_raw()
            info = raw.get(old_sink_name)
            if not info: raise ValueError("Canal no encontrado")
            if info["description"] == self.SYSTEM_CHANNEL_VISIBLE_NAME:
                raise ValueError("No se puede renombrar System")
            if info["description"] == new_visible_name:
                self.operation_finished.emit(True, "Sin cambios"); return
            if any(i["description"] == new_visible_name for i in raw.values()):
                raise ValueError("Ya existe un canal con ese nombre")
            self._recreate_channel_sink(old_sink_name, info["description"], new_visible_name)
            for c in self.config.get("channels", []):
                if c.get("sink_name") == old_sink_name: c["name"] = new_visible_name
            for b, c in self.config.get("assignments", {}).items():
                if c == info["description"]:
                    self.config["assignments"][b] = new_visible_name
            self._save_config()
            self.operation_finished.emit(True, "Renombrado")
        except Exception as e:
            log("ERROR", f"rename_channel: {e}")
            self.operation_finished.emit(False, str(e))
        finally: self._unlock()

    def _recreate_channel_sink(self, sink_name: str, old_desc: str, new_desc: str):
        """pulsectl no permite cambiar device.description de un sink, así que se
        recrea el null-sink con el MISMO sink_name (volumen, mute y config siguen
        valiendo) y se devuelven a él las apps que estaban sonando."""
        old_idx = self._get_sink_index(sink_name)
        streams = []
        if old_idx is not None:
            for si in self.pulse.sink_input_list():
                if self._is_our_loopback(si): continue
                if si.sink == old_idx: streams.append(si.index)
        if f"sink:{sink_name}" not in self._module_ids:
            self._track_existing_sink_module(sink_name)
        self._stop_peak_reader(sink_name)
        links = (f"lb:{sink_name}->master", f"lb:{sink_name}->master2")
        for k in links: self._unload_module(k)
        self._stop_fx(f"lb:{sink_name}->")
        self._unload_module(f"sink:{sink_name}")
        self._sink_name_to_index.pop(sink_name, None)

        def build(desc):
            if self._create_null_sink(sink_name, desc) is None: return False
            return self._sync_channel_links(only=sink_name)

        ok = build(new_desc)
        if not ok:
            # Deshacer: volver a dejar el canal como estaba
            for k in links: self._unload_module(k)
            self._unload_module(f"sink:{sink_name}")
            build(old_desc)
        self._sink_name_to_index.pop(sink_name, None)
        # El sink nuevo nace al 100 % y sin mute: se le devuelve su estado
        # ANTES de traer las apps, para que no suenen un instante más fuerte.
        self._channel_volumes.setdefault(sink_name, 100)
        self._apply_channel_sink_state(sink_name)
        for si_idx in streams:
            self._move_stream(si_idx, sink_name)
        self._start_peak_reader(sink_name)
        if not ok:
            raise RuntimeError("No se pudo recrear el canal con el nuevo nombre")

    @pyqtSlot(str)
    def set_output_sink(self, sink_name):
        if not self._check_lock(): return
        try:
            if sink_name.startswith(self.OUR_PREFIX):
                raise ValueError("No se puede enrutar a canal virtual")
            if not self._sink_exists(sink_name):
                raise ValueError("Sink no existe")
            so = self._get_sink_by_name(sink_name)
            self.config["output_sink"] = sink_name
            self.config["output_sink_desc"] = so.description if so else sink_name
            self._save_config()
            if self._active_output != sink_name:
                self._update_output_routing()
            self.operation_finished.emit(True, "Salida actualizada")
        except Exception as e:
            log("ERROR", f"set_output_sink: {e}")
            self.operation_finished.emit(False, str(e))
        finally: self._unlock()

# ======================================================================
# CHANNEL STRIP
# ======================================================================
class ChannelStrip(QFrame):
    volume_changed = pyqtSignal(str, int)
    mute_toggled = pyqtSignal(str)
    eq_requested = pyqtSignal(str)
    rename_requested = pyqtSignal(str, str)
    delete_requested = pyqtSignal(str)

    def __init__(self, info: ChannelInfo):
        super().__init__()
        self.setObjectName("ChannelStrip")
        self.sink_name = info.sink_name
        self.is_system = info.is_system
        self._current_name = info.name
        self._last_volume = info.volume
        self._dragging = False
        self._last_user_change = 0.0
        self._pending_volume: Optional[int] = None
        # Agrupa los cambios del fader: como mucho un envío al worker cada 30 ms
        self._emit_timer = QTimer(self)
        self._emit_timer.setSingleShot(True)
        self._emit_timer.setInterval(30)
        self._emit_timer.timeout.connect(self._flush_volume)
        self._volume_to_emit: Optional[int] = None
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(STRIP_MIN_H)
        self._build_ui(info)
        self._apply_dynamic_width(info.name)

    def _compute_width(self, name: str) -> int:
        fm = self.lbl_name.fontMetrics()
        text_w = fm.horizontalAdvance(name)
        buttons_w = 0 if self.is_system else 50
        # Con el botón EQ al lado, MUTE necesita sitio para «MUTED»
        min_w = STRIP_MIN_W + 24 if getattr(self, "_eq_visible", False) else STRIP_MIN_W
        return max(min_w, min(STRIP_MAX_W, text_w + 24 + buttons_w + 12))

    def _apply_dynamic_width(self, name: str):
        w = self._compute_width(name)
        self.setFixedWidth(w)
        fm = self.lbl_name.fontMetrics()
        buttons_w = 0 if self.is_system else 50
        avail = w - 24 - buttons_w - 4
        self.lbl_name.setText(fm.elidedText(name, Qt.TextElideMode.ElideRight, avail))

    def _build_ui(self, info):
        root = QVBoxLayout(self); root.setContentsMargins(12, 14, 12, 14); root.setSpacing(8)
        header_wrap = QWidget()
        header_wrap.setFixedHeight(STRIP_HEADER_H)
        header_wrap.setStyleSheet("background: transparent;")
        header = QHBoxLayout(header_wrap)
        header.setContentsMargins(0, 0, 0, 0); header.setSpacing(4)

        self.lbl_name = QLabel(info.name)
        self.lbl_name.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_name.setProperty("system", info.is_system)
        self.lbl_name.setToolTip(self._tooltip(info.name))
        self.lbl_name.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.drag_handle = header_wrap   # se arrastra por la cabecera (ver ChannelsPage)
        if not self.is_system:
            header.addStretch(1)
            header.addWidget(self.lbl_name)
            header.addStretch(1)
            b1 = QPushButton("✎"); b1.setObjectName("IconBtn"); b1.setFixedSize(22, 22)
            b1.setCursor(Qt.CursorShape.PointingHandCursor)
            b1.clicked.connect(self._ask_rename); header.addWidget(b1)
            b2 = QPushButton("×"); b2.setObjectName("IconBtnDanger"); b2.setFixedSize(22, 22)
            b2.setCursor(Qt.CursorShape.PointingHandCursor)
            b2.clicked.connect(self._ask_delete); header.addWidget(b2)
            header_wrap.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            header.addWidget(self.lbl_name, 1)
        root.addWidget(header_wrap)

        # Sin forma HLine: esa la pinta el estilo con el color del texto (salía
        # blanca); así se ve el gris de los bordes
        line = QFrame(); line.setFrameShape(QFrame.Shape.NoFrame)
        line.setStyleSheet(f"background-color: {BORDER}; border: none;"); line.setFixedHeight(1)
        root.addWidget(line)

        fader_area = QWidget(); fader_area.setObjectName("FaderContainer")
        fader_area.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        fl = QHBoxLayout(fader_area); fl.setContentsMargins(0, 5, 0, 5); fl.setSpacing(10)
        fl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.fader = QSlider(Qt.Orientation.Vertical)
        self.fader.setObjectName("Fader")
        self.fader.setRange(0, 100)
        self.fader.setValue(info.volume)
        self.fader.setInvertedAppearance(False)
        self.fader.setFixedWidth(24)
        self.fader.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.fader.sliderPressed.connect(lambda: setattr(self, '_dragging', True))
        self.fader.sliderReleased.connect(self._on_slider_released)
        self.fader.valueChanged.connect(self._on_slider_moved)

        self.peak_meter = PeakMeter()
        fl.addWidget(self.fader); fl.addWidget(self.peak_meter)
        root.addWidget(fader_area, 1)

        self.lbl_vol = QLabel(f"{info.volume}%")
        self.lbl_vol.setObjectName("VolumeValue")
        self.lbl_vol.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.lbl_vol)

        self.btn_mute = QPushButton("MUTE"); self.btn_mute.setObjectName("MuteBtn")
        self.btn_mute.setCheckable(True); self.btn_mute.setChecked(info.mute)
        self.btn_mute.setFixedHeight(32)
        self.btn_mute.clicked.connect(lambda: self.mute_toggled.emit(self.sink_name))
        self.btn_eq = QPushButton("EQ"); self.btn_eq.setObjectName("EqBtn")
        self.btn_eq.setFixedSize(36, 32)
        self.btn_eq.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_eq.setToolTip("Ecualizador del canal")
        self.btn_eq.clicked.connect(lambda: self.eq_requested.emit(self.sink_name))
        self.btn_eq.hide()                     # se muestra si hay filtros (PipeWire)
        self._eq: list = [0.0, 0.0, 0.0]
        mrow = QHBoxLayout(); mrow.setContentsMargins(0, 0, 0, 0); mrow.setSpacing(6)
        mrow.addWidget(self.btn_mute, 1); mrow.addWidget(self.btn_eq)
        root.addLayout(mrow)

        self.update_state(info)

    def set_peak(self, level: float):
        self.peak_meter.set_level(level)

    def _on_slider_released(self):
        self._dragging = False; self._last_user_change = time.time()
        self._flush_volume()

    def _on_slider_moved(self, value):
        if value != self._last_volume:
            self._last_volume = value
            self._last_user_change = time.time()
            self._pending_volume = value
            self.lbl_vol.setText(f"{value}%")
            self._volume_to_emit = value
            if not self._emit_timer.isActive():
                self._emit_timer.start()

    def _flush_volume(self):
        self._emit_timer.stop()
        if self._volume_to_emit is not None:
            v, self._volume_to_emit = self._volume_to_emit, None
            self.volume_changed.emit(self.sink_name, v)

    def _tooltip(self, name: str) -> str:
        return name if self.is_system else f"{name}\nArrastra para cambiarlo de sitio"

    def set_eq_state(self, eq: list, supported: bool):
        self._eq = list(eq)
        if supported != getattr(self, "_eq_visible", False):
            self._eq_visible = supported
            self.btn_eq.setVisible(supported)
            self._apply_dynamic_width(self._current_name)
        active = not eq_is_flat(eq)
        if self.btn_eq.property("active") != active:
            self.btn_eq.setProperty("active", active)
            self.btn_eq.style().unpolish(self.btn_eq); self.btn_eq.style().polish(self.btn_eq)
        tip = "Ecualizador del canal" + ("" if not active else
              " (activo: " + ", ".join(f"{n} {g:+g} dB" for n, g in
                                       zip(("graves", "medios", "agudos"), eq) if g) + ")")
        if self.btn_eq.toolTip() != tip: self.btn_eq.setToolTip(tip)

    def set_dragging(self, on: bool):
        self.setProperty("dragging", on)
        self.style().unpolish(self); self.style().polish(self)

    def _ask_rename(self):
        name, ok = QInputDialog.getText(self, "Renombrar", "Nuevo nombre:",
                                        text=self._current_name)
        if ok and name.strip():
            self.rename_requested.emit(self.sink_name, name.strip())

    def _ask_delete(self):
        dlg = DeleteConfirmDialog(self._current_name, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.delete_requested.emit(self.sink_name)

    def update_state(self, info: ChannelInfo):
        if self._current_name != info.name:
            self._current_name = info.name
            self._apply_dynamic_width(info.name)
            self.lbl_name.setToolTip(self._tooltip(info.name))
        if self._pending_volume is not None:
            # Si el worker no confirma en 3 s (p. ej. estaba reconectando y el
            # cambio se perdió), se deja de esperar y el fader vuelve a mostrar
            # el volumen real en vez de quedarse congelado.
            if abs(info.volume - self._pending_volume) <= 1 or \
                    (not self._dragging and time.time() - self._last_user_change > 3.0):
                self._pending_volume = None
            else:
                self.btn_mute.blockSignals(True)
                self.btn_mute.setChecked(info.mute)
                self.btn_mute.setText("MUTED" if info.mute else "MUTE")
                self.btn_mute.blockSignals(False)
                return
        now = time.time()
        if not self._dragging and (now - self._last_user_change) > 1.0:
            if self.fader.value() != info.volume:
                self.fader.blockSignals(True)
                self.fader.setValue(info.volume)
                self.fader.blockSignals(False)
                self.lbl_vol.setText(f"{info.volume}%")
                self._last_volume = info.volume
        self.btn_mute.blockSignals(True)
        self.btn_mute.setChecked(info.mute)
        self.btn_mute.setText("MUTED" if info.mute else "MUTE")
        self.btn_mute.blockSignals(False)

# ======================================================================
# EQ DIALOG
# ======================================================================
class EqDialog(QDialog):
    """Graves / medios / agudos (±12 dB). Los cambios suenan al momento."""
    eq_changed = pyqtSignal(list)
    BAND_NAMES = ("Graves", "Medios", "Agudos")

    def __init__(self, title: str, eq: list, parent=None, presets: Optional[dict] = None):
        super().__init__(parent)
        self.setWindowTitle("Ecualizador"); self.setModal(True); self.setFixedWidth(460)
        l = QVBoxLayout(self); l.setContentsMargins(24, 24, 24, 24); l.setSpacing(12)
        t = QLabel(title); t.setObjectName("SettingLabel"); t.setTextFormat(Qt.TextFormat.PlainText)
        l.addWidget(t)
        self.sliders = []
        for name, g in zip(self.BAND_NAMES, clean_eq(eq)):
            ls = LabeledSlider(name, -EQ_MAX_DB, EQ_MAX_DB, 1, "dB", live=True, signed=True)
            ls.set_value(g, force=True)
            ls.committed.connect(lambda _v: self._emit())
            l.addWidget(ls); self.sliders.append(ls)
        row = QHBoxLayout()
        b_reset = QPushButton("Restablecer"); b_reset.clicked.connect(self._reset)
        b_close = QPushButton("Cerrar"); b_close.setObjectName("PrimaryBtn")
        b_close.clicked.connect(self.accept)
        row.addWidget(b_reset); row.addStretch(); row.addWidget(b_close)
        l.addLayout(row)

    def values(self) -> list:
        return [float(s.value()) for s in self.sliders]

    def _emit(self):
        self.eq_changed.emit(self.values())

    def _reset(self):
        for s in self.sliders: s.set_value(0, force=True)
        self._emit()

# ======================================================================
# DELETE CONFIRM DIALOG
# ======================================================================
class DeleteConfirmDialog(QDialog):
    def __init__(self, channel_name: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Confirmar borrado")
        self.setModal(True); self.setFixedWidth(420)
        self._channel_name = channel_name
        l = QVBoxLayout(self); l.setContentsMargins(24, 24, 24, 24); l.setSpacing(14)
        safe = html.escape(channel_name)   # «<3 Música» rompía el texto enriquecido
        title = QLabel(f"<b>¿Borrar el canal «{safe}»?</b>")
        title.setStyleSheet(f"color: {TEXT_MAIN}; font-size: 12pt;")
        title.setWordWrap(True); l.addWidget(title)
        warn = QLabel("Todas las aplicaciones asignadas a este canal se moverán "
                      "a <b>System</b>. Esta acción no se puede deshacer.")
        warn.setObjectName("DangerWarn"); warn.setWordWrap(True); l.addWidget(warn)
        help_lbl = QLabel(f"Escribe «<b>{safe}</b>» para confirmar:")
        help_lbl.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10pt;")
        help_lbl.setWordWrap(True); l.addWidget(help_lbl)
        self.edit = QLineEdit(); self.edit.setPlaceholderText(channel_name)
        self.edit.textChanged.connect(self._on_text_changed)
        self.edit.returnPressed.connect(self._on_return)
        l.addWidget(self.edit)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                              QDialogButtonBox.StandardButton.Cancel)
        self._ok_btn = bb.button(QDialogButtonBox.StandardButton.Ok)
        self._ok_btn.setObjectName("DangerBtn")
        self._ok_btn.setText("Borrar"); self._ok_btn.setEnabled(False)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        l.addWidget(bb)

    def _on_text_changed(self, text):
        # Se compara normalizado: el nombre guardado lleva ’ en lugar de ' (ver
        # sanitize_channel_name) y si no, «Miki's» no se podía borrar nunca.
        self._ok_btn.setEnabled(
            sanitize_channel_name(text) == sanitize_channel_name(self._channel_name))

    def _on_return(self):
        if self._ok_btn.isEnabled(): self.accept()

# ======================================================================
# ADD CHANNEL DIALOG
# ======================================================================
class AddChannelDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Nuevo Canal"); self.setModal(True); self.setFixedWidth(380)
        l = QVBoxLayout(self); l.setContentsMargins(24, 24, 24, 24); l.setSpacing(16)
        lbl = QLabel("Nombre del nuevo canal:")
        lbl.setStyleSheet(f"font-weight: 700; color: {TEXT_MAIN};")
        l.addWidget(lbl)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Ej: Spotify, Discord, Navegador...")
        self.edit.returnPressed.connect(self.accept)
        l.addWidget(self.edit)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                              QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setObjectName("PrimaryBtn")
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        l.addWidget(bb)
    def get_name(self): return self.edit.text().strip()

# ======================================================================
# CHANNELS PAGE
# ======================================================================
class ChannelsPage(QWidget):
    add_channel_requested = pyqtSignal(str)
    reorder_requested = pyqtSignal(list)
    channel_eq_requested = pyqtSignal(str, list)

    def __init__(self, worker):
        super().__init__()
        self.worker = worker
        self.strips: Dict[str, ChannelStrip] = {}
        self._handles: Dict[QObject, str] = {}     # cabecera -> sink del canal
        self._drag: Optional[dict] = None
        self._pending_order: Optional[List[str]] = None
        self._pending_until = 0.0
        self._build_ui()

    def _build_ui(self):
        l = QVBoxLayout(self); l.setContentsMargins(30, 30, 30, 30); l.setSpacing(20)
        header = QHBoxLayout()
        t = QLabel("Mezclador de Canales"); t.setObjectName("PageTitle")
        header.addWidget(t); header.addStretch()
        b = QPushButton("+ Añadir Canal"); b.setObjectName("PrimaryBtn")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(self._on_add); header.addWidget(b)
        l.addLayout(header)
        self.scroll = scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.container = container = QWidget()
        container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.grid = QHBoxLayout(container)
        self.grid.setSpacing(16); self.grid.setContentsMargins(0, 0, 0, 0)
        self.btn_add_strip = QPushButton("+")
        self.btn_add_strip.setObjectName("AddStripBtn")
        self.btn_add_strip.setFixedWidth(STRIP_MIN_W)
        self.btn_add_strip.setMinimumHeight(STRIP_MIN_H)
        self.btn_add_strip.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.btn_add_strip.clicked.connect(self._on_add)
        self.grid.addWidget(self.btn_add_strip)
        self.grid.addStretch(1)
        scroll.setWidget(container)
        l.addWidget(scroll, 1)

    def _on_add(self):
        d = AddChannelDialog(self)
        if d.exec() == QDialog.DialogCode.Accepted:
            n = d.get_name()
            if n: self.add_channel_requested.emit(n)

    # ---------------- Orden ----------------
    def _layout_order(self) -> List[str]:
        res = []
        for i in range(self.grid.count()):
            it = self.grid.itemAt(i)
            w = it.widget() if it is not None else None
            if isinstance(w, ChannelStrip): res.append(w.sink_name)
        return res

    def _apply_order(self, ordered: List[str]):
        """Coloca las tiras en ese orden (sin destruirlas)."""
        for pos, sn in enumerate(ordered):
            w = self.strips[sn]
            if self.grid.indexOf(w) != pos:
                self.grid.removeWidget(w)
                self.grid.insertWidget(pos, w)

    # ---------------- Arrastrar para reordenar ----------------
    def eventFilter(self, obj, ev):
        sn = self._handles.get(obj)
        if sn is None: return False
        t = ev.type()
        if t == ev.Type.MouseButtonPress and ev.button() == Qt.MouseButton.LeftButton:
            self._drag = {"sn": sn, "x0": ev.globalPosition().x(), "active": False}
            return True
        if t == ev.Type.MouseMove and self._drag and self._drag["sn"] == sn:
            gx = ev.globalPosition().x()
            if not self._drag["active"]:
                if abs(gx - self._drag["x0"]) < QApplication.startDragDistance():
                    return False
                self._drag["active"] = True
                self.strips[sn].set_dragging(True)
                obj.setCursor(Qt.CursorShape.ClosedHandCursor)
            self._drag_to(sn, ev.globalPosition().toPoint())
            return True
        if t == ev.Type.MouseButtonRelease and self._drag and self._drag["sn"] == sn:
            active = self._drag["active"]; self._drag = None
            if active:
                obj.setCursor(Qt.CursorShape.OpenHandCursor)
                self.strips[sn].set_dragging(False)
                order = self._layout_order()
                self._pending_order = order
                self._pending_until = time.time() + 3.0
                self.reorder_requested.emit(order)
                return True
        return False

    def _drag_to(self, sn: str, global_pos):
        x = self.container.mapFromGlobal(global_pos).x()
        order = self._layout_order()
        others = [o for o in order if o != sn]
        # System siempre el primero: se cuenta cuántos canales (no System)
        # quedan a la izquierda del cursor
        fixed = [o for o in others if self.strips[o].is_system]
        movable = [o for o in others if not self.strips[o].is_system]
        before = sum(1 for o in movable if self.strips[o].geometry().center().x() < x)
        new_order = fixed + movable[:before] + [sn] + movable[before:]
        if new_order != order:
            self._apply_order(new_order)
        # Arrastrar cerca del borde desplaza la vista (muchos canales)
        vp = self.scroll.viewport()
        vx = vp.mapFromGlobal(global_pos).x()
        bar = self.scroll.horizontalScrollBar()
        if vx < 40: bar.setValue(bar.value() - 20)
        elif vx > vp.width() - 40: bar.setValue(bar.value() + 20)

    # ---------------- Estado ----------------
    @pyqtSlot(object)
    def on_state_updated(self, state):
        current = set(state.channels.keys())
        for sn in set(self.strips) - current:
            w = self.strips.pop(sn)
            self._handles.pop(w.drag_handle, None)
            if self._drag and self._drag["sn"] == sn: self._drag = None
            w.setParent(None); w.deleteLater()
        ordered = [sn for sn in state.channel_order if sn in current]
        ordered += sorted(sn for sn in current if sn not in ordered)
        if self._pending_order is not None:
            # Recién soltado: hasta que el worker lo confirme manda el orden local
            if ordered == self._pending_order or time.time() > self._pending_until:
                self._pending_order = None
            elif set(self._pending_order) == current:
                ordered = list(self._pending_order)
        for sn in ordered:
            if sn not in self.strips:
                strip = ChannelStrip(state.channels[sn])
                strip.volume_changed.connect(self.worker.set_volume)
                strip.mute_toggled.connect(self.worker.toggle_mute)
                strip.rename_requested.connect(self.worker.rename_channel)
                strip.delete_requested.connect(self.worker.remove_channel)
                strip.eq_requested.connect(self._open_eq)
                if not strip.is_system:
                    strip.drag_handle.installEventFilter(self)
                    self._handles[strip.drag_handle] = sn
                self.strips[sn] = strip
                self.grid.insertWidget(len(self._layout_order()), strip)
        if not (self._drag and self._drag["active"]) and self._layout_order() != ordered:
            self._apply_order(ordered)
        for sn in ordered:
            self.strips[sn].update_state(state.channels[sn])
            self.strips[sn].set_eq_state(state.channels[sn].eq, state.fx_supported)

    def _open_eq(self, sn: str):
        strip = self.strips.get(sn)
        if strip is None: return
        dlg = EqDialog(f"Ecualizador de «{strip._current_name}»", strip._eq, self)
        dlg.eq_changed.connect(lambda eq, sn=sn: self.channel_eq_requested.emit(sn, eq))
        dlg.exec()

    @pyqtSlot(dict)
    def on_peaks_updated(self, peaks: dict):
        for sn, level in peaks.items():
            strip = self.strips.get(sn)
            if strip: strip.set_peak(level)

# ======================================================================
# APPS PAGE
# ======================================================================
class DesktopIconIndex:
    """Encuentra el icono de una app como lo hace el menú de aplicaciones: por
    sus archivos .desktop (Icon=…) y buscando ese icono en todos los temas y
    en /usr/share/pixmaps. Hace falta porque muchas apps (Discord, por ejemplo)
    no mandan icono en su flujo de audio, se llaman distinto que su icono
    ("Discord" vs "discord") o solo lo instalan en pixmaps."""

    ICON_EXTS = (".png", ".svg", ".xpm")
    # Procesos auxiliares cuyo icono es el de su app principal
    ALIASES = {"steamwebhelper": "steam", "chrome": "google-chrome",
               "chromium-browser": "chromium", "spotify-launcher": "spotify"}

    def __init__(self):
        self._map: Optional[Dict[str, str]] = None
        self._normed: Dict[str, str] = {}
        self._names: List[tuple] = []
        self._built_at = 0.0
        self._file_cache: Dict[str, str] = {}

    @staticmethod
    def _data_dirs() -> List[str]:
        home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
        dirs = [home] + (os.environ.get("XDG_DATA_DIRS") or
                         "/usr/local/share:/usr/share").split(":")
        dirs += [os.path.expanduser("~/.local/share/flatpak/exports/share"),
                 "/var/lib/flatpak/exports/share", "/var/lib/snapd/desktop"]
        seen, res = set(), []
        for d in dirs:
            if d and d not in seen:
                seen.add(d); res.append(d)
        return res

    @staticmethod
    def _exec_names(exec_line: str) -> List[str]:
        toks = [t.strip('"\'') for t in exec_line.split()]
        toks = [t for t in toks if t and not t.startswith("%")]
        while toks and (toks[0] == "env" or ("=" in toks[0] and not toks[0].startswith("/"))):
            toks.pop(0)
        if not toks: return []
        names = [os.path.basename(toks[0])]
        if names[0] == "flatpak" and "run" in toks:
            run = toks[toks.index("run") + 1:]
            rest = [t for t in run if not t.startswith("-")]
            if rest: names.append(rest[0])
            # El ejecutable de dentro del Flatpak (es lo que sale en el flujo)
            for t in run:
                if t.startswith("--command="):
                    names.append(os.path.basename(t.split("=", 1)[1]))
        elif names[0] in ("wine", "wine64", "wine-stable", "start") or "wine" in names[0]:
            # Accesos de programas de Wine: el .exe/.lnk que lanzan
            for t in toks[1:]:
                base = re.split(r"[\\/]", t)[-1]
                if base.lower().endswith((".exe", ".lnk")):
                    names += [base, base[:-4]]
        elif names[0] in ("sh", "bash", "python3", "python", "java") and len(toks) > 1:
            names.append(os.path.basename(toks[-1]).rsplit(".", 1)[0])
        return [n for n in names if n not in ("flatpak", "sh", "bash", "env", "python3",
                                              "python", "java", "start", "wine", "wine64")]

    @staticmethod
    def norm(name: str) -> str:
        """Clave sin espacios, guiones ni mayúsculas: "Battle.net" = "battlenet"."""
        return re.sub(r"[^a-z0-9]", "", (name or "").lower())

    def _build(self):
        m: Dict[str, str] = {}
        normed: Dict[str, str] = {}
        names: List[tuple] = []            # (nombre normalizado, icono) para parecidos
        # Por ejecutable: varios .desktop pueden compartirlo (accesos a juegos de
        # Steam = "steam steam://…", paneles de Ajustes = "systemsettings kcm_…").
        # Gana el que lo lanza con menos argumentos: la app principal.
        by_exec: Dict[str, tuple] = {}     # clave -> (nº de argumentos, icono)
        for d in self._data_dirs():
            appdir = os.path.join(d, "applications")
            files = []
            # También subcarpetas (Wine guarda ahí los accesos de sus programas)
            for root, _dirs, fns in os.walk(appdir):
                if root.count(os.sep) - appdir.count(os.sep) > 4: continue
                files += [os.path.join(root, f) for f in fns if f.endswith(".desktop")]
            for path in sorted(files):
                fn = os.path.basename(path)
                try:
                    with open(path, encoding="utf-8", errors="replace") as f:
                        txt = f.read()
                except OSError:
                    continue
                entry = txt.split("[Desktop Entry]", 1)[-1].split("\n[", 1)[0]
                kv = {}
                for line in entry.splitlines():
                    k, sep, v = line.partition("=")
                    if sep and k.strip() in ("Icon", "Exec", "StartupWMClass", "Name", "NoDisplay"):
                        kv.setdefault(k.strip(), v.strip())
                icon = kv.get("Icon")
                if not icon: continue
                desktop_id = fn[:-len(".desktop")]
                last = desktop_id.rsplit(".", 1)[-1]
                keys = [desktop_id, kv.get("StartupWMClass", ""), kv.get("Name", "")]
                # "org.videolan.VLC" -> "vlc", pero no "Client" (com.spotify.Client)
                if last.lower() not in ("client", "desktop", "app", "launcher", "studio"):
                    keys.append(last)
                if "_" in desktop_id and "." not in desktop_id:      # snap: firefox_firefox
                    keys.append(desktop_id.split("_", 1)[1])
                for k in keys:
                    k = k.strip().lower()
                    if k: m.setdefault(k, icon)   # el primer directorio (usuario) manda
                    nk = self.norm(k)
                    if len(nk) >= 3: normed.setdefault(nk, icon)
                exec_line = kv.get("Exec", "")
                nargs = len([t for t in exec_line.split()[1:] if not t.startswith("%")])
                for k in self._exec_names(exec_line):
                    k = k.strip().lower()
                    if k and (k not in by_exec or nargs < by_exec[k][0]):
                        by_exec[k] = (nargs, icon)
                if kv.get("NoDisplay", "").lower() != "true":
                    names.append((self.norm(kv.get("Name", "")), icon))
        for k, (_n, icon) in by_exec.items():
            m.setdefault(k, icon)          # el nombre/id del .desktop manda sobre el ejecutable
            nk = self.norm(k)
            if len(nk) >= 3: normed.setdefault(nk, icon)
        self._map = m
        self._normed = normed
        self._names = names

    def icon_value_for(self, *names: str, fuzzy: bool = False) -> str:
        """Valor Icon= del .desktop que corresponde a alguno de los nombres
        (fuzzy: también parecidos, como último recurso)."""
        if self._map is None or time.time() - self._built_at > 300:
            # Se relee cada 5 min por si se instalan apps con KORVEX abierto
            self._build(); self._built_at = time.time()
        names = [n for n in names if n]
        names = [self.ALIASES.get(n.lower(), n) for n in names] + names
        for n in names:
            v = self._map.get(n.strip().lower())
            if v: return v
        if not fuzzy: return ""
        # Sin mayúsculas/espacios/guiones: "Battle.net Launcher" ~ "battlenetlauncher"
        for n in names:
            v = self._normed.get(self.norm(n))
            if v: return v
        # Último intento: una sola app del menú cuyo nombre empiece igual
        # ("Minecraft" -> "Minecraft Launcher"); si hay varias, no se adivina
        for n in names:
            nn = self.norm(n)
            if len(nn) < 4: continue
            hits = {icon for name, icon in self._names if name.startswith(nn)}
            if len(hits) == 1: return hits.pop()
        return ""

    def find_icon_file(self, icon: str) -> str:
        """Busca un nombre de icono como archivo: pixmaps, hicolor y cualquier
        tema instalado (para iconos que el tema actual no tiene)."""
        if not icon: return ""
        if icon in self._file_cache: return self._file_cache[icon]
        found = ""
        if os.path.isabs(icon):
            found = icon if os.path.isfile(icon) else ""
        else:
            import glob
            bases = [os.path.join(d, "icons") for d in self._data_dirs()] + \
                    [os.path.expanduser("~/.icons")]
            patterns = [os.path.join(d, "pixmaps", icon + e)
                        for d in self._data_dirs() for e in self.ICON_EXTS]
            patterns += [os.path.join(b, "hicolor", "*", "apps", icon + e)
                         for b in bases for e in self.ICON_EXTS]
            patterns += [os.path.join(b, "*", "*", "apps", icon + e)
                         for b in bases for e in (".svg", ".png")]
            for pat in patterns:
                hits = glob.glob(pat)
                if hits:
                    # el más grande (los nombres de carpeta llevan el tamaño)
                    hits.sort(key=lambda h: [int(x) for x in re.findall(r"/(\d+)x\d+/", h)] or [0],
                              reverse=True)
                    found = hits[0]; break
        self._file_cache[icon] = found
        return found


class AppVolumeWidget(QWidget):
    """Barra de volumen de una app con su vúmetro debajo y el porcentaje."""
    volume_changed = pyqtSignal(str, int)

    def __init__(self, app_key: str, volume: int):
        super().__init__()
        self.app_key = app_key
        self._dragging = False
        self._last_user_change = 0.0
        self._muted = False
        self._to_emit: Optional[int] = None
        self._emit_timer = QTimer(self); self._emit_timer.setSingleShot(True)
        self._emit_timer.setInterval(30); self._emit_timer.timeout.connect(self._flush)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("background: transparent;")
        row = QHBoxLayout(self); row.setContentsMargins(8, 0, 4, 0); row.setSpacing(10)
        col = QVBoxLayout(); col.setContentsMargins(0, 0, 0, 0); col.setSpacing(4)
        col.addStretch(1)
        self.slider = no_wheel(QSlider(Qt.Orientation.Horizontal))
        self.slider.setObjectName("AppFader")
        self.slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.slider.setRange(0, 100); self.slider.setValue(volume)
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider.sliderPressed.connect(lambda: setattr(self, "_dragging", True))
        self.slider.sliderReleased.connect(self._on_released)
        self.slider.valueChanged.connect(self._on_moved)
        self.meter = PeakMeter(width=4, horizontal=True)
        col.addWidget(self.slider); col.addWidget(self.meter)
        col.addStretch(1)
        row.addLayout(col, 1)
        self.lbl = QLabel(f"{volume}%"); self.lbl.setObjectName("AppVolValue")
        self.lbl.setFixedWidth(38)
        self.lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.lbl)

    def _on_moved(self, v):
        self._last_user_change = time.time()
        self.lbl.setText(f"{v}%")
        self._to_emit = v
        if not self._emit_timer.isActive(): self._emit_timer.start()

    def _on_released(self):
        self._dragging = False; self._last_user_change = time.time()
        self._flush()

    def _flush(self):
        self._emit_timer.stop()
        if self._to_emit is not None:
            v, self._to_emit = self._to_emit, None
            self.volume_changed.emit(self.app_key, v)

    def update_volume(self, volume: int, muted: bool):
        self._muted = muted
        if muted: self.meter.set_level(0.0)
        # Mientras lo mueves (y un segundo después) manda tu mano, no el sondeo
        if self._dragging or time.time() - self._last_user_change < 1.0: return
        # La barra llega al 100 %; si la app está más alta (pavucontrol permite
        # hasta el 150 %) el número muestra el valor real
        if self.slider.value() != min(volume, 100):
            self.slider.blockSignals(True); self.slider.setValue(min(volume, 100))
            self.slider.blockSignals(False)
        if self.lbl.text() != f"{volume}%":
            self.lbl.setText(f"{volume}%")

    def set_peak(self, level: float):
        self.meter.set_level(0.0 if self._muted else level)


class ProcessTable(QTableWidget):
    move_requested = pyqtSignal(str, str)   # (app_key, sink del canal)
    volume_requested = pyqtSignal(str, int)  # (app_key, volumen)
    mute_requested = pyqtSignal(str)         # app_key
    COL_ICON, COL_NAME, COL_VOL, COL_CHANNEL, COL_MUTE = range(5)
    UNROUTED_LABEL = "— Fuera del mezclador —"
    ENGINE_ICONS = {"chromium", "chromium-browser", "google-chrome", "chrome",
                    "electron", "org.chromium.chromium"}
    ENGINE_BINARIES = {"chromium", "chromium-browser", "chrome", "google-chrome",
                       "google-chrome-stable", "electron"}

    def __init__(self):
        super().__init__()
        self._icon_cache: Dict[str, QIcon] = {}
        self._generic_at: Dict[str, float] = {}
        self._desktop_icons = DesktopIconIndex()

        self.setColumnCount(5)
        self.setHorizontalHeaderLabels(["", "APLICACIÓN", "VOLUMEN", "CANAL DE AUDIO", ""])
        hh = self.horizontalHeader()
        for col, width in ((self.COL_ICON, 44), (self.COL_VOL, 230),
                           (self.COL_CHANNEL, 220), (self.COL_MUTE, 100)):
            hh.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
            self.setColumnWidth(col, width)
        hh.setSectionResizeMode(self.COL_NAME, QHeaderView.ResizeMode.Stretch)
        hh.setMinimumSectionSize(40)

        self.setIconSize(QSize(24, 24))
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setShowGrid(False)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        self.verticalHeader().setMinimumSectionSize(ROW_HEIGHT)
        self.horizontalHeader().setFixedHeight(44)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.rows_map: Dict[str, int] = {}
        self.combos: Dict[str, QComboBox] = {}
        self.vol_widgets: Dict[str, AppVolumeWidget] = {}
        self.mute_btns: Dict[str, QPushButton] = {}
        # Mensaje cuando no hay ninguna app sonando (si no, la tabla vacía
        # parece rota)
        self._empty_hint = QLabel("Aún no hay ninguna app con audio.\n"
                                  "Reproduce algo y aparecerá aquí.", self.viewport())
        self._empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_hint.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10.5pt;")
        self._empty_hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._empty_hint.setGeometry(self.viewport().rect())

    def _update_empty_hint(self):
        self._empty_hint.setVisible(self.rowCount() == 0)

    def _icon_from_name(self, name: str) -> QIcon:
        """Nombre de icono -> QIcon: tema actual (breeze, Adwaita…) y, si no
        lo tiene, el archivo en pixmaps / hicolor / otros temas."""
        if not name: return QIcon()
        if os.path.isabs(name):
            return QIcon(name) if os.path.isfile(name) else QIcon()
        for n in dict.fromkeys((name, name.lower())):
            ic = QIcon.fromTheme(n)
            if not ic.isNull(): return ic
        path = self._desktop_icons.find_icon_file(name) or \
               self._desktop_icons.find_icon_file(name.lower())
        return QIcon(path) if path else QIcon()

    def _get_icon_for(self, binary: str, icon_name: str, icon_path: str = "",
                      app_name: str = "", hints: tuple = ()) -> QIcon:
        key = icon_path or f"{binary}|{icon_name}|{app_name}|{'|'.join(hints)}"
        cached = self._icon_cache.get(key)
        if cached is not None:
            # Un icono genérico se vuelve a buscar a los 5 min (app recién instalada)
            if not (key in self._generic_at and time.time() - self._generic_at[key] > 300):
                return cached
        # Las apps Electron/Chromium (Sidra, Discord, Spotify web…) mandan el
        # icono del motor ("chromium-browser"), no el suyo: en ellas manda el
        # icono de su propio binario/.desktop y el del motor queda de último recurso.
        engine_icon = (icon_name or "").lower() in self.ENGINE_ICONS and \
            (binary or "").lower() not in self.ENGINE_BINARIES
        ic = QIcon(icon_path) if icon_path else QIcon()        # 1) Steam
        if ic.isNull() and not engine_icon:                    # 2) el que manda la app
            ic = self._icon_from_name(icon_name)
        names = (binary, *hints, app_name) + (() if engine_icon else (icon_name,))
        if ic.isNull():                                        # 3) su .desktop (lo que sale en el menú)
            ic = self._icon_from_name(self._desktop_icons.icon_value_for(*names))
        if ic.isNull() and binary:                             # 4) tu tema, por binario
            alias = DesktopIconIndex.ALIASES.get(binary.lower(), "")
            for n in dict.fromkeys(x for x in (binary, binary.lower(), alias) if x):
                ic = QIcon.fromTheme(n)
                if not ic.isNull(): break
        if ic.isNull():                                        # 5) .desktop parecido
            ic = self._icon_from_name(self._desktop_icons.icon_value_for(*names, fuzzy=True))
        if ic.isNull():                                        # 6) archivo por binario
            ic = self._icon_from_name(binary)
        if ic.isNull() and engine_icon:                        # 6b) el del motor
            ic = self._icon_from_name(icon_name)
        generic = ic.isNull()
        if generic:                                            # 7) genérico
            for c in ("application-x-executable", "application-default-icon"):
                ic = QIcon.fromTheme(c)
                if not ic.isNull(): break
            self._generic_at[key] = time.time()
        else:
            self._generic_at.pop(key, None)
        self._icon_cache[key] = ic
        return ic

    def update_state(self, state):
        current = {p.app_key for p in state.processes}
        gone = [k for k in self.rows_map if k not in current]
        # Borrar de abajo arriba: si no, cada removeRow desplaza las filas siguientes
        for row in sorted((self.rows_map[k] for k in gone), reverse=True):
            self.removeRow(row)
        for k in gone:
            self.combos.pop(k, None)
            self.vol_widgets.pop(k, None)
            self.mute_btns.pop(k, None)
        self.rows_map = {}
        for r in range(self.rowCount()):
            it = self.item(r, 0)
            if it is not None:
                key = it.data(Qt.ItemDataRole.UserRole)
                if key is not None: self.rows_map[key] = r
        # En el mismo orden que el Mezclador
        order = [sn for sn in state.channel_order if sn in state.channels]
        order += [sn for sn in state.channels if sn not in order]
        ch_map = {sn: state.channels[sn].name for sn in order}
        for proc in state.processes:
            row = self.rows_map.get(proc.app_key)
            if row is None:
                row = self.rowCount(); self.insertRow(row)
                self.rows_map[proc.app_key] = row
                self._setup_row(row, proc.app_key, ch_map)
            self._update_row(row, proc, ch_map)
        self._update_empty_hint()

    def _setup_row(self, row, app_key, ch_map):
        it0 = QTableWidgetItem()
        it0.setData(Qt.ItemDataRole.UserRole, app_key)
        it0.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        self.setItem(row, 0, it0)

        it1 = QTableWidgetItem()
        it1.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        f = it1.font(); f.setBold(True); it1.setFont(f)
        self.setItem(row, 1, it1)

        vw = AppVolumeWidget(app_key, 100)
        vw.volume_changed.connect(self.volume_requested)
        self.setCellWidget(row, self.COL_VOL, vw)
        self.vol_widgets[app_key] = vw

        combo = no_wheel(QComboBox())
        combo.setProperty("app_key", app_key)
        self._fill_combo(combo, ch_map, unrouted=False)
        combo.setMinimumHeight(32); combo.setMaximumHeight(34)
        combo.currentIndexChanged.connect(self._on_combo_changed)
        self.setCellWidget(row, self.COL_CHANNEL, self._centered(combo, 8, expand=True))
        self.combos[app_key] = combo

        btn = QPushButton("MUTE"); btn.setObjectName("AppMuteBtn")
        btn.setCheckable(True); btn.setFixedSize(64, 28)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setToolTip("Silenciar solo esta app")
        btn.clicked.connect(lambda _c=False, k=app_key: self.mute_requested.emit(k))
        self.setCellWidget(row, self.COL_MUTE, self._centered(btn, 0))
        self.mute_btns[app_key] = btn

    @staticmethod
    def _centered(w: QWidget, hmargin: int, expand: bool = False) -> QWidget:
        """Envoltorio para centrar un control en vertical dentro de la fila
        (y, con expand, que ocupe todo el ancho de la columna)."""
        box = QWidget(); box.setStyleSheet("background: transparent;")
        l = QHBoxLayout(box); l.setContentsMargins(hmargin, 0, hmargin, 0)
        if expand:
            l.addWidget(w, 1, Qt.AlignmentFlag.AlignVCenter)
        else:
            l.setAlignment(Qt.AlignmentFlag.AlignCenter); l.addWidget(w)
        return box

    def set_peaks(self, peaks: dict):
        for key, level in peaks.items():
            if key.startswith("app:"):
                w = self.vol_widgets.get(key[4:])
                if w is not None: w.set_peak(level)

    def _update_row(self, row, proc, ch_map):
        it0, it1 = self.item(row, 0), self.item(row, 1)
        # Icono y textos solo cuando cambian (esto corre 4 veces por segundo)
        icon_key = (proc.binary, proc.icon_name, proc.icon_path, proc.name, proc.icon_hints)
        if it0.data(Qt.ItemDataRole.UserRole + 1) != icon_key:
            it0.setIcon(self._get_icon_for(proc.binary, proc.icon_name,
                                           proc.icon_path, proc.name, proc.icon_hints))
            it0.setData(Qt.ItemDataRole.UserRole + 1, icon_key)
            it0.setToolTip(proc.name)
        if it1.text() != proc.name:
            it1.setText(proc.name)
        tip = [proc.name]
        if proc.app_key.startswith("steam:"):
            tip.append(f"Steam · AppID {proc.app_key.split(':', 1)[1]}")
        if proc.binary and proc.binary.lower() != proc.name.lower():
            tip.append(f"Proceso: {proc.binary}")
        if proc.stream_count > 1:
            tip.append(f"{proc.stream_count} flujos de audio agrupados"
                       + (" (en canales distintos)" if proc.mixed_channels else ""))
        tip = "\n".join(tip)
        if it1.toolTip() != tip:
            it1.setToolTip(tip)

        vw = self.vol_widgets.get(proc.app_key)
        if vw is not None: vw.update_volume(proc.volume, proc.mute)
        btn = self.mute_btns.get(proc.app_key)
        if btn is not None and btn.isChecked() != proc.mute:
            btn.blockSignals(True); btn.setChecked(proc.mute)
            btn.setText("MUTED" if proc.mute else "MUTE"); btn.blockSignals(False)

        combo = self.combos.get(proc.app_key)
        if combo is not None and not combo.view().isVisible():
            # Si la app suena directamente en un dispositivo físico (no en un canal
            # korvex_ch_*), se muestra así en vez de fingir un canal que no es.
            unrouted = proc.current_channel_sink_name not in ch_map
            current_keys = [combo.itemData(i) for i in range(combo.count())]
            new_keys = ([""] if unrouted else []) + list(ch_map.keys())
            if current_keys != new_keys:
                self._fill_combo(combo, ch_map, unrouted)
            target = "" if unrouted else proc.current_channel_sink_name
            t_idx = combo.findData(target)
            if t_idx >= 0 and t_idx != combo.currentIndex():
                combo.blockSignals(True); combo.setCurrentIndex(t_idx); combo.blockSignals(False)

    def _fill_combo(self, combo: QComboBox, ch_map, unrouted: bool):
        combo.blockSignals(True); combo.clear()
        if unrouted:
            combo.addItem(self.UNROUTED_LABEL, "")
            item = combo.model().item(0)
            if item is not None:
                item.setEnabled(False)  # no se puede elegir, solo informa
                item.setForeground(QBrush(QColor(TEXT_MUTED)))
        for sn, name in ch_map.items(): combo.addItem(name, sn)
        combo.blockSignals(False)

    def _on_combo_changed(self, idx):
        combo = self.sender()
        if combo is None: return
        key = combo.property("app_key")
        sn = combo.itemData(idx)
        if key and sn: self.move_requested.emit(key, sn)

class AppsPage(QWidget):
    def __init__(self, worker):
        super().__init__()
        self.worker = worker
        l = QVBoxLayout(self); l.setContentsMargins(30, 30, 30, 30); l.setSpacing(20)
        h = QHBoxLayout()
        t = QLabel("Aplicaciones"); t.setObjectName("PageTitle")
        h.addWidget(t); h.addStretch()
        hint = QLabel("Volumen y canal de cada app")
        hint.setObjectName("SubTitle"); h.addWidget(hint)
        l.addLayout(h)
        self.table = ProcessTable()
        self.table.move_requested.connect(self.worker.move_app)
        self.table.volume_requested.connect(self.worker.set_app_volume)
        self.table.mute_requested.connect(self.worker.toggle_app_mute)
        l.addWidget(self.table, 1)

    @pyqtSlot(object)
    def on_state_updated(self, state):
        self.table.update_state(state)

    @pyqtSlot(dict)
    def on_peaks_updated(self, peaks: dict):
        self.table.set_peaks(peaks)

# ======================================================================
# OUTPUT PAGE
# ======================================================================
class LabeledSlider(QWidget):
    """Fila «Etiqueta ━━━●━━ 80 %» que avisa al soltar (no en cada píxel)."""
    committed = pyqtSignal(int)

    def __init__(self, label: str, lo: int, hi: int, step: int, unit: str,
                 live: bool = False, signed: bool = False, stretch: bool = True):
        super().__init__()
        self._step, self._unit, self._signed = step, unit, signed
        self._last_user = 0.0
        # live: también avisa mientras arrastras (como mucho cada 120 ms)
        self._live_timer: Optional[QTimer] = None
        if live:
            self._live_timer = QTimer(self); self._live_timer.setSingleShot(True)
            self._live_timer.setInterval(120); self._live_timer.timeout.connect(self._commit)
        self.setStyleSheet("background: transparent;")
        row = QHBoxLayout(self); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(12)
        lbl = QLabel(label); lbl.setObjectName("SettingHint"); lbl.setFixedWidth(70)
        self.slider = no_wheel(QSlider(Qt.Orientation.Horizontal))
        self.slider.setObjectName("AppFader")
        self.slider.setRange(lo // step, hi // step); self.slider.setMaximumWidth(340)
        self.value_lbl = QLabel(""); self.value_lbl.setObjectName("AppVolValue")
        self.value_lbl.setFixedWidth(60)
        row.addWidget(lbl); row.addWidget(self.slider, 1); row.addWidget(self.value_lbl)
        if stretch: row.addStretch()
        else: self.slider.setFixedWidth(340)
        self.slider.valueChanged.connect(self._on_changed)
        self.slider.sliderReleased.connect(self._commit)

    def _fmt(self, v: int) -> str:
        n = v * self._step
        return f"{n:+d} {self._unit}" if self._signed and n else f"{n} {self._unit}"

    def _on_changed(self, v):
        self._last_user = time.time()
        self.value_lbl.setText(self._fmt(v))
        if not self.slider.isSliderDown(): self._commit()
        elif self._live_timer is not None and not self._live_timer.isActive():
            self._live_timer.start()

    def _commit(self):
        self._last_user = time.time()
        self.committed.emit(self.slider.value() * self._step)

    def set_value(self, value, force: bool = False):
        if not force and (self.slider.isSliderDown() or time.time() - self._last_user < 1.5):
            return
        v = int(round(value / self._step))
        if v != self.slider.value():
            self.slider.blockSignals(True); self.slider.setValue(v); self.slider.blockSignals(False)
        self.value_lbl.setText(self._fmt(v))

    def value(self) -> int:
        return self.slider.value() * self._step


class OutputPage(QWidget):
    set_output_requested = pyqtSignal(str)
    second_output_requested = pyqtSignal(bool, str)
    second_volume_requested = pyqtSignal(int)
    delay_requested = pyqtSignal(str, int)          # ("main"|"second", ms)
    route_requested = pyqtSignal(str, str)          # (sink del canal, ruta)
    ROUTE_LABELS = (("both", "Las dos salidas"), ("main", "Solo la principal"),
                    ("second", "Solo la segunda"))

    def __init__(self, worker):
        super().__init__()
        self.worker = worker
        self._route_combos: Dict[str, QComboBox] = {}
        self._route_rows: Dict[str, QWidget] = {}
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget(); scroll.setWidget(body); outer.addWidget(scroll)
        l = QVBoxLayout(body); l.setContentsMargins(40, 40, 40, 40); l.setSpacing(20)
        l.setAlignment(Qt.AlignmentFlag.AlignTop)
        t = QLabel("Salida Maestra (Hardware)"); t.setObjectName("PageTitle"); l.addWidget(t)
        s = QLabel("Selecciona el dispositivo físico. Solo hay que configurarlo una vez.")
        s.setObjectName("SubTitle"); s.setWordWrap(True); l.addWidget(s)

        # ---- Salida principal ----
        self.combo = no_wheel(QComboBox()); self.combo.setFixedHeight(46)
        self.combo.setStyleSheet(
            f"font-size: 11pt; font-weight: bold; background-color: {PANEL_BG};")
        # activated (y no currentIndexChanged): también salta al elegir el
        # elemento que ya se ve seleccionado, p. ej. para fijar el respaldo.
        self.combo.activated.connect(self._on_change)
        l.addWidget(self.combo)
        self.lbl_fallback = QLabel()
        self.lbl_fallback.setObjectName("DangerWarn"); self.lbl_fallback.setWordWrap(True)
        self.lbl_fallback.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_fallback.hide(); l.addWidget(self.lbl_fallback)
        self.main_delay = LabeledSlider("Retardo", 0, 500, 10, "ms")
        self.main_delay.committed.connect(lambda ms: self.delay_requested.emit("main", ms))
        l.addWidget(self.main_delay)

        # ---- Segunda salida ----
        card = QFrame(); card.setObjectName("ChannelStrip")
        cl = QVBoxLayout(card); cl.setContentsMargins(24, 20, 24, 20); cl.setSpacing(10)
        lbl = QLabel("Segunda salida"); lbl.setObjectName("SettingLabel"); cl.addWidget(lbl)
        hint = QLabel("Saca el sonido por dos dispositivos a la vez (p. ej. dos auriculares, o "
                      "auriculares y altavoces). Abajo eliges qué canales van a cada uno.")
        hint.setObjectName("SettingHint"); hint.setWordWrap(True); cl.addWidget(hint)
        self.chk_second = QCheckBox("Activar la segunda salida")
        self.chk_second.toggled.connect(self._on_second_toggled)
        cl.addWidget(self.chk_second)
        self.second_box = QWidget(); self.second_box.setStyleSheet("background: transparent;")
        sb = QVBoxLayout(self.second_box); sb.setContentsMargins(0, 4, 0, 0); sb.setSpacing(10)
        self.combo2 = no_wheel(QComboBox()); self.combo2.setFixedHeight(40)
        self.combo2.activated.connect(self._on_second_device)
        sb.addWidget(self.combo2)
        self.second_volume = LabeledSlider("Volumen", 0, 100, 1, "%")
        self.second_volume.committed.connect(self.second_volume_requested)
        sb.addWidget(self.second_volume)
        self.second_delay = LabeledSlider("Retardo", 0, 500, 10, "ms")
        self.second_delay.committed.connect(lambda ms: self.delay_requested.emit("second", ms))
        sb.addWidget(self.second_delay)
        self.lbl_delay_hint = QLabel(
            "Si una salida suena por detrás de la otra (los Bluetooth suelen ir unos 200 ms "
            "tarde), dale retardo a la que va adelantada hasta que suenen a la vez.")
        self.lbl_delay_hint.setObjectName("SettingHint"); self.lbl_delay_hint.setWordWrap(True)
        sb.addWidget(self.lbl_delay_hint)
        self.lbl_second_warn = QLabel(); self.lbl_second_warn.setObjectName("DangerWarn")
        self.lbl_second_warn.setWordWrap(True); self.lbl_second_warn.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_second_warn.hide(); sb.addWidget(self.lbl_second_warn)
        cl.addWidget(self.second_box)
        l.addWidget(card)

        # ---- Salida por canal ----
        self.routes_card = QFrame(); self.routes_card.setObjectName("ChannelStrip")
        rl = QVBoxLayout(self.routes_card); rl.setContentsMargins(24, 20, 24, 20); rl.setSpacing(10)
        lbl = QLabel("Salida por canal"); lbl.setObjectName("SettingLabel"); rl.addWidget(lbl)
        h = QLabel("Por ejemplo: la música solo por los altavoces y el juego y Discord por "
                   "los auriculares. «KORVEX Master Mix» (lo que captura OBS) lleva lo que "
                   "va a la salida principal.")
        h.setObjectName("SettingHint"); h.setWordWrap(True); rl.addWidget(h)
        self.routes_layout = QVBoxLayout(); self.routes_layout.setSpacing(8)
        rl.addLayout(self.routes_layout)
        l.addWidget(self.routes_card)

        info = QFrame(); info.setObjectName("ChannelStrip")
        il = QVBoxLayout(info); il.setContentsMargins(24, 20, 24, 20)
        lab = QLabel("ℹ️  Asigna cada app a un canal desde la pestaña Aplicaciones.")
        lab.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10pt; line-height: 1.4;")
        lab.setWordWrap(True); il.addWidget(lab)
        l.addWidget(info)
        self._second_ui(False, False)

    def _second_ui(self, enabled: bool, delay_supported: bool):
        self._delay_supported = delay_supported
        self.second_box.setVisible(enabled)
        self.routes_card.setVisible(enabled)
        self.main_delay.setVisible(enabled and delay_supported)
        self.second_delay.setVisible(delay_supported)
        self.lbl_delay_hint.setVisible(delay_supported)

    @staticmethod
    def _fill(combo: QComboBox, items: list):
        current = [(combo.itemText(i), combo.itemData(i)) for i in range(combo.count())]
        if items != current:
            combo.clear()
            for desc, name in items: combo.addItem(desc, name)

    @pyqtSlot(object)
    def on_state_updated(self, state):
        # Solo se reconstruye si cambia la lista de dispositivos: rehacerla cada
        # 250 ms cerraba/reiniciaba el desplegable mientras lo tenías abierto.
        items = [(s["description"], s["name"]) for s in state.physical_sinks]
        if not self.combo.view().isVisible():
            self.combo.blockSignals(True)
            cd = self.combo.currentData()
            self._fill(self.combo, items)
            idx = self.combo.findData(state.current_output_sink)
            if idx < 0 and cd: idx = self.combo.findData(cd)
            if idx < 0 and self.combo.count() > 0: idx = 0
            if idx >= 0 and idx != self.combo.currentIndex():
                self.combo.setCurrentIndex(idx)
            self.combo.blockSignals(False)
        pref = state.preferred_output_sink
        if pref and state.current_output_sink and pref != state.current_output_sink:
            name = state.preferred_output_desc or (
                "Bluetooth" if pref.startswith("bluez_") else pref)
            self.lbl_fallback.setText(
                f"⚠️  Tu salida guardada ({name}) no está conectada. Mientras tanto suena por "
                f"«{self.combo.currentText()}»; volverá sola al conectarla. "
                f"Si prefieres quedarte con esta, elígela en la lista.")
            self.lbl_fallback.show()
        elif not state.current_output_sink:
            self.lbl_fallback.setText("⚠️  No hay ningún dispositivo de salida conectado.")
            self.lbl_fallback.show()
        else:
            self.lbl_fallback.hide()

        sc = state.second_output or {}
        enabled = bool(sc.get("enabled"))
        if self.chk_second.isChecked() != enabled:
            self.chk_second.blockSignals(True); self.chk_second.setChecked(enabled)
            self.chk_second.blockSignals(False)
        self._second_ui(enabled, state.delay_supported)
        self.main_delay.set_value(state.main_delay_ms)
        if not enabled: return
        # Segunda salida: cualquier dispositivo menos el principal
        main = state.preferred_output_sink or state.current_output_sink
        items2 = [(d, n) for d, n in items if n != main]
        sink2 = sc.get("sink", "")
        if sink2 and sink2 not in [n for _, n in items2]:
            items2.append((f"{sc.get('desc') or sink2} (no conectada)", sink2))
        if not self.combo2.view().isVisible():
            self.combo2.blockSignals(True)
            self._fill(self.combo2, items2)
            idx = self.combo2.findData(sink2)
            if idx >= 0 and idx != self.combo2.currentIndex(): self.combo2.setCurrentIndex(idx)
            self.combo2.blockSignals(False)
        self.second_volume.set_value(sc.get("volume", 100))
        self.second_delay.set_value(sc.get("delay_ms", 0))
        if not sink2:
            self.lbl_second_warn.setText("Elige el dispositivo de la segunda salida.")
            self.lbl_second_warn.show()
        elif not sc.get("active"):
            self.lbl_second_warn.setText(
                "⚠️  La segunda salida no está conectada"
                + (" (o es la misma que la principal)." if sink2 == state.current_output_sink else ".")
                + " Sonará en cuanto lo esté.")
            self.lbl_second_warn.show()
        else:
            self.lbl_second_warn.hide()
        self._update_routes(state)

    def _update_routes(self, state):
        order = [sn for sn in state.channel_order if sn in state.channels]
        for sn in [sn for sn in self._route_rows if sn not in order]:
            w = self._route_rows.pop(sn); self._route_combos.pop(sn, None)
            w.setParent(None); w.deleteLater()
        for pos, sn in enumerate(order):
            ci = state.channels[sn]
            row = self._route_rows.get(sn)
            if row is None:
                row = QWidget(); row.setStyleSheet("background: transparent;")
                hl = QHBoxLayout(row); hl.setContentsMargins(0, 0, 0, 0); hl.setSpacing(12)
                name = QLabel(); name.setTextFormat(Qt.TextFormat.PlainText)
                name.setFixedWidth(160); name.setObjectName("RouteName")
                combo = no_wheel(QComboBox()); combo.setFixedWidth(240)
                for key, text in self.ROUTE_LABELS: combo.addItem(text, key)
                combo.setProperty("sink", sn)
                combo.activated.connect(self._on_route)
                hl.addWidget(name); hl.addWidget(combo); hl.addStretch()
                self._route_rows[sn] = row; self._route_combos[sn] = combo
            if self.routes_layout.indexOf(row) != pos:
                self.routes_layout.removeWidget(row); self.routes_layout.insertWidget(pos, row)
            name = row.findChild(QLabel, "RouteName")
            if name.text() != ci.name: name.setText(ci.name)
            combo = self._route_combos[sn]
            if not combo.view().isVisible():
                idx = combo.findData(ci.route)
                if idx >= 0 and idx != combo.currentIndex():
                    combo.blockSignals(True); combo.setCurrentIndex(idx); combo.blockSignals(False)

    def _on_change(self, idx):
        if idx >= 0: self.set_output_requested.emit(self.combo.itemData(idx))

    def _on_second_toggled(self, on: bool):
        sink = self.combo2.currentData() or ""
        if on and not sink:
            # Primera vez: la primera salida que no sea la principal
            main = self.combo.currentData()
            sink = next((self.combo.itemData(i) for i in range(self.combo.count())
                         if self.combo.itemData(i) != main), "")
        # (no preguntar isVisible(): con la caja oculta siempre da False y los
        # retardos desaparecían un instante)
        self._second_ui(on, getattr(self, "_delay_supported", False))
        self.second_output_requested.emit(on, sink)

    def _on_second_device(self, idx):
        if idx >= 0: self.second_output_requested.emit(True, self.combo2.itemData(idx))

    def _on_route(self, idx):
        combo = self.sender()
        if combo is not None and idx >= 0:
            self.route_requested.emit(combo.property("sink"), combo.itemData(idx))

# ======================================================================
# MIC PAGE
# ======================================================================
class MicPage(QWidget):
    """Micrófono: KORVEX lo pasa por un ecualizador (y, si quieres, un cambio
    de tono) y lo ofrece como «KORVEX Mic» para Discord, OBS, etc."""
    mic_changed = pyqtSignal(dict)
    PRESETS = (("Plano", [0, 0, 0]), ("Voz de radio", [5, -2, 3]),
               ("Más clara", [-3, 2, 5]), ("Más grave", [6, 0, -3]))

    def __init__(self):
        super().__init__()
        self._muted = False
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget(); scroll.setWidget(body); outer.addWidget(scroll)
        l = QVBoxLayout(body); l.setContentsMargins(40, 40, 40, 40); l.setSpacing(20)
        l.setAlignment(Qt.AlignmentFlag.AlignTop)
        t = QLabel("Micrófono"); t.setObjectName("PageTitle"); l.addWidget(t)
        s = QLabel("Tu micro con ecualizador y cambio de voz. En Discord, OBS o cualquier app "
                   "elige «KORVEX Mic» como micrófono.")
        s.setObjectName("SubTitle"); s.setWordWrap(True); l.addWidget(s)

        # ---- Micro ----
        card, cl = self._card("KORVEX Mic")
        self.chk_enable = QCheckBox("Activar KORVEX Mic")
        self.chk_enable.toggled.connect(lambda on: self.mic_changed.emit({"enabled": on}))
        cl.addWidget(self.chk_enable)
        self.box = QWidget(); self.box.setStyleSheet("background: transparent;")
        bl = QVBoxLayout(self.box); bl.setContentsMargins(0, 4, 0, 0); bl.setSpacing(10)
        self.combo = no_wheel(QComboBox()); self.combo.setFixedHeight(40)
        self.combo.activated.connect(
            lambda i: self.mic_changed.emit({"source": self.combo.itemData(i)}) if i >= 0 else None)
        bl.addWidget(self.combo)
        vrow = QHBoxLayout(); vrow.setSpacing(12)
        self.vol = LabeledSlider("Volumen", 0, 100, 1, "%", live=True, stretch=False)
        self.vol.committed.connect(lambda v: self.mic_changed.emit({"volume": v}))
        self.btn_mute = QPushButton("MUTE"); self.btn_mute.setObjectName("AppMuteBtn")
        self.btn_mute.setCheckable(True); self.btn_mute.setFixedSize(64, 28)
        self.btn_mute.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mute.clicked.connect(lambda c: self.mic_changed.emit({"mute": c}))
        vrow.addWidget(self.vol); vrow.addWidget(self.btn_mute); vrow.addStretch()
        bl.addLayout(vrow)
        self.meter = PeakMeter(width=6, horizontal=True); self.meter.setMaximumWidth(500)
        bl.addWidget(self.meter)
        cl.addWidget(self.box)
        self.lbl_status = QLabel(""); self.lbl_status.setObjectName("SettingHint")
        self.lbl_status.setWordWrap(True); self.lbl_status.setTextFormat(Qt.TextFormat.PlainText)
        cl.addWidget(self.lbl_status)
        l.addWidget(card)

        # ---- Ecualizador de voz ----
        self.eq_card, el = self._card("Ecualizador de voz")
        prow = QHBoxLayout(); prow.setSpacing(12)
        lp = QLabel("Estilo"); lp.setObjectName("SettingHint"); lp.setFixedWidth(70)
        self.presets = no_wheel(QComboBox()); self.presets.setFixedWidth(220)
        for name, _eq in self.PRESETS: self.presets.addItem(name)
        self.presets.addItem("Personalizado")
        self.presets.activated.connect(self._on_preset)
        prow.addWidget(lp); prow.addWidget(self.presets); prow.addStretch()
        el.addLayout(prow)
        self.eq = []
        for name in EqDialog.BAND_NAMES:
            ls = LabeledSlider(name, -EQ_MAX_DB, EQ_MAX_DB, 1, "dB", live=True, signed=True)
            ls.committed.connect(lambda _v: self._emit_eq())
            el.addWidget(ls); self.eq.append(ls)
        l.addWidget(self.eq_card)

        # ---- Cambio de voz ----
        self.pitch_card, pl = self._card("Cambio de voz")
        h = QLabel("Sube o baja el tono de tu voz (en semitonos). En 0 no se aplica nada.")
        h.setObjectName("SettingHint"); h.setWordWrap(True); pl.addWidget(h)
        self.pitch = LabeledSlider("Tono", -12, 12, 1, "st", live=True, signed=True)
        self.pitch.committed.connect(lambda v: self.mic_changed.emit({"pitch": float(v)}))
        pl.addWidget(self.pitch)
        self.lbl_pitch = QLabel("Para cambiar el tono instala el paquete rubberband-ladspa "
                                "(sudo apt install rubberband-ladspa).")
        self.lbl_pitch.setObjectName("SettingHint"); self.lbl_pitch.setWordWrap(True)
        pl.addWidget(self.lbl_pitch)
        l.addWidget(self.pitch_card)

        # ---- Oírse ----
        self.mon_card, ml = self._card("Oírme")
        self.chk_monitor = QCheckBox("Oírme por la salida principal")
        self.chk_monitor.toggled.connect(lambda on: self.mic_changed.emit({"monitor": on}))
        ml.addWidget(self.chk_monitor)
        h = QLabel("Para comprobar cómo suenas. Con altavoces puede acoplarse (pitido): "
                   "mejor con auriculares.")
        h.setObjectName("SettingHint"); h.setWordWrap(True); ml.addWidget(h)
        l.addWidget(self.mon_card)

    @staticmethod
    def _card(title: str):
        card = QFrame(); card.setObjectName("ChannelStrip")
        cl = QVBoxLayout(card); cl.setContentsMargins(24, 20, 24, 20); cl.setSpacing(10)
        lbl = QLabel(title); lbl.setObjectName("SettingLabel"); cl.addWidget(lbl)
        return card, cl

    def _emit_eq(self):
        vals = [float(s.value()) for s in self.eq]
        self._select_preset(vals)
        self.mic_changed.emit({"eq": vals})

    def _on_preset(self, idx):
        if 0 <= idx < len(self.PRESETS):
            vals = [float(g) for g in self.PRESETS[idx][1]]
            for s, g in zip(self.eq, vals): s.set_value(g, force=True)
            self.mic_changed.emit({"eq": vals})

    def _select_preset(self, vals):
        idx = next((i for i, (_n, eq) in enumerate(self.PRESETS)
                    if [float(g) for g in eq] == [float(v) for v in vals]), len(self.PRESETS))
        if idx != self.presets.currentIndex() and not self.presets.view().isVisible():
            self.presets.setCurrentIndex(idx)

    @staticmethod
    def _set_checked(chk: QCheckBox, on: bool):
        if chk.isChecked() != on:
            chk.blockSignals(True); chk.setChecked(on); chk.blockSignals(False)

    @pyqtSlot(object)
    def on_state_updated(self, state):
        m = state.mic or {}
        enabled = bool(m.get("enabled"))
        self._set_checked(self.chk_enable, enabled)
        self.chk_enable.setEnabled(state.fx_supported)
        for w in (self.box, self.eq_card, self.pitch_card, self.mon_card):
            w.setVisible(enabled and state.fx_supported)
        if not state.fx_supported:
            self.lbl_status.setText("Necesita PipeWire (con pw-cli) para procesar el micro.")
        elif enabled and not state.sources:
            self.lbl_status.setText("⚠️  No hay ningún micrófono conectado.")
        elif enabled and not m.get("active"):
            self.lbl_status.setText("Preparando KORVEX Mic…")
        elif enabled:
            self.lbl_status.setText("✓  «KORVEX Mic» está listo: elígelo como micrófono en tus apps.")
        else:
            self.lbl_status.setText("")
        if not enabled: return
        items = [(d["description"], d["name"]) for d in state.sources]
        if m.get("source") and m["source"] not in [n for _d, n in items]:
            items.append((f"{m.get('desc') or m['source']} (no conectado)", m["source"]))
        if not self.combo.view().isVisible():
            cur = [(self.combo.itemText(i), self.combo.itemData(i)) for i in range(self.combo.count())]
            self.combo.blockSignals(True)
            if cur != items:
                self.combo.clear()
                for d, n in items: self.combo.addItem(d, n)
            i = self.combo.findData(m.get("source", ""))
            if i >= 0 and i != self.combo.currentIndex(): self.combo.setCurrentIndex(i)
            self.combo.blockSignals(False)
        self.vol.set_value(m.get("volume", 100))
        self._muted = bool(m.get("mute"))
        if self.btn_mute.isChecked() != self._muted:
            self.btn_mute.setChecked(self._muted)
        self.btn_mute.setText("MUTED" if self._muted else "MUTE")
        eq = m.get("eq") or [0, 0, 0]
        if not any(s.slider.isSliderDown() for s in self.eq):
            for s, g in zip(self.eq, eq): s.set_value(g)
            self._select_preset(eq)
        self.pitch.set_value(m.get("pitch", 0))
        self.pitch.setEnabled(state.pitch_supported)
        self.lbl_pitch.setVisible(not state.pitch_supported)
        self._set_checked(self.chk_monitor, bool(m.get("monitor")))

    @pyqtSlot(dict)
    def on_peaks_updated(self, peaks: dict):
        if "mic" in peaks:
            self.meter.set_level(0.0 if self._muted else peaks["mic"])

# ======================================================================
# SETTINGS PAGE
# ======================================================================
class SettingsPage(QWidget):
    prefs_changed = pyqtSignal()
    volume_cap_changed = pyqtSignal(int)        # 0 = sin tope
    shortcuts_toggled = pyqtSignal(bool)
    check_updates_requested = pyqtSignal()
    ducking_changed = pyqtSignal(dict)

    def __init__(self, tray_available: bool = False, volume_cap: int = 0,
                 shortcuts_available: bool = False):
        super().__init__()
        self._tray_available = tray_available
        self._volume_cap = volume_cap
        self._shortcuts_available = shortcuts_available
        self._build_ui()

    def _build_ui(self):
        # Con scroll por si la ventana es baja: así ninguna tarjeta se aplasta
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget(); scroll.setWidget(body); outer.addWidget(scroll)
        l = QVBoxLayout(body); l.setContentsMargins(40, 40, 40, 40); l.setSpacing(20)
        l.setAlignment(Qt.AlignmentFlag.AlignTop)
        t = QLabel("Ajustes"); t.setObjectName("PageTitle"); l.addWidget(t)
        card = QFrame(); card.setObjectName("ChannelStrip")
        cl = QVBoxLayout(card); cl.setContentsMargins(24, 20, 24, 20); cl.setSpacing(8)
        lbl_title = QLabel("Iniciar con el sistema"); lbl_title.setObjectName("SettingLabel")
        cl.addWidget(lbl_title)
        lbl_hint = QLabel("Si se activa, KORVEX Audio Console se lanzará al iniciar sesión "
                          "(crea un .desktop en ~/.config/autostart).")
        lbl_hint.setObjectName("SettingHint"); lbl_hint.setWordWrap(True)
        cl.addWidget(lbl_hint)
        self.chk_autostart = QCheckBox("Activar autostart")
        self.chk_autostart.setChecked(is_autostart_enabled())
        self.chk_autostart.stateChanged.connect(self._on_autostart_toggled)
        cl.addWidget(self.chk_autostart)
        l.addWidget(card)
        l.addWidget(self._build_tray_card())
        l.addWidget(self._build_safety_card())
        l.addWidget(self._build_ducking_card())
        l.addWidget(self._build_shortcuts_card())
        l.addWidget(self._build_updates_card())
        l.addWidget(self._build_about_card())
        l.addStretch()

    @staticmethod
    def _card(title: str, hint: str):
        card = QFrame(); card.setObjectName("ChannelStrip")
        cl = QVBoxLayout(card); cl.setContentsMargins(24, 20, 24, 20); cl.setSpacing(8)
        lbl = QLabel(title); lbl.setObjectName("SettingLabel"); cl.addWidget(lbl)
        h = QLabel(hint); h.setObjectName("SettingHint"); h.setWordWrap(True)
        h.setTextFormat(Qt.TextFormat.RichText)
        h.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        cl.addWidget(h)
        return card, cl, h

    # ---------------- Volumen máximo de seguridad ----------------
    def _build_safety_card(self) -> QFrame:
        card, cl, _ = self._card(
            "Volumen máximo de seguridad",
            "Ningún canal podrá pasar de este volumen, ni desde KORVEX ni desde el control "
            "de volumen del sistema. Evita sustos con los altavoces.")
        self.chk_cap = QCheckBox("Limitar el volumen de los canales")
        self.chk_cap.setChecked(bool(self._volume_cap))
        cl.addWidget(self.chk_cap)
        row = QHBoxLayout(); row.setSpacing(12)
        self.cap_slider = no_wheel(QSlider(Qt.Orientation.Horizontal))
        self.cap_slider.setObjectName("AppFader")
        self.cap_slider.setRange(2, 20)          # x5: del 10 % al 100 %
        self.cap_slider.setValue((self._volume_cap or 80) // 5)
        self.cap_slider.setMaximumWidth(320)
        self.lbl_cap = QLabel(f"{self.cap_slider.value() * 5} %")
        self.lbl_cap.setObjectName("AppVolValue"); self.lbl_cap.setFixedWidth(48)
        row.addWidget(self.cap_slider, 1); row.addWidget(self.lbl_cap); row.addStretch()
        cl.addLayout(row)
        self.cap_slider.setEnabled(self.chk_cap.isChecked())
        self.cap_slider.valueChanged.connect(lambda v: self.lbl_cap.setText(f"{v * 5} %"))
        self.cap_slider.sliderReleased.connect(self._emit_cap)
        self.cap_slider.valueChanged.connect(
            lambda _v: None if self.cap_slider.isSliderDown() else self._emit_cap())
        self.chk_cap.toggled.connect(self._on_cap_toggled)
        return card

    def _on_cap_toggled(self, on: bool):
        self.cap_slider.setEnabled(on)
        self._emit_cap()

    def _emit_cap(self):
        cap = self.cap_slider.value() * 5 if self.chk_cap.isChecked() else 0
        if cap != self._volume_cap:
            self._volume_cap = cap
            self.volume_cap_changed.emit(cap)

    # ---------------- Ducking ----------------
    def _build_ducking_card(self) -> QFrame:
        card, cl, _ = self._card(
            "Ducking (bajar el resto cuando hablan)",
            "Mientras suena un canal (p. ej. Discord), baja los que elijas (p. ej. Música y "
            "Juego) y los vuelve a subir poco a poco cuando deja de sonar.")
        self._duck_channels: Dict[str, str] = {}
        self._duck_cfg: dict = {}
        self.chk_duck = QCheckBox("Activar ducking")
        self.chk_duck.toggled.connect(lambda on: self._emit_duck(enabled=on))
        cl.addWidget(self.chk_duck)
        self.duck_box = QWidget(); self.duck_box.setStyleSheet("background: transparent;")
        dl = QVBoxLayout(self.duck_box); dl.setContentsMargins(0, 4, 0, 0); dl.setSpacing(10)
        row = QHBoxLayout(); row.setSpacing(12)
        lt = QLabel("Cuando suene"); lt.setObjectName("SettingHint")
        self.duck_trigger = no_wheel(QComboBox()); self.duck_trigger.setFixedWidth(220)
        self.duck_trigger.activated.connect(
            lambda i: self._emit_duck(trigger=self.duck_trigger.itemData(i)) if i >= 0 else None)
        row.addWidget(lt); row.addWidget(self.duck_trigger); row.addStretch()
        dl.addLayout(row)
        lb = QLabel("bajar estos canales:"); lb.setObjectName("SettingHint"); dl.addWidget(lb)
        self.duck_targets_box = QHBoxLayout(); self.duck_targets_box.setSpacing(16)
        self.duck_targets_box.addStretch()
        dl.addLayout(self.duck_targets_box)
        self._duck_checks: Dict[str, QCheckBox] = {}
        self.duck_level = LabeledSlider("hasta el", 0, 90, 5, "%")
        self.duck_level.committed.connect(lambda v: self._emit_duck(level=v))
        dl.addWidget(self.duck_level)
        cl.addWidget(self.duck_box)
        self.duck_box.setVisible(False)
        return card

    def _emit_duck(self, **changes):
        if "enabled" in changes and changes["enabled"]:
            cfg = self._duck_cfg
            # Primera vez: Discord (si existe) baja todo lo demás menos System
            if not cfg.get("trigger"):
                trig = next((sn for sn, n in self._duck_channels.items()
                             if "discord" in n.lower()), "")
                trig = trig or next((sn for sn in self._duck_channels
                                     if not sn.endswith("_system")), "")
                changes["trigger"] = trig
            if not cfg.get("targets"):
                trig = changes.get("trigger") or cfg.get("trigger", "")
                changes["targets"] = [sn for sn in self._duck_channels
                                      if sn != trig and not sn.endswith("_system")]
        if "trigger" in changes:
            targets = [t for t in (changes.get("targets") or self._duck_cfg.get("targets") or [])
                       if t != changes["trigger"]]
            changes["targets"] = targets
        self.duck_box.setVisible(self.chk_duck.isChecked())
        self.ducking_changed.emit(changes)

    def _on_duck_target(self, sn: str, on: bool):
        targets = [t for t in self._duck_cfg.get("targets", []) if t != sn]
        if on: targets.append(sn)
        self._duck_cfg["targets"] = targets
        self._emit_duck(targets=targets)

    @pyqtSlot(object)
    def on_state_updated(self, state):
        chans = {sn: state.channels[sn].name for sn in state.channel_order if sn in state.channels}
        d = state.ducking or {}
        self._duck_cfg = dict(d)
        if self.chk_duck.isChecked() != bool(d.get("enabled")):
            self.chk_duck.blockSignals(True); self.chk_duck.setChecked(bool(d.get("enabled")))
            self.chk_duck.blockSignals(False)
        self.duck_box.setVisible(bool(d.get("enabled")))
        if chans != self._duck_channels:
            self._duck_channels = chans
            self.duck_trigger.blockSignals(True); self.duck_trigger.clear()
            for sn, name in chans.items(): self.duck_trigger.addItem(name, sn)
            self.duck_trigger.blockSignals(False)
            for chk in self._duck_checks.values(): chk.setParent(None); chk.deleteLater()
            self._duck_checks.clear()
            for sn, name in chans.items():
                chk = QCheckBox(name)
                chk.toggled.connect(lambda on, sn=sn: self._on_duck_target(sn, on))
                self.duck_targets_box.insertWidget(self.duck_targets_box.count() - 1, chk)
                self._duck_checks[sn] = chk
        if not self.duck_trigger.view().isVisible():
            i = self.duck_trigger.findData(d.get("trigger", ""))
            if i >= 0 and i != self.duck_trigger.currentIndex():
                self.duck_trigger.blockSignals(True); self.duck_trigger.setCurrentIndex(i)
                self.duck_trigger.blockSignals(False)
        for sn, chk in self._duck_checks.items():
            chk.setVisible(sn != d.get("trigger"))
            on = sn in (d.get("targets") or [])
            if chk.isChecked() != on:
                chk.blockSignals(True); chk.setChecked(on); chk.blockSignals(False)
        self.duck_level.set_value(d.get("level", 30))

    # ---------------- Atajos de teclado ----------------
    def _build_shortcuts_card(self) -> QFrame:
        if self._shortcuts_available:
            hint = ("Mutear un canal, subir o bajar su volumen, mutear todo o mostrar la "
                    "ventana desde cualquier sitio, también dentro de un juego. Las acciones "
                    "aparecen en <b>Preferencias del sistema → Atajos → KORVEX Audio Console</b> "
                    "sin ninguna tecla: tú eliges cuáles usar y KDE te avisa si chocan con otro atajo.")
        else:
            hint = ("Tu escritorio no tiene el servicio de atajos de KDE. Puedes crear atajos "
                    "personalizados en tu escritorio que ejecuten, por ejemplo:<br>"
                    "<code>korvex-audio-console --action mute:Gaming</code><br>"
                    "Acciones: <code>mute:</code>, <code>up:</code> y <code>down:</code> seguidas del "
                    "nombre del canal; <code>mute:*</code> mutea todo y <code>show</code> muestra la ventana.")
        card, cl, _ = self._card("Atajos de teclado", hint)
        if self._shortcuts_available:
            prefs = load_ui_prefs()
            self.chk_shortcuts = QCheckBox("Activar atajos globales")
            self.chk_shortcuts.setChecked(prefs["shortcuts_enabled"])
            cl.addWidget(self.chk_shortcuts)
            self.btn_keys = QPushButton("Elegir teclas…")
            self.btn_keys.setCursor(Qt.CursorShape.PointingHandCursor)
            self.btn_keys.setEnabled(prefs["shortcuts_enabled"])
            self.btn_keys.clicked.connect(self._open_key_settings)
            row = QHBoxLayout(); row.addWidget(self.btn_keys); row.addStretch()
            cl.addLayout(row)
            self.chk_shortcuts.toggled.connect(self._on_shortcuts_toggled)
        return card

    def _on_shortcuts_toggled(self, on: bool):
        prefs = load_ui_prefs(); prefs["shortcuts_enabled"] = on; save_ui_prefs(prefs)
        self.btn_keys.setEnabled(on)
        self.shortcuts_toggled.emit(on)

    def _open_key_settings(self):
        if not GlobalShortcuts.open_settings():
            QMessageBox.information(self, "Atajos de teclado",
                "Abre Preferencias del sistema → Atajos → KORVEX Audio Console.")

    # ---------------- Actualizaciones ----------------
    def _build_updates_card(self) -> QFrame:
        card, cl, _ = self._card(
            "Actualizaciones",
            "KORVEX mira en GitHub si hay una versión nueva y te avisa; puedes instalarla "
            "con un clic (te pedirá tu contraseña).")
        prefs = load_ui_prefs()
        self.chk_updates = QCheckBox("Buscar actualizaciones automáticamente (al iniciar y cada 6 horas)")
        self.chk_updates.setChecked(prefs["check_updates"])
        self.chk_updates.toggled.connect(self._on_updates_toggled)
        cl.addWidget(self.chk_updates)
        row = QHBoxLayout(); row.setSpacing(12)
        self.btn_check = QPushButton("Buscar ahora")
        self.btn_check.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_check.clicked.connect(self._on_check_now)
        self.lbl_update = QLabel(""); self.lbl_update.setObjectName("SettingHint")
        self.lbl_update.setTextFormat(Qt.TextFormat.PlainText)
        row.addWidget(self.btn_check); row.addWidget(self.lbl_update, 1)
        cl.addLayout(row)
        return card

    def _on_updates_toggled(self, on: bool):
        prefs = load_ui_prefs(); prefs["check_updates"] = on; save_ui_prefs(prefs)

    def _on_check_now(self):
        self.btn_check.setEnabled(False)
        self.lbl_update.setText("Buscando…")
        self.check_updates_requested.emit()

    def show_update_result(self, info: dict):
        self.btn_check.setEnabled(True)
        if info.get("error"):
            self.lbl_update.setText(f"No se pudo comprobar: {info['error']}")
        elif info.get("version"):
            self.lbl_update.setText(f"Hay una versión nueva: {info['version']}")
        else:
            self.lbl_update.setText(f"Tienes la última versión ({APP_VERSION}).")

    def _build_tray_card(self) -> QFrame:
        card = QFrame(); card.setObjectName("ChannelStrip")
        cl = QVBoxLayout(card); cl.setContentsMargins(24, 20, 24, 20); cl.setSpacing(8)
        lbl = QLabel("Segundo plano"); lbl.setObjectName("SettingLabel"); cl.addWidget(lbl)
        hint = QLabel("El mezclador solo funciona mientras KORVEX está abierto. Con la "
                      "bandeja del sistema puedes quitar la ventana de en medio sin "
                      "cortar el enrutado de tus apps." if self._tray_available else
                      "Tu escritorio no ofrece bandeja del sistema, así que estas "
                      "opciones no están disponibles.")
        hint.setObjectName("SettingHint"); hint.setWordWrap(True); cl.addWidget(hint)
        prefs = load_ui_prefs()
        self.chk_tray_close = QCheckBox("Al cerrar la ventana, seguir funcionando en la bandeja")
        self.chk_tray_close.setChecked(prefs["tray_on_close"])
        self.chk_start_min = QCheckBox("Iniciar minimizado en la bandeja (al arrancar con el sistema)")
        self.chk_start_min.setChecked(prefs["start_minimized"])
        for chk in (self.chk_tray_close, self.chk_start_min):
            chk.setEnabled(self._tray_available)
            chk.toggled.connect(self._on_prefs_toggled)
            cl.addWidget(chk)
        return card

    def _on_prefs_toggled(self, _checked):
        prefs = load_ui_prefs()
        prefs["tray_on_close"] = self.chk_tray_close.isChecked()
        prefs["start_minimized"] = self.chk_start_min.isChecked()
        save_ui_prefs(prefs)
        if is_autostart_enabled():
            enable_autostart(prefs["start_minimized"])   # rehace el Exec con/sin --minimized
        self.prefs_changed.emit()

    def _build_about_card(self) -> QFrame:
        card = QFrame(); card.setObjectName("ChannelStrip")
        cl = QVBoxLayout(card); cl.setContentsMargins(24, 20, 24, 20); cl.setSpacing(10)

        head = QHBoxLayout(); head.setSpacing(14)
        icon = _get_app_icon()
        if not icon.isNull():
            # El logo es negro: va sobre una placa clara para que se vea en el tema oscuro
            logo = QLabel(); logo.setPixmap(icon.pixmap(QSize(40, 40)))
            logo.setFixedSize(56, 56); logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
            logo.setStyleSheet(f"background-color: {TEXT_MAIN}; border-radius: 12px;")
            head.addWidget(logo)
        names = QVBoxLayout(); names.setSpacing(2)
        lbl_name = QLabel(APP_NAME); lbl_name.setObjectName("SettingLabel")
        lbl_ver = QLabel(f"Versión {APP_VERSION} · Parte del ecosistema KORVEX")
        lbl_ver.setObjectName("SettingHint")
        lbl_ver.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        names.addWidget(lbl_name); names.addWidget(lbl_ver)
        head.addLayout(names, 1)
        cl.addLayout(head)

        legal = QLabel(f"{APP_COPYRIGHT}. Software libre bajo licencia MIT. "
                       "Se ofrece «tal cual», sin garantía de ningún tipo.")
        legal.setObjectName("SettingHint"); legal.setWordWrap(True)
        cl.addWidget(legal)

        btns = QHBoxLayout(); btns.setSpacing(10)
        b_lic = QPushButton("Ver licencia"); b_lic.setCursor(Qt.CursorShape.PointingHandCursor)
        b_lic.clicked.connect(self._show_license)
        b_src = QPushButton("Código fuente"); b_src.setCursor(Qt.CursorShape.PointingHandCursor)
        b_src.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(APP_REPO_URL)))
        btns.addWidget(b_lic); btns.addWidget(b_src); btns.addStretch()
        cl.addLayout(btns)
        return card

    def _show_license(self):
        dlg = QDialog(self); dlg.setWindowTitle("Licencia"); dlg.resize(620, 520)
        dl = QVBoxLayout(dlg); dl.setContentsMargins(24, 24, 24, 24); dl.setSpacing(14)
        txt = QPlainTextEdit(LICENSE_TEXT); txt.setReadOnly(True)
        txt.setStyleSheet(f"background-color: {PANEL_BG}; border: 1px solid {BORDER}; "
                          f"border-radius: 8px; padding: 10px; color: {TEXT_MAIN}; "
                          f"font-family: monospace; font-size: 9.5pt;")
        dl.addWidget(txt, 1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        bb.rejected.connect(dlg.reject); dl.addWidget(bb)
        dlg.exec()

    def _on_autostart_toggled(self, state):
        enabled = (state == Qt.CheckState.Checked.value) or (state == 2)
        if enabled:
            if not enable_autostart():
                QMessageBox.warning(self, "Error", "No se pudo activar el autostart.")
                self.chk_autostart.blockSignals(True)
                self.chk_autostart.setChecked(False)
                self.chk_autostart.blockSignals(False)
        else:
            if not disable_autostart():
                QMessageBox.warning(self, "Error", "No se pudo desactivar el autostart.")
                self.chk_autostart.blockSignals(True)
                self.chk_autostart.setChecked(True)
                self.chk_autostart.blockSignals(False)

# ======================================================================
# UPDATE DIALOG
# ======================================================================
class UpdateDialog(QDialog):
    def __init__(self, updater: "UpdateChecker", parent=None):
        super().__init__(parent)
        self.updater = updater
        info = updater.latest
        self.setWindowTitle("Actualización disponible"); self.resize(620, 520)
        l = QVBoxLayout(self); l.setContentsMargins(24, 24, 24, 24); l.setSpacing(14)
        title = QLabel(f"KORVEX Audio Console {info.get('version', '')}")
        title.setObjectName("SettingLabel"); title.setTextFormat(Qt.TextFormat.PlainText)
        l.addWidget(title)
        sub = QLabel(f"Tienes la {APP_VERSION}. Tus canales, asignaciones y ajustes se mantienen.")
        sub.setObjectName("SettingHint"); sub.setWordWrap(True); l.addWidget(sub)
        from PyQt6.QtWidgets import QTextBrowser
        notes = QTextBrowser(); notes.setOpenExternalLinks(True)
        notes.setStyleSheet(f"background-color: {PANEL_BG}; border: 1px solid {BORDER}; "
                            f"border-radius: 8px; padding: 10px; color: {TEXT_MAIN};")
        notes.setMarkdown(info.get("notes") or "Sin notas.")
        l.addWidget(notes, 1)
        self.lbl_status = QLabel(""); self.lbl_status.setObjectName("SettingHint")
        self.lbl_status.setWordWrap(True); self.lbl_status.setTextFormat(Qt.TextFormat.PlainText)
        l.addWidget(self.lbl_status)
        row = QHBoxLayout(); row.addStretch()
        self.btn_later = QPushButton("Más tarde"); self.btn_later.clicked.connect(self.reject)
        self.can_install = is_installed_package() and bool(info.get("deb_url"))
        self.btn_go = QPushButton("Actualizar ahora" if self.can_install else "Abrir descarga")
        self.btn_go.setObjectName("PrimaryBtn")
        self.btn_go.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_go.clicked.connect(self._go)
        row.addWidget(self.btn_later); row.addWidget(self.btn_go)
        l.addLayout(row)
        updater.progress.connect(self.lbl_status.setText)
        updater.install_finished.connect(self._on_finished)

    def _go(self):
        if not self.can_install:
            QDesktopServices.openUrl(QUrl(self.updater.latest.get("page") or APP_REPO_URL))
            self.accept(); return
        self.btn_go.setEnabled(False); self.btn_later.setEnabled(False)
        self._installing = True
        self.updater.install()

    def reject(self):
        # Mientras descarga/instala no se cierra (Esc o la X): el reinicio lo
        # hace la ventana principal igualmente, pero así se ve cómo va
        if getattr(self, "_installing", False): return
        super().reject()

    def closeEvent(self, event):
        if getattr(self, "_installing", False): event.ignore(); return
        super().closeEvent(event)

    def _on_finished(self, ok: bool, msg: str):
        self._installing = False
        if ok:
            # El reinicio lo lanza MainWindow (ver _on_install_finished)
            self.lbl_status.setText("Instalada. KORVEX se reinicia…")
            QTimer.singleShot(800, self.accept)
        else:
            self.lbl_status.setText(msg)
            self.btn_go.setEnabled(True); self.btn_later.setEnabled(True)

# ======================================================================
# MAIN WINDOW
# ======================================================================
class MainWindow(QMainWindow):
    shutdown_requested = pyqtSignal()
    meter_mode_changed = pyqtSignal(str)
    channel_action_requested = pyqtSignal(str, str)
    def __init__(self):
        super().__init__()
        self.setWindowTitle("KORVEX Audio Console")
        self.resize(1400, 780); self.setMinimumSize(900, 560)   # cabe en portátiles 1366x768 al 125 %

        self._app_icon = _get_app_icon()
        if not self._app_icon.isNull():
            self.setWindowIcon(self._app_icon)

        self.config_dir = os.path.expanduser("~/.config/korvex-audio-console")
        self.thread = QThread()
        self.worker = AudioWorker(self.config_dir)
        self.worker.moveToThread(self.thread)
        central = QWidget(); self.setCentralWidget(central)
        ml = QHBoxLayout(central); ml.setContentsMargins(0, 0, 0, 0); ml.setSpacing(0)
        self.sidebar = QListWidget(); self.sidebar.setObjectName("SideBar")
        # (el ancho lo fija el contenedor SideBarWrap)
        for label in ("🎚️  Mezclador", "🎛️  Aplicaciones", "🎙️  Micrófono",
                      "🎧  Salida Maestra", "⚙️  Ajustes"):
            self.sidebar.addItem(QListWidgetItem(label))
        self.sidebar.setCurrentRow(0)
        # Barra lateral + aviso de actualización (abajo, solo si hay versión nueva)
        side = QWidget(); side.setObjectName("SideBarWrap"); side.setFixedWidth(240)
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sl = QVBoxLayout(side); sl.setContentsMargins(0, 0, 1, 0); sl.setSpacing(0)   # 1 px: la línea del borde
        sl.addWidget(self.sidebar, 1)
        self.btn_update = QPushButton(""); self.btn_update.setObjectName("PrimaryBtn")
        self.btn_update.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_update.clicked.connect(self._show_update_dialog)
        self.btn_update.hide()
        bw = QHBoxLayout(); bw.setContentsMargins(12, 8, 12, 16); bw.addWidget(self.btn_update)
        sl.addLayout(bw)
        ml.addWidget(side)
        self.stack = QStackedWidget()
        self.channels_page = ChannelsPage(self.worker)
        self.apps_page = AppsPage(self.worker)
        self.output_page = OutputPage(self.worker)
        self._quitting = False          # True = cerrar de verdad (no a la bandeja)
        self._tray_hint_shown = False
        self._tray: Optional[QSystemTrayIcon] = None
        self.shortcuts = GlobalShortcuts(self)
        self.shortcuts.triggered.connect(self.handle_action)
        self._shortcut_channels: Optional[Dict[str, str]] = None
        self._shortcuts_on = load_ui_prefs()["shortcuts_enabled"]
        self.updater = UpdateChecker(self)
        self.updater.checked.connect(self._on_update_checked)
        self.updater.install_finished.connect(self._on_install_finished)
        self._restart_after_quit = False
        self.settings_page = SettingsPage(QSystemTrayIcon.isSystemTrayAvailable(),
                                          self.worker._volume_cap(),
                                          self.shortcuts.available())
        self.settings_page.prefs_changed.connect(self._update_tray)
        self.settings_page.volume_cap_changed.connect(self.worker.set_volume_cap)
        self.settings_page.shortcuts_toggled.connect(self._on_shortcuts_toggled)
        self.settings_page.check_updates_requested.connect(self.updater.check)
        self.settings_page.ducking_changed.connect(self.worker.set_ducking)
        self.mic_page = MicPage()
        self.mic_page.mic_changed.connect(self.worker.set_mic)
        self.stack.addWidget(self.channels_page)
        self.stack.addWidget(self.apps_page)
        self.stack.addWidget(self.mic_page)
        self.stack.addWidget(self.output_page)
        self.stack.addWidget(self.settings_page)
        ml.addWidget(self.stack)
        self.sidebar.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.sidebar.currentRowChanged.connect(lambda _r: self._sync_meters())

        self.worker.state_updated.connect(self.channels_page.on_state_updated)
        self.worker.state_updated.connect(self.apps_page.on_state_updated)
        self.worker.state_updated.connect(self.output_page.on_state_updated)
        self.worker.state_updated.connect(self.mic_page.on_state_updated)
        self.worker.state_updated.connect(self.settings_page.on_state_updated)
        self.worker.peaks_updated.connect(self.mic_page.on_peaks_updated)
        self.worker.state_updated.connect(self._sync_shortcuts)
        self.channel_action_requested.connect(self.worker.channel_action)
        self.worker.peaks_updated.connect(self.channels_page.on_peaks_updated)
        self.worker.peaks_updated.connect(self.apps_page.on_peaks_updated)

        self.worker.error_occurred.connect(self._on_fatal_error)
        self.worker.operation_finished.connect(self._on_op_finished)
        self.worker.finished.connect(lambda: log("WORKER", "finished"))
        self.worker.finished.connect(self.thread.quit, Qt.ConnectionType.DirectConnection)
        self.shutdown_requested.connect(self.worker.stop)
        self.meter_mode_changed.connect(self.worker.set_meter_mode)
        self._meter_mode = "channels"
        self.channels_page.add_channel_requested.connect(self.worker.add_channel)
        self.channels_page.reorder_requested.connect(self.worker.reorder_channels)
        self.channels_page.channel_eq_requested.connect(self.worker.set_channel_eq)
        self.output_page.set_output_requested.connect(self.worker.set_output_sink)
        self.output_page.second_output_requested.connect(self.worker.set_second_output)
        self.output_page.second_volume_requested.connect(self.worker.set_second_volume)
        self.output_page.delay_requested.connect(self.worker.set_output_delay)
        self.output_page.route_requested.connect(self.worker.set_channel_route)
        self.thread.started.connect(self.worker.start)
        self.thread.start()
        self._update_tray()
        # Actualizaciones: al arrancar y cada 6 h mientras siga abierta (si no,
        # con la app siempre en la bandeja una versión nueva no se veía hasta
        # el día siguiente)
        QTimer.singleShot(8000, self._auto_check_updates)
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(6 * 3600 * 1000)
        self._update_timer.timeout.connect(self._auto_check_updates)
        self._update_timer.start()

    # ---------------- Acciones (atajos globales y --action) ----------------
    @pyqtSlot(str)
    def handle_action(self, spec: str):
        """"mute:Gaming", "up:Gaming", "down:Gaming", "mute:*" o "show"."""
        spec = (spec or "").strip()
        if spec == "show":
            if self.isVisible() and not self.isMinimized() and self.isActiveWindow():
                if self.tray_active(): self.hide()
                else: self.showMinimized()
            else:
                self.show_from_tray()
            return
        act, _, ch = spec.partition(":")
        if act in ("mute", "up", "down") and ch:
            self.channel_action_requested.emit(act, ch)
        else:
            log("ACTION", f"acción no válida: {spec!r}")

    def _on_shortcuts_toggled(self, on: bool):
        self._shortcuts_on = on
        self._shortcut_channels = None
        if not on: self.shortcuts.deactivate()
        # al activarlos se registran en el siguiente sondeo, con la lista de canales

    @pyqtSlot(object)
    def _sync_shortcuts(self, state):
        """Registra en KDE las acciones de cada canal (solo con los atajos
        activados y cuando cambia la lista de canales)."""
        if not self._shortcuts_on: return
        chans = {sn: ci.name for sn, ci in state.channels.items()}
        if chans == self._shortcut_channels: return
        self._shortcut_channels = chans
        actions = {"show": "Mostrar u ocultar KORVEX",
                   "mute:*": "Mutear / desmutear todos los canales"}
        for sn in state.channel_order:
            name = chans.get(sn)
            if not name: continue
            actions[f"mute:{sn}"] = f"{name}: mutear / desmutear"
            actions[f"up:{sn}"] = f"{name}: subir volumen"
            actions[f"down:{sn}"] = f"{name}: bajar volumen"
        self.shortcuts.sync(actions)   # si falla queda en el log; se reintenta al cambiar los canales

    # ---------------- Actualizaciones ----------------
    def _auto_check_updates(self):
        prefs = load_ui_prefs()
        if not prefs["check_updates"]: return
        # (como mucho una consulta por hora aunque se abra y cierre muchas veces)
        if time.time() - prefs["last_update_check"] < 3600: return
        prefs["last_update_check"] = time.time(); save_ui_prefs(prefs)
        self.updater.check()

    def _on_update_checked(self, info: dict):
        self.settings_page.show_update_result(info)
        if info.get("version"):
            log("UPDATE", f"Versión nueva disponible: {info['version']}")
            self.btn_update.setText(f"⬆  Actualizar a {info['version']}")
            self.btn_update.show()
        elif not info.get("error"):
            self.btn_update.hide()

    def _show_update_dialog(self):
        dlg = UpdateDialog(self.updater, self)
        dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dlg.exec()

    def _on_install_finished(self, ok: bool, _msg: str):
        # Aquí y no en el diálogo: así se reinicia pase lo que pase con él
        # Después de que el diálogo se cierre (a los 800 ms)
        if ok: QTimer.singleShot(1200, self.restart_app)

    def restart_app(self):
        """Tras instalar una versión nueva: cerrar limpio y arrancar la nueva."""
        self._restart_after_quit = True
        self.quit_app()

    # ---------------- Bandeja del sistema (opcional) ----------------
    def _update_tray(self):
        """El icono de bandeja solo aparece si alguna opción de segundo plano
        está activa: sin ellas la app se comporta exactamente como antes."""
        prefs = load_ui_prefs()
        want = QSystemTrayIcon.isSystemTrayAvailable() and \
            (prefs["tray_on_close"] or prefs["start_minimized"])
        if want and self._tray is None:
            self._tray = QSystemTrayIcon(self._app_icon if not self._app_icon.isNull()
                                         else self.windowIcon(), self)
            self._tray.setToolTip(APP_NAME)
            menu = QMenu(self)
            menu.addAction("Mostrar KORVEX Audio Console", self.show_from_tray)
            menu.addSeparator()
            menu.addAction("Salir", self.quit_app)
            self._tray.setContextMenu(menu)
            self._tray.activated.connect(self._on_tray_activated)
            self._tray.show()
        elif not want and self._tray is not None:
            self._tray.hide(); self._tray.deleteLater(); self._tray = None
            if not self.isVisible(): self.show_from_tray()

    def _sync_meters(self):
        """Solo se leen los vúmetros que se ven: los de canales en el
        Mezclador, los de apps en Aplicaciones y ninguno con la ventana oculta."""
        mode = "off"
        if self.isVisible() and not self.isMinimized():
            page = self.stack.currentWidget()
            if page is self.channels_page: mode = "channels"
            elif page is self.apps_page: mode = "apps"
            elif page is self.mic_page: mode = "mic"
        if mode != self._meter_mode:
            self._meter_mode = mode
            self.meter_mode_changed.emit(mode)

    def showEvent(self, event):
        super().showEvent(event); self._sync_meters()

    def hideEvent(self, event):
        super().hideEvent(event); self._sync_meters()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == event.Type.WindowStateChange: self._sync_meters()

    def tray_active(self) -> bool:
        return self._tray is not None and self._tray.isVisible()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if self.isVisible() and not self.isMinimized(): self.hide()
            else: self.show_from_tray()

    def show_from_tray(self):
        self.showNormal(); self.raise_(); self.activateWindow()

    def quit_app(self):
        self._quitting = True
        self.close()

    def _on_fatal_error(self, msg):
        log("SIGNAL", msg)
        QMessageBox.critical(self, "Error de audio",
            f"{msg}\n\nCierra y vuelve a abrir KORVEX Audio Console.")

    def _on_op_finished(self, success, msg):
        if not success: QMessageBox.warning(self, "Error", msg)

    def closeEvent(self, event):
        if not self._quitting and self.tray_active() and load_ui_prefs()["tray_on_close"]:
            # Cerrar la ventana no corta el audio: KORVEX sigue en la bandeja
            event.ignore(); self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self._tray.showMessage(APP_NAME, "Sigue funcionando en la bandeja del sistema. "
                                       "Para cerrarlo del todo: clic derecho → Salir.",
                                       QSystemTrayIcon.MessageIcon.Information, 4000)
            return
        self.hide()
        if self._tray is not None: self._tray.hide()
        self.shutdown_audio()
        event.accept()
        # quitOnLastWindowClosed está desactivado (ver main): se sale aquí
        QTimer.singleShot(0, QApplication.quit)

    def shutdown_audio(self):
        """Para el worker y devuelve el audio a su sitio. Idempotente: se llama
        al cerrar y también desde aboutToQuit por si se sale por otro camino."""
        if getattr(self, "_shutdown_done", False): return
        self._shutdown_done = True
        try: self.shortcuts.deactivate()   # suelta las teclas globales
        except Exception: pass
        if self.thread.isRunning():
            # stop() corre en el hilo del worker y, al acabar, cierra ese hilo
            # (finished -> quit). Llamar a quit() aquí directamente podía cerrar
            # el hilo ANTES de que stop() llegara a ejecutarse si en ese momento
            # el worker estaba en mitad de un sondeo: el audio se quedaba en los
            # canales virtuales.
            self.shutdown_requested.emit()
            # Margen amplio: con muchas apps abiertas devolverlas a la salida
            # real lleva su tiempo, y salir con el hilo vivo aborta el proceso.
            if not self.thread.wait(8000):
                log("STOP", "el worker no terminó a tiempo")
                self.thread.quit(); self.thread.wait(1000)

# ======================================================================
# ENTRY
# ======================================================================
def _instance_socket_path() -> str:
    base = os.environ.get("XDG_RUNTIME_DIR")
    if not base or not os.path.isdir(base):
        # Sin XDG_RUNTIME_DIR: carpeta propia (antes no se creaba y la
        # instancia única no funcionaba)
        base = f"/tmp/korvex-{os.getuid()}"
        try: os.makedirs(base, mode=0o700, exist_ok=True)
        except OSError: pass
    return os.path.join(base, "korvex-audio-console.sock")

def _notify_running_instance(action: str = "") -> bool:
    """Si ya hay una KORVEX abierta, le pide que se muestre (o que haga
    `action`, p. ej. "mute:Gaming") y devuelve True. Dos instancias a la vez
    se borrarían los canales la una a la otra (cada una limpia al arrancar
    los módulos korvex_* que encuentra)."""
    sock = QLocalSocket()
    sock.connectToServer(_instance_socket_path())
    if not sock.waitForConnected(500): return False
    if action:
        sock.write(f"action {action}\n".encode())
        sock.waitForBytesWritten(500)
        sock.disconnectFromServer()
        if sock.state() != QLocalSocket.LocalSocketState.UnconnectedState:
            sock.waitForDisconnected(500)
    else:
        sock.abort()   # basta con conectar: la otra instancia se muestra al recibirla
    return True

def _arg_value(name: str) -> Optional[str]:
    args = sys.argv[1:]
    for i, a in enumerate(args):
        if a == name: return args[i + 1] if i + 1 < len(args) else ""
        if a.startswith(name + "="): return a.split("=", 1)[1]
    return None

def _other_korvex_process() -> Optional[int]:
    """PID de otra KORVEX (también versiones anteriores, que no tienen el
    socket de instancia única) en esta misma sesión, o None."""
    me = os.getpid(); uid = os.getuid()
    my_rt = (os.environ.get("XDG_RUNTIME_DIR") or "").encode()
    scripts = (b"korvexaudioconsole.py", b"korvexstreamdeck.py")
    for d in os.listdir("/proc"):
        if not d.isdigit() or int(d) == me: continue
        try:
            if os.stat(f"/proc/{d}").st_uid != uid: continue
            with open(f"/proc/{d}/cmdline", "rb") as f:
                args = f.read().split(b"\0")
            if not any(a.endswith(sc) for a in args[:3] for sc in scripts): continue
            if not os.path.basename(args[0]).startswith(b"python"): continue
            with open(f"/proc/{d}/environ", "rb") as f:
                env = f.read().split(b"\0")
            if b"XDG_RUNTIME_DIR=" + my_rt in env:   # misma sesión de audio
                return int(d)
        except (OSError, ValueError):
            continue
    return None

def _wait_for_audio_server(timeout: float = 20.0) -> Optional[Exception]:
    """Al iniciar sesión con autostart, la app puede arrancar antes que
    PipeWire: se espera un poco antes de dar error."""
    deadline = time.time() + timeout
    while True:
        try:
            with pulsectl.Pulse('korvex-check') as p: p.server_info()
            return None
        except Exception as e:
            if time.time() >= deadline: return e
            time.sleep(1.0)

def main():
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    # En Wayland el icono de la barra de tareas sale del .desktop con este nombre
    app.setDesktopFileName("korvex-audio-console")

    action = _arg_value("--action")
    if action is not None:
        # korvex-audio-console --action mute:Gaming (para atajos de cualquier escritorio)
        if _notify_running_instance(action.strip() or "show"):
            sys.exit(0)
        print("KORVEX Audio Console no está abierto.", file=sys.stderr)
        sys.exit(1)
    if _notify_running_instance():
        log("START", "Ya hay una ventana abierta: se muestra esa")
        sys.exit(0)
    other = _other_korvex_process()
    if other is not None:
        # Típico al actualizar: sigue abierta la versión anterior. Dos a la vez se
        # borran los canales la una a la otra.
        log("START", f"Ya hay otra KORVEX abierta (PID {other})")
        app.setStyleSheet(STYLESHEET)
        QMessageBox.warning(None, APP_NAME,
            "KORVEX Audio Console ya se está ejecutando (probablemente una versión "
            "anterior).\n\nCiérrala antes de abrir esta para no perder el enrutado "
            "de tus apps.")
        sys.exit(0)

    icon = _get_app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)

    app.setStyleSheet(STYLESHEET + combo_arrow_stylesheet())
    migrate_legacy_install()
    err = _wait_for_audio_server()
    if err is not None:
        QMessageBox.critical(None, "Error",
            f"No se pudo conectar con el servidor de audio (PipeWire/PulseAudio):\n{err}")
        sys.exit(1)
    w = MainWindow()

    # Instancia única: las siguientes ejecuciones solo traen esta ventana al frente
    server = QLocalServer(app)
    QLocalServer.removeServer(_instance_socket_path())   # socket huérfano de un cierre brusco
    if server.listen(_instance_socket_path()):
        def _on_conn():
            c = server.nextPendingConnection()
            if c is None: return
            buf = bytearray(); handled = []
            def _read(): buf.extend(bytes(c.readAll()))
            def _done():
                if handled: return
                handled.append(True)
                _read()
                msg = buf.decode(errors="replace").strip()
                if msg.startswith("action "): w.handle_action(msg[7:].strip())
                else: w.show_from_tray()     # abrir la app otra vez = mostrar esta
                c.deleteLater()
            c.readyRead.connect(_read)
            c.disconnected.connect(_done)
            if c.state() != QLocalSocket.LocalSocketState.ConnectedState: _done()
        server.newConnection.connect(_on_conn)
    else:
        log("START", f"instancia única no disponible: {server.errorString()}")

    # Ctrl+C en la terminal o SIGTERM (apagado, kill): cerrar limpio para
    # devolver el audio del sistema a su salida original.
    def _on_signal(signum, _frame):
        log("STOP", f"Señal {signum} recibida")
        QTimer.singleShot(0, w.quit_app)
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        try: signal.signal(sig, _on_signal)
        except Exception: pass
    # Python solo atiende señales cuando el intérprete corre algo: un timer
    # vacío le da paso aunque Qt esté esperando eventos.
    sig_timer = QTimer(app); sig_timer.timeout.connect(lambda: None); sig_timer.start(300)

    # Al cerrar sesión hay que salir de verdad aunque esté activo "seguir en
    # la bandeja"; si no, la ventana bloquearía el cierre de sesión.
    app.commitDataRequest.connect(lambda _sm: setattr(w, "_quitting", True))
    # Con la ventana oculta en la bandeja, cerrar cualquier diálogo haría que Qt
    # saliera "por última ventana cerrada" sin pasar por closeEvent (sin
    # devolver el audio). La salida se controla a mano: closeEvent o Salir.
    app.setQuitOnLastWindowClosed(False)
    app.aboutToQuit.connect(w.shutdown_audio)

    if "--minimized" in sys.argv[1:] and w.tray_active():
        log("START", "Iniciado minimizado en la bandeja")
        w._sync_meters()   # ventana nunca mostrada: vúmetros en pausa
    elif "--minimized" in sys.argv[1:]:
        w.showMinimized()
    else:
        w.show()
    code = app.exec()
    server.close()
    if w.thread.isRunning():
        # El hilo de audio sigue bloqueado (p. ej. PipeWire colgado): salir con
        # sys.exit haría que Qt abortara el proceso al destruir el QThread.
        log("STOP", "el hilo de audio no respondió; salida forzada")
        sys.stdout.flush(); sys.stderr.flush()
        os._exit(code)
    if w._restart_after_quit and os.path.isfile("/usr/bin/korvex-audio-console"):
        # Recién actualizada: se arranca la versión nueva en este mismo proceso
        log("UPDATE", "Reiniciando con la versión nueva")
        sys.stdout.flush(); sys.stderr.flush()
        os.execv("/usr/bin/korvex-audio-console",
                 ["korvex-audio-console"] + [a for a in sys.argv[1:] if a != "--minimized"])
    sys.exit(code)

if __name__ == "__main__":
    main()