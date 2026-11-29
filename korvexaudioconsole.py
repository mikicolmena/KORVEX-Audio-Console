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
APP_VERSION = "1.2.3"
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
QListWidget#SideBar {{ background-color: {APP_BG}; border: none; border-right: 1px solid {BORDER}; outline: none; }}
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
    """Evita que la rueda del ratón cambie un desplegable al pasar por encima
    (p. ej. al hacer scroll en la tabla de apps se movían apps de canal, y en
    Salida Maestra se cambiaba el dispositivo sin querer). El evento se pasa al
    contenedor para que el scroll siga funcionando."""
    def eventFilter(self, obj, event):
        if event.type() == event.Type.Wheel and isinstance(obj, QComboBox) \
                and not obj.view().isVisible():
            event.ignore()
            return True
        return False

_wheel_guard: Optional[_WheelGuard] = None

def no_wheel(combo: QComboBox) -> QComboBox:
    global _wheel_guard
    if _wheel_guard is None: _wheel_guard = _WheelGuard()
    combo.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    combo.installEventFilter(_wheel_guard)
    return combo

# ======================================================================
# AUTOSTART
# ======================================================================
def _autostart_path() -> str:
    return os.path.expanduser("~/.config/autostart/korvex-audio-console.desktop")

def is_autostart_enabled() -> bool:
    return os.path.exists(_autostart_path())

# Preferencias de la interfaz (hilo principal). Van aparte de config.json, que
# es del hilo de audio, para que nunca escriban los dos el mismo archivo.
UI_DEFAULTS = {"tray_on_close": False, "start_minimized": False}

def _ui_prefs_path() -> str:
    return os.path.expanduser("~/.config/korvex-audio-console/ui.json")

