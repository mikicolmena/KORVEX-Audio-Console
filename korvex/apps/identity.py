"""Identidad de una app a partir de su flujo de audio: nombres legibles,
binarios genéricos (Wine, Python…) y elección del flujo principal."""

import os, re
from dataclasses import dataclass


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

def pick_principal_stream(streams: list):
    """Flujo principal de una app: el que está sonando (no pausado), dentro de
    un canal del mezclador y, a igualdad, el más antiguo (índice más bajo:
    suele ser el audio principal del juego; los siguientes son voz, UI…).
    `streams` es una lista de (sink_input, canal)."""
    return min(streams, key=lambda sc: (bool(sc[0].corked), sc[1] == "unknown", sc[0].index))
