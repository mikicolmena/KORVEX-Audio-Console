"""Copia de seguridad de los ajustes: exportar a un archivo e importarlo.

El archivo es un JSON con la configuración del audio (config.json) y la de la
interfaz (ui.json). Importar escribe ambos y la app se reinicia para usarlos
(ver MainWindow.import_config y korvex.app.main)."""

import json
import os
import shutil
import time

from korvex.i18n import tr
from korvex.meta import APP_NAME, APP_VERSION
from korvex.prefs import UI_DEFAULTS, _ui_prefs_path

FORMAT = "korvex-backup"
FORMAT_VERSION = 1
MAX_SIZE = 2_000_000            # un respaldo real ocupa unos pocos KB


def config_dir() -> str:
    return os.path.expanduser("~/.config/korvex-audio-console")


def _read_json(path: str):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def export_backup(path: str) -> None:
    """Guarda los ajustes actuales en `path`. Lanza OSError si no puede."""
    data = {
        "format": FORMAT, "format_version": FORMAT_VERSION,
        "app": APP_NAME, "app_version": APP_VERSION,
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "config": _read_json(os.path.join(config_dir(), "config.json")) or {},
        "ui": _read_json(_ui_prefs_path()) or {},
    }
    # Esto es de este equipo, no de los ajustes: no se lleva a otro
    data["ui"].pop("last_update_check", None)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def read_backup(path: str) -> dict:
    """Lee y comprueba un archivo de copia. Lanza ValueError con un mensaje
    para el usuario si no es válido."""
    try:
        if os.path.getsize(path) > MAX_SIZE:
            raise ValueError(tr("El archivo es demasiado grande para ser una copia de KORVEX."))
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except OSError as e:
        raise ValueError(tr("No se pudo leer el archivo: {error}", error=e.strerror or e))
    except ValueError as e:
        if isinstance(e, json.JSONDecodeError):
            raise ValueError(tr("El archivo no es una copia de KORVEX (no es JSON válido)."))
        raise
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError(tr("El archivo no es una copia de seguridad de KORVEX."))
    try: version = int(data.get("format_version") or 0)
    except (TypeError, ValueError, OverflowError): version = -1
    if version < 0:
        raise ValueError(tr("La copia está incompleta o dañada."))
    if version > FORMAT_VERSION:
        raise ValueError(tr("La copia es de una versión más nueva de KORVEX. Actualiza primero."))
    if not isinstance(data.get("config"), dict) or not isinstance(data.get("ui"), dict):
        raise ValueError(tr("La copia está incompleta o dañada."))
    if not isinstance(data["config"].get("channels", []), list):
        raise ValueError(tr("La copia está dañada (lista de canales)."))
    return data


def describe(data: dict) -> str:
    """Resumen para pedir confirmación antes de importar."""
    chans = [c["name"] for c in data["config"].get("channels", [])
             if isinstance(c, dict) and isinstance(c.get("name"), str) and c["name"]]
    apps = data["config"].get("assignments")
    n_apps = len(apps) if isinstance(apps, dict) else 0
    return tr("Copia del {date} (KORVEX {version}).\nCanales: {channels}.\n"
              "Apps con canal asignado: {apps}.",
              date=data.get("created", "?"), version=data.get("app_version", "?"),
              channels=", ".join(chans) or tr("ninguno"), apps=n_apps)


def apply_backup(data: dict) -> None:
    """Escribe los ajustes de la copia. Debe llamarse con el audio PARADO.
    Los archivos actuales se guardan antes como *.before-import."""
    os.makedirs(config_dir(), exist_ok=True)
    cfg_path = os.path.join(config_dir(), "config.json")
    ui_path = _ui_prefs_path()
    for path in (cfg_path, ui_path):
        if os.path.isfile(path):
            shutil.copy2(path, path + ".before-import")
    ui = {k: v for k, v in data["ui"].items() if k in UI_DEFAULTS and k != "last_update_check"}
    current_ui = _read_json(ui_path) or {}
    if "last_update_check" in current_ui:
        ui["last_update_check"] = current_ui["last_update_check"]
    for path, content in ((cfg_path, data["config"]), (ui_path, ui)):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(content, f, indent=4, ensure_ascii=False)
        os.replace(tmp, path)
