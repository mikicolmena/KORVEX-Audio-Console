"""Preferencias de la interfaz (ui.json). Van aparte de config.json, que es
del hilo de audio, para que nunca escriban los dos el mismo archivo."""

import json, os

from korvex.log import log


# Preferencias de la interfaz (hilo principal). Van aparte de config.json, que
# es del hilo de audio, para que nunca escriban los dos el mismo archivo.
# Todo lo opcional viene desactivado de fábrica (salvo buscar actualizaciones)
UI_DEFAULTS = {"tray_on_close": False, "start_minimized": False,
               "tray_icon": False,               # icono en la bandeja con control rápido
               "shortcuts_enabled": False,       # atajos globales de KDE
               "osd_enabled": False,             # aviso en pantalla al usar un atajo
               "eq_analyzer": False,             # analizador de espectro en el Ecualizador
               "check_updates": True, "last_update_check": 0.0,
               "language": "auto"}               # "auto" (el del sistema), "es" o "en"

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