def load_ui_prefs() -> dict:
    prefs = dict(UI_DEFAULTS)
    try:
        with open(_ui_prefs_path(), encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            prefs.update({k: bool(data[k]) for k in UI_DEFAULTS if k in data})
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

@dataclass
class ProcessInfo:
    """Una aplicación en la tabla. Si abre varios flujos de audio (los juegos
    suelen abrir 2-5), se agrupan aquí y `index` es el del flujo principal."""
    index: int; name: str; binary: str; icon_name: str
    current_channel_sink_name: str; volume: int = 100; mute: bool = False
    app_key: str = ""; icon_path: str = ""
    stream_count: int = 1; mixed_channels: bool = False

@dataclass
class AppState:
    channels: Dict[str, ChannelInfo] = field(default_factory=dict)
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
    text = text.strip().lower()
    text = re.sub(r'[^\w\s-]', '', text, flags=re.UNICODE)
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

class AppResolver:
    """Averigua qué aplicación hay detrás de cada flujo de audio.
    Para juegos de Steam (nativos o Proton) lee SteamAppId del entorno del
    proceso y saca el nombre oficial y el icono de la biblioteca de Steam."""

    STEAM_ENV_KEYS = (b"SteamAppId", b"STEAM_COMPAT_APP_ID", b"SteamGameId")
    _HASH_ICON = re.compile(r"^[0-9a-f]{40}\.jpg$")

    def __init__(self):
        self._pid_appid: Dict[int, str] = {}
        self._pid_label: Dict[int, str] = {}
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
            return ""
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
            generic_label = (label.lower() == binary.lower() or is_generic_binary(label)
                             or label.lower().replace(" ", "") in
                             ("wine64preloader", "winepreloader", "wine"))
            if generic_label and pid is not None:
                if pid not in self._pid_label:
                    self._pid_label[pid] = (self._label_from_cmdline(pid, binary)
                                            if self._pid_matches(pid, binary) else "")
                if self._pid_label[pid]:
                    label = self._pid_label[pid]
                    return AppIdentity(f"app:{label}", label, binary)
            if label.lower() == binary.lower():
                label = pretty_app_name(binary)
            return AppIdentity(f"app:{label}", label, binary)
        return AppIdentity(binary, pretty_app_name(binary, si.name), binary)

    _EXE_SUFFIX = re.compile(r"(?i)([-_ ](win(64|32)[-_]shipping|shipping|x64|x86|win64|win32|dx1[12]|vk|launcher))+$")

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

    def __init__(self, sink_name: str, cache: dict, lock: threading.Lock):
        super().__init__(daemon=True, name=f"PeakReader-{sink_name}")
        self.sink_name = sink_name
        self.monitor_name = f"{sink_name}.monitor"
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
                 f"--device={self.monitor_name}",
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
    def __init__(self, parent=None, width=6):
        super().__init__(parent)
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
        h = int(r.height() * self._level)
        if h > 0:
            g = QLinearGradient(0, r.bottom(), 0, r.top())
            g.setColorAt(0.0, QColor(SUCCESS)); g.setColorAt(0.7, QColor("#F5C451"))
            g.setColorAt(1.0, QColor(DANGER))
            p.setBrush(QBrush(g)); p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(0, r.bottom() - h, r.width(), h, 3, 3)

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
    CHANNEL_PREFIX = "korvex_ch_"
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
        self._auto_moved_sis: Dict[int, str] = {}
        self._move_attempts: Dict[int, tuple] = {}   # si -> (intentos, último)
        self._resolver = AppResolver()
        self._volume_checked: set = set()   # flujos ya revisados por _restore_app_volumes
        self._last_sink_set: Dict[str, float] = {}   # sink -> cuándo le pusimos vol/mute
        self._graph_ready_at = 0.0
        self._lb_extra = ""   # argumentos extra de module-loopback (ver _detect_server)
        self._output_retry_at = 0.0
        self._meters_enabled = True
        self._peak_cache: Dict[str, float] = {}
        self._peak_lock = threading.Lock()
        self._peak_readers: Dict[str, PeakReader] = {}
        self._original_default_sink_name: Optional[str] = None
        self._active_output: str = ""      # dispositivo físico al que va el Master
        self._poll_count = 0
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
        log("INIT", f"Servidor de audio: {name or '?'}")

    @pyqtSlot(bool)
    def set_meters_enabled(self, enabled: bool):
        """Con la ventana oculta o minimizada no hace falta leer los vúmetros
        (un parec por canal, 50 lecturas/s): se pausan para ahorrar CPU."""
        if enabled == self._meters_enabled: return
        self._meters_enabled = enabled
        if enabled:
            if self._running and not self._reconnecting:
                if self._peak_timer: self._peak_timer.start()
                for sn in list(self._channel_volumes):
                    if self._sink_exists(sn): self._start_peak_reader(sn)
        else:
            if self._peak_timer: self._peak_timer.stop()
            self._stop_all_peak_readers()
            # que al volver a mostrar la ventana no se vea el último nivel congelado
            self.peaks_updated.emit({sn: 0.0 for sn in self._channel_volumes})

    def _start_peak_reader(self, sink_name: str):
        if not _HAS_PAREC or not self._meters_enabled: return
        old = self._peak_readers.get(sink_name)
        if old is not None:
            if old.is_alive(): return
            # parec murió (p. ej. el sink se suspendió o se recreó): se relanza,
            # pero como mucho una vez cada 5 s para no entrar en bucle.
            if time.time() - old.started_at < 5.0: return
            self._peak_readers.pop(sink_name, None)
        reader = PeakReader(sink_name, self._peak_cache, self._peak_lock)
        reader.start()
        self._peak_readers[sink_name] = reader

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
                self._peak_timer.setInterval(20)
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
                            if not s.name.startswith(self.CHANNEL_PREFIX)
                            and s.name != self.MASTER_SINK_NAME]
                    if phys: real_idx = phys[0].index
                if real_idx is not None:
                    our = {self.MASTER_SINK_NAME} | {k.split(':', 1)[1]
                        for k in self._module_ids if k.startswith('sink:')}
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
                self._unload_all_tracked_modules()
                try: self.pulse.close()
                except Exception: pass
                self.pulse = None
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
                         "set_mute": new_mute, "orig_mute": cur_mute}

    @pyqtSlot()
    def _emit_peaks(self):
        if not self._running or self._stopping or self._reconnecting: return
        with self._peak_lock:
            snapshot = dict(self._peak_cache)
        for sn in list(snapshot.keys()):
            if self._channel_mutes.get(sn, False) or self._channel_volumes.get(sn, 100) == 0:
                snapshot[sn] = 0.0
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
        try:
            for mod in self.pulse.module_list():
                args = parse_module_args(mod.argument or "")
                name = mod.name or ""
                is_sink = (name == "module-null-sink" and
                           (args.get("sink_name") == self.MASTER_SINK_NAME or
                            args.get("sink_name", "").startswith(self.CHANNEL_PREFIX)))
                is_lb = (name == "module-loopback" and (
                    args.get("source") == f"{self.MASTER_SINK_NAME}.monitor" or
                    (args.get("source", "").startswith(self.CHANNEL_PREFIX)
                     and args.get("source", "").endswith(".monitor")) or
                    args.get("sink") == self.MASTER_SINK_NAME or
                    args.get("sink", "").startswith(self.CHANNEL_PREFIX)))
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
        try:
            so = self._get_sink_by_name(sys_sink)
            if so: self.pulse.default_set(so)
        except Exception as e:
            log("ERROR", f"default_set System: {e}")
        for sn in self._get_current_channels_raw().keys():
            self._start_peak_reader(sn)
        self._graph_ready_at = time.time()
        self._save_config()

    def _recreate_channel_loopbacks(self):
        if not self.pulse: return
        for k in [k for k in self._module_ids
                  if k.startswith("lb:") and k.endswith("->master")]:
            self._unload_module(k)
        for sink_name in self._get_current_channels_raw().keys():
            key = f"lb:{sink_name}->master"
            if key not in self._module_ids:
                self._load_module("module-loopback",
                    f"source={sink_name}.monitor sink={self.MASTER_SINK_NAME} "
                    f"source_dont_move=true sink_dont_move=true{self._lb_extra}", key)

    def _pick_output_target(self, physical: List[dict]) -> str:
        """La salida elegida si está conectada; si no (p. ej. auriculares
        Bluetooth apagados), un respaldo para no quedarse sin sonido: la que
        sonaba, la que había por defecto o, si no, la que elegiría WirePlumber
        (dispositivo real con más prioridad, no un sink virtual)."""
        names = [d["name"] for d in physical]
        preferred = self.config.get("output_sink", "")
        if preferred in names: return preferred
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
        self._unload_module("lb:master->output")
        self._active_output = ""
        if target:
            mid = self._load_module("module-loopback",
                f"source={self.MASTER_SINK_NAME}.monitor sink={target} "
                f"source_dont_move=true sink_dont_move=true{self._lb_extra}", "lb:master->output")
            if mid is not None:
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
                if not s.name.startswith(self.CHANNEL_PREFIX)
                and s.name != self.MASTER_SINK_NAME]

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
            vol = self._channel_volumes.get(sink_name, 100) / 100.0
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
        want_vol = self._channel_volumes[sink_name]
        want_mute = bool(self._channel_mutes.get(sink_name, False))
        if svol == want_vol and smute == want_mute: return
        if now - max(self._graph_ready_at, self._last_sink_set.get(sink_name, 0.0)) < 5.0:
            self._apply_channel_sink_state(sink_name)
        else:
            log("VOLUME", f"{sink_name}: cambiado desde fuera -> {svol}%"
                          f"{' (mute)' if smute else ''}")
            self._channel_volumes[sink_name] = svol
            self._channel_mutes[sink_name] = smute
            self._save_config()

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
        except (PulseError, ConnectionResetError, OSError, BrokenPipeError) as e:
            self._ops_lock.release(); released = True
            self._handle_pulse_disconnect(); return
        except Exception as e:
            log("ERROR", f"poll: {e}")
        finally:
            if not released:
                try: self._ops_lock.release()
                except Exception: pass

    def _handle_pulse_disconnect(self):
        if self._reconnecting or self._stopping: return
        self._reconnecting = True
        if self._poll_timer: self._poll_timer.stop()
        if self._peak_timer: self._peak_timer.stop()
        self._stop_all_peak_readers()
        if self.pulse:
            try: self.pulse.close()
            except Exception: pass
        self.pulse = None; self._module_ids.clear()
        # Los índices de sinks/flujos no sobreviven a un reinicio del servidor:
        # si se conservan, un flujo nuevo con un índice reutilizado heredaría el
        # estado de otro (p. ej. no se le aplicaría el volumen del canal).
        self._sink_name_to_index.clear(); self._auto_moved_sis.clear()
        self._volume_checked.clear(); self._move_attempts.clear()
        try: self.peaks_updated.emit({sn: 0.0 for sn in self._channel_volumes})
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
        for d in (self._auto_moved_sis, self._move_attempts):
            for k in list(d.keys()):
                if k not in current_si_idx: del d[k]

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
                "icon_name": si.proplist.get("application.icon_name", "") or ""})
            g["streams"].append((si, ch_sink))
            # OJO: el estado (volumen/mute) se lee del objeto de sink_input_list();
            # pulse.sink_input_mute(idx) con un solo argumento MUTEA la app.

            # Asignación: primero la de la app concreta (p. ej. steam:1144200);
            # si no hay, la antigua por binario (p. ej. "wine64-preloader": Gaming
            # sigue valiendo para todos los juegos de Proton sin asignación propia).
            tv = assignments.get(ident.key)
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
                    self._auto_moved_sis[si.index] = target_sink_name
                    self._move_attempts.pop(si.index, None)
                else:
                    # Se reintenta si algo (WirePlumber, el propio juego) lo saca
                    # del canal, pero con límite para no pelearse indefinidamente.
                    tries, last = self._move_attempts.get(si.index, (0, 0.0))
                    if tries < 5 and now - last >= 1.5 * tries:
                        self._move_attempts[si.index] = (tries + 1, now)
                        if self._move_stream(si.index, target_sink_name):
                            self._auto_moved_sis[si.index] = target_sink_name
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
        if (self._pick_output_target(physical) != self._active_output
                or (self._active_output and self._active_output not in phys_names)) \
                and now >= self._output_retry_at:
            self._update_output_routing()
            # Si no se pudo enrutar (p. ej. dispositivo ocupado), reintentar
            # cada 5 s en vez de en cada sondeo
            self._output_retry_at = 0.0 if self._active_output else now + 5.0
        self._poll_count += 1
        # En cada sondeo (250 ms): al conectar unos auriculares Bluetooth,
        # WirePlumber los pone por defecto y se lleva allí las apps, que sonarían
        # sin pasar por su canal (sin su volumen) hasta devolverlo a System.
        self._enforce_default_sink(server_default)
        for key, g in groups.items():
            ident = g["ident"]
            psi, pch = pick_principal_stream(g["streams"])
            state.processes.append(ProcessInfo(
                index=psi.index, name=ident.name, binary=ident.binary,
                icon_name=g["icon_name"], current_channel_sink_name=pch,
                volume=int(round(psi.volume.value_flat * 100)) if psi.volume else 100,
                mute=bool(psi.mute), app_key=key, icon_path=ident.icon_path,
                stream_count=len(g["streams"]),
                mixed_channels=len({ch for _, ch in g["streams"]}) > 1))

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
            volume = max(0, min(100, int(volume)))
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

    @pyqtSlot(str, str)
    def move_app(self, app_key, target_sink_name):
        """Mueve TODOS los flujos de una app al canal y recuerda la asignación."""
        if not self._try_lock(timeout=1.0): return
        try:
            raw = self._get_current_channels_raw()
            target_info = raw.get(target_sink_name)
            if not target_info: return
            moved = 0
            for si in self.pulse.sink_input_list():
                if self._is_our_loopback(si) or self._should_ignore_sink_input(si):
                    continue
                if self._resolver.resolve(si).key != app_key:
                    continue
                self._move_attempts.pop(si.index, None)
                if self._move_stream(si.index, target_sink_name):
                    self._auto_moved_sis[si.index] = target_sink_name
                    moved += 1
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
            key = f"lb:{sn}->master"
            lb = self._load_module("module-loopback",
                f"source={sn}.monitor sink={self.MASTER_SINK_NAME} "
                f"source_dont_move=true sink_dont_move=true{self._lb_extra}", key)
            if lb is None:
                self._unload_module(f"sink:{sn}")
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
            for k in list(self._auto_moved_sis.keys()):
                if self._auto_moved_sis[k] == sink_name:
                    del self._auto_moved_sis[k]
            self._stop_peak_reader(sink_name)
            self._unload_module(f"lb:{sink_name}->master")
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
        self._unload_module(f"lb:{sink_name}->master")
        self._unload_module(f"sink:{sink_name}")
        self._sink_name_to_index.pop(sink_name, None)

        def build(desc):
            if self._create_null_sink(sink_name, desc) is None: return False
            lb = self._load_module("module-loopback",
                f"source={sink_name}.monitor sink={self.MASTER_SINK_NAME} "
                f"source_dont_move=true sink_dont_move=true{self._lb_extra}", f"lb:{sink_name}->master")
            return lb is not None

        ok = build(new_desc)
        if not ok:
            # Deshacer: volver a dejar el canal como estaba
            self._unload_module(f"lb:{sink_name}->master")
            self._unload_module(f"sink:{sink_name}")
            build(old_desc)
        self._sink_name_to_index.pop(sink_name, None)
        # El sink nuevo nace al 100 % y sin mute: se le devuelve su estado
        # ANTES de traer las apps, para que no suenen un instante más fuerte.
        self._channel_volumes.setdefault(sink_name, 100)
        self._apply_channel_sink_state(sink_name)
        for si_idx in streams:
            if self._move_stream(si_idx, sink_name):
                self._auto_moved_sis[si_idx] = sink_name
        self._start_peak_reader(sink_name)
        if not ok:
            raise RuntimeError("No se pudo recrear el canal con el nuevo nombre")

    @pyqtSlot(str)
    def set_output_sink(self, sink_name):
        if not self._check_lock(): return
        try:
            if sink_name.startswith(self.CHANNEL_PREFIX) or sink_name == self.MASTER_SINK_NAME:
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
        return max(STRIP_MIN_W, min(STRIP_MAX_W, text_w + 24 + buttons_w + 12))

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
        self.lbl_name.setToolTip(info.name)
        self.lbl_name.setAlignment(Qt.AlignmentFlag.AlignCenter)

        if not self.is_system:
            header.addStretch(1)
            header.addWidget(self.lbl_name)
            header.addStretch(1)
            b1 = QPushButton("✎"); b1.setObjectName("IconBtn"); b1.setFixedSize(22, 22)
            b1.clicked.connect(self._ask_rename); header.addWidget(b1)
            b2 = QPushButton("×"); b2.setObjectName("IconBtnDanger"); b2.setFixedSize(22, 22)
            b2.clicked.connect(self._ask_delete); header.addWidget(b2)
        else:
            header.addWidget(self.lbl_name, 1)
        root.addWidget(header_wrap)

        line = QFrame(); line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet(f"background-color: {BORDER};"); line.setFixedHeight(1)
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
        root.addWidget(self.btn_mute)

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

    def _ask_rename(self):
        name, ok = QInputDialog.getText(self, "Renombrar", "Nuevo nombre:",
                                        text=self.lbl_name.toolTip())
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
            self.lbl_name.setToolTip(info.name)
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
        warn = QLabel(f"Todas las aplicaciones asignadas a este canal se moverán "
                      f"a <b>System</b>. Esta acción no se puede deshacer.")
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
    def __init__(self, worker):
        super().__init__()
        self.worker = worker
        self.strips: Dict[str, ChannelStrip] = {}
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
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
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

    @pyqtSlot(object)
    def on_state_updated(self, state):
        current = set(state.channels.keys())
        existing = set(self.strips.keys())
        for sn in existing - current:
            w = self.strips.pop(sn); w.setParent(None); w.deleteLater()
        ordered = sorted(current, key=lambda sn: (
            not state.channels[sn].is_system,
            state.channels[sn].name.lower()))
        current_order = []
        for i in range(self.grid.count()):
            it = self.grid.itemAt(i)
            if it is None: continue
            w = it.widget()
            if w is None or w is self.btn_add_strip: continue
            if hasattr(w, 'sink_name'): current_order.append(w.sink_name)
        if current_order != ordered:
            while self.grid.count() > 0:
                it = self.grid.takeAt(0)
                if it is None: continue
                w = it.widget()
                if w is not None and w is not self.btn_add_strip:
                    w.setParent(None)
            for sn in ordered:
                if sn not in self.strips:
                    info = state.channels[sn]
                    strip = ChannelStrip(info)
                    strip.volume_changed.connect(self.worker.set_volume)
                    strip.mute_toggled.connect(self.worker.toggle_mute)
                    strip.rename_requested.connect(self.worker.rename_channel)
                    strip.delete_requested.connect(self.worker.remove_channel)
                    self.strips[sn] = strip
                self.grid.addWidget(self.strips[sn])
            self.grid.addWidget(self.btn_add_strip)
            self.grid.addStretch(1)
        for sn in ordered:
            if sn in self.strips:
                self.strips[sn].update_state(state.channels[sn])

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
            rest = [t for t in toks[toks.index("run") + 1:] if not t.startswith("-")]
            if rest: names += [rest[0], rest[0].rsplit(".", 1)[-1]]
        return names

    def _build(self):
        m: Dict[str, str] = {}
        for d in self._data_dirs():
            appdir = os.path.join(d, "applications")
            try:
                files = [f for f in os.listdir(appdir) if f.endswith(".desktop")]
            except OSError:
                continue
            for fn in sorted(files):
                try:
                    with open(os.path.join(appdir, fn), encoding="utf-8", errors="replace") as f:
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
                keys = [desktop_id, desktop_id.rsplit(".", 1)[-1],
                        kv.get("StartupWMClass", ""), kv.get("Name", "")]
                keys += self._exec_names(kv.get("Exec", ""))
                for k in keys:
                    k = k.strip().lower()
                    if k: m.setdefault(k, icon)   # el primer directorio (usuario) manda
        self._map = m

    def icon_value_for(self, *names: str) -> str:
        """Valor Icon= del .desktop que corresponde a alguno de los nombres."""
        if self._map is None: self._build()
        names = [self.ALIASES.get((n or "").lower(), n) for n in names] + list(names)
        for n in names:
            v = self._map.get((n or "").strip().lower())
            if v: return v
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


