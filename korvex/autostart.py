"""Arranque con el sistema (~/.config/autostart) y migración desde el
nombre anterior de la app (KORVEX Stream Deck)."""

import os, shutil, sys
from typing import Optional

from korvex.log import log
from korvex.prefs import load_ui_prefs


def _autostart_path() -> str:
    return os.path.expanduser("~/.config/autostart/korvex-audio-console.desktop")

def is_autostart_enabled() -> bool:
    return os.path.exists(_autostart_path())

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

def disable_autostart() -> bool:
    try:
        path = _autostart_path()
        if os.path.exists(path): os.remove(path)
        return True
    except Exception as e:
        log("ERROR", f"disable_autostart: {e}")
        return False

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
