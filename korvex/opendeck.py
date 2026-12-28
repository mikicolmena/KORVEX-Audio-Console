"""Plugin de KORVEX para OpenDeck (Stream Deck en Linux): dónde está y cómo
se instala. Sin Qt: se usa también desde la terminal con
``korvex-audio-console --install-opendeck-plugin``."""

import json, os, shutil
from typing import List, Optional

PLUGIN_ID = "com.korvex.audioconsole.sdPlugin"
FLATPAK_ID = "me.amankhanna.opendeck"


def plugin_source_dir() -> Optional[str]:
    """La carpeta del plugin que trae esta versión de KORVEX (instalada con el
    .deb en /usr/lib/korvex-audio-console/opendeck/, o en el repositorio)."""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(here, "opendeck", PLUGIN_ID)
    return path if os.path.isfile(os.path.join(path, "manifest.json")) else None


def _config_home() -> str:
    return os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")


def opendeck_plugin_dirs() -> List[str]:
    """Carpetas de plugins de OpenDeck de este usuario: la del paquete
    normal (.deb/AUR) y, si está instalado, la del Flatpak."""
    dirs = [os.path.join(_config_home(), "opendeck", "plugins")]
    flatpak = os.path.expanduser(f"~/.var/app/{FLATPAK_ID}")
    if os.path.isdir(flatpak):
        dirs.append(os.path.join(flatpak, "config", "opendeck", "plugins"))
    return dirs


def opendeck_present() -> bool:
    """¿Hay OpenDeck en el sistema (instalado o ya usado alguna vez)?"""
    return bool(shutil.which("opendeck")) or os.path.isdir(os.path.join(_config_home(), "opendeck")) \
        or os.path.isdir(os.path.expanduser(f"~/.var/app/{FLATPAK_ID}"))


def _version(manifest_dir: str) -> str:
    try:
        with open(os.path.join(manifest_dir, "manifest.json"), encoding="utf-8") as f:
            return str(json.load(f).get("Version", ""))
    except (OSError, ValueError):
        return ""


def installed_version() -> str:
    """Versión del plugin instalada en OpenDeck ("" si no está)."""
    for d in opendeck_plugin_dirs():
        v = _version(os.path.join(d, PLUGIN_ID))
        if v: return v
    return ""


def install_plugin() -> List[str]:
    """Copia (o actualiza) el plugin en las carpetas de OpenDeck. Devuelve
    dónde se instaló. OpenDeck lo carga al volver a abrirse."""
    src = plugin_source_dir()
    if src is None:
        raise FileNotFoundError("no se encuentra el plugin de OpenDeck de KORVEX")
    done = []
    for d in opendeck_plugin_dirs():
        dest = os.path.join(d, PLUGIN_ID)
        os.makedirs(d, exist_ok=True)
        tmp = dest + ".new"
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.copytree(src, tmp, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        os.chmod(os.path.join(tmp, "plugin.py"), 0o755)
        # Sustituir de golpe: OpenDeck nunca ve el plugin a medio copiar
        old = dest + ".old"
        shutil.rmtree(old, ignore_errors=True)
        if os.path.exists(dest): os.replace(dest, old)
        os.replace(tmp, dest)
        shutil.rmtree(old, ignore_errors=True)
        done.append(dest)
    return done


def _vtuple(v: str):
    """"1.11.6" -> (1, 11, 6); None si no es una versión."""
    try: return tuple(int(x) for x in v.strip().lstrip("v").split("."))
    except (ValueError, AttributeError): return None


def auto_update() -> List[str]:
    """Al arrancar KORVEX: si el plugin ya está instalado en OpenDeck pero es
    más antiguo (se actualizó la app), se pone el nuevo. Si no está
    instalado no se toca nada (eso lo decide el usuario en Ajustes). Uno MÁS
    NUEVO tampoco se toca: antes un KORVEX antiguo volvía a poner su plugin
    encima del que se había actualizado desde la tienda de OpenDeck."""
    from korvex.meta import APP_VERSION
    v = installed_version()
    if not v or v == APP_VERSION or plugin_source_dir() is None: return []
    cur, mine = _vtuple(v), _vtuple(APP_VERSION)
    if cur is not None and mine is not None and cur > mine: return []
    if _version(plugin_source_dir()) != APP_VERSION: return []
    return install_plugin()


def cli_install() -> int:
    try:
        for d in install_plugin(): print(f"Plugin de OpenDeck instalado en {d}")
    except OSError as e:
        print(f"No se pudo instalar el plugin de OpenDeck: {e}")
        return 1
    print("Reinicia OpenDeck para cargarlo (o para usar la versión nueva).")
    return 0