class ProcessTable(QTableWidget):
    move_requested = pyqtSignal(str, str)   # (app_key, sink del canal)
    UNROUTED_LABEL = "— Fuera del mezclador —"

    def __init__(self):
        super().__init__()
        self._icon_cache: Dict[str, QIcon] = {}
        self._desktop_icons = DesktopIconIndex()

        self.setColumnCount(3)
        self.setHorizontalHeaderLabels(["", "APLICACIÓN", "CANAL DE AUDIO"])
        self.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.setColumnWidth(0, 44)
        self.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.setColumnWidth(2, 280)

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
                      app_name: str = "") -> QIcon:
        key = icon_path or f"{binary}|{icon_name}|{app_name}"
        if key in self._icon_cache:
            return self._icon_cache[key]
        ic = QIcon(icon_path) if icon_path else QIcon()        # 1) Steam
        if ic.isNull():                                        # 2) el que manda la app
            ic = self._icon_from_name(icon_name)
        if ic.isNull() and binary:                             # 3) tu tema, por binario
            alias = DesktopIconIndex.ALIASES.get(binary.lower(), "")
            for n in dict.fromkeys(x for x in (binary, binary.lower(), alias) if x):
                ic = QIcon.fromTheme(n)
                if not ic.isNull(): break
        if ic.isNull():                                        # 4) su .desktop
            ic = self._icon_from_name(
                self._desktop_icons.icon_value_for(binary, app_name, icon_name))
        if ic.isNull():                                        # 5) archivo por binario
            ic = self._icon_from_name(binary)
        if ic.isNull():                                        # 6) genérico
            for c in ("application-x-executable", "application-default-icon"):
                ic = QIcon.fromTheme(c)
                if not ic.isNull(): break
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
        self.rows_map = {}
        for r in range(self.rowCount()):
            it = self.item(r, 0)
            if it is not None:
                key = it.data(Qt.ItemDataRole.UserRole)
                if key is not None: self.rows_map[key] = r
        ch_map = {sn: ci.name for sn, ci in state.channels.items()}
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

        combo = no_wheel(QComboBox())
        combo.setProperty("app_key", app_key)
        self._fill_combo(combo, ch_map, unrouted=False)
        combo.setMinimumHeight(32); combo.setMaximumHeight(34)
        combo.currentIndexChanged.connect(self._on_combo_changed)
        self.setCellWidget(row, 2, combo)
        self.combos[app_key] = combo

    def _update_row(self, row, proc, ch_map):
        it0, it1 = self.item(row, 0), self.item(row, 1)
        # Icono y textos solo cuando cambian (esto corre 4 veces por segundo)
        icon_key = (proc.binary, proc.icon_name, proc.icon_path, proc.name)
        if it0.data(Qt.ItemDataRole.UserRole + 1) != icon_key:
            it0.setIcon(self._get_icon_for(proc.binary, proc.icon_name,
                                           proc.icon_path, proc.name))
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
        hint = QLabel("Cambia el canal de cada app desde el desplegable")
        hint.setObjectName("SubTitle"); h.addWidget(hint)
        l.addLayout(h)
        self.table = ProcessTable()
        self.table.move_requested.connect(self.worker.move_app)
        l.addWidget(self.table, 1)

    @pyqtSlot(object)
    def on_state_updated(self, state):
        self.table.update_state(state)

# ======================================================================
# OUTPUT PAGE
# ======================================================================
class OutputPage(QWidget):
    set_output_requested = pyqtSignal(str)
    def __init__(self, worker):
        super().__init__()
        self.worker = worker
        l = QVBoxLayout(self); l.setContentsMargins(40, 40, 40, 40); l.setSpacing(24)
        l.setAlignment(Qt.AlignmentFlag.AlignTop)
        t = QLabel("Salida Maestra (Hardware)"); t.setObjectName("PageTitle"); l.addWidget(t)
        s = QLabel("Selecciona el dispositivo físico. Solo hay que configurarlo una vez.")
        s.setObjectName("SubTitle"); s.setWordWrap(True); l.addWidget(s)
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
        info = QFrame(); info.setObjectName("ChannelStrip")
        il = QVBoxLayout(info); il.setContentsMargins(24, 20, 24, 20)
        lab = QLabel("ℹ️  Asigna cada app a un canal desde la pestaña Aplicaciones.")
        lab.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10pt; line-height: 1.4;")
        lab.setWordWrap(True); il.addWidget(lab)
        l.addWidget(info); l.addStretch()

    @pyqtSlot(object)
    def on_state_updated(self, state):
        # Solo se reconstruye si cambia la lista de dispositivos: rehacerla cada
        # 250 ms cerraba/reiniciaba el desplegable mientras lo tenías abierto.
        items = [(s["description"], s["name"]) for s in state.physical_sinks]
        current_items = [(self.combo.itemText(i), self.combo.itemData(i))
                         for i in range(self.combo.count())]
        if not self.combo.view().isVisible():
            self.combo.blockSignals(True)
            cd = self.combo.currentData()
            if items != current_items:
                self.combo.clear()
                for desc, name in items:
                    self.combo.addItem(desc, name)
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

    def _on_change(self, idx):
        if idx >= 0: self.set_output_requested.emit(self.combo.itemData(idx))

# ======================================================================
# SETTINGS PAGE
# ======================================================================
class SettingsPage(QWidget):
    prefs_changed = pyqtSignal()

    def __init__(self, tray_available: bool = False):
        super().__init__()
        self._tray_available = tray_available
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
        l.addWidget(self._build_about_card())
        l.addStretch()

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
# MAIN WINDOW
# ======================================================================
class MainWindow(QMainWindow):
    shutdown_requested = pyqtSignal()
    meters_enabled = pyqtSignal(bool)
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
        self.sidebar.setFixedWidth(240)
        for label in ("🎚️  Mezclador", "🎛️  Aplicaciones", "🎧  Salida Maestra",
                      "⚙️  Ajustes"):
            self.sidebar.addItem(QListWidgetItem(label))
        self.sidebar.setCurrentRow(0)
        ml.addWidget(self.sidebar)
        self.stack = QStackedWidget()
        self.channels_page = ChannelsPage(self.worker)
        self.apps_page = AppsPage(self.worker)
        self.output_page = OutputPage(self.worker)
        self._quitting = False          # True = cerrar de verdad (no a la bandeja)
        self._tray_hint_shown = False
        self._tray: Optional[QSystemTrayIcon] = None
        self.settings_page = SettingsPage(QSystemTrayIcon.isSystemTrayAvailable())
        self.settings_page.prefs_changed.connect(self._update_tray)
        self.stack.addWidget(self.channels_page)
        self.stack.addWidget(self.apps_page)
        self.stack.addWidget(self.output_page)
        self.stack.addWidget(self.settings_page)
        ml.addWidget(self.stack)
        self.sidebar.currentRowChanged.connect(self.stack.setCurrentIndex)

        self.worker.state_updated.connect(self.channels_page.on_state_updated)
        self.worker.state_updated.connect(self.apps_page.on_state_updated)
        self.worker.state_updated.connect(self.output_page.on_state_updated)
        self.worker.peaks_updated.connect(self.channels_page.on_peaks_updated)

        self.worker.error_occurred.connect(self._on_fatal_error)
        self.worker.operation_finished.connect(self._on_op_finished)
        self.worker.finished.connect(lambda: log("WORKER", "finished"))
        self.worker.finished.connect(self.thread.quit, Qt.ConnectionType.DirectConnection)
        self.shutdown_requested.connect(self.worker.stop)
        self.meters_enabled.connect(self.worker.set_meters_enabled)
        self._meters_on = True
        self.channels_page.add_channel_requested.connect(self.worker.add_channel)
        self.output_page.set_output_requested.connect(self.worker.set_output_sink)
        self.thread.started.connect(self.worker.start)
        self.thread.start()
        self._update_tray()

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
        on = self.isVisible() and not self.isMinimized()
        if on != self._meters_on:
            self._meters_on = on
            self.meters_enabled.emit(on)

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
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/korvex-{os.getuid()}"
    return os.path.join(base, "korvex-audio-console.sock")

def _notify_running_instance() -> bool:
    """Si ya hay una ventana abierta, le pide que se muestre y devuelve True.
    Dos instancias a la vez se borrarían los canales la una a la otra
    (cada una limpia al arrancar los módulos korvex_* que encuentra)."""
    sock = QLocalSocket()
    sock.connectToServer(_instance_socket_path())
    if not sock.waitForConnected(500): return False
    sock.abort()   # basta con conectar: la otra instancia se muestra al recibirla
    return True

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
            if c: c.disconnectFromServer()
            w.show_from_tray()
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
    sys.exit(code)

if __name__ == "__main__":
    main()