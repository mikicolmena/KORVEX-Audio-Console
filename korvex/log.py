"""Registro: consola y, desde setup_file_log(), también un archivo rotativo en
~/.local/state/korvex-audio-console/ (útil para diagnosticar fallos: la app
suele arrancar sin terminal, desde el menú o con el sistema)."""

import os
import threading
import time
from collections import OrderedDict
from typing import Optional

LOG_MAX_BYTES = 1_000_000          # al pasar de 1 MB: korvex.log -> korvex.log.1

_file_lock = threading.Lock()      # se escribe desde el hilo de audio y el de la interfaz
_file_path: Optional[str] = None


def log_dir() -> str:
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return os.path.join(base, "korvex-audio-console")


def log_file_path() -> Optional[str]:
    """Ruta del registro actual (None si no se está guardando en archivo)."""
    return _file_path


def setup_file_log() -> Optional[str]:
    """Empieza a guardar el registro en archivo. Devuelve su ruta."""
    global _file_path
    try:
        os.makedirs(log_dir(), exist_ok=True)
        _file_path = os.path.join(log_dir(), "korvex.log")
        _rotate_if_big()
        with open(_file_path, "a", encoding="utf-8") as f:
            f.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
    except OSError as e:
        _file_path = None
        print(f"[Korvex/LOG] no se puede escribir el registro: {e}", flush=True)
    return _file_path


def _rotate_if_big():
    try:
        if _file_path and os.path.getsize(_file_path) > LOG_MAX_BYTES:
            os.replace(_file_path, _file_path + ".1")
    except OSError:
        pass


def log(tag: str, msg: str):
    line = f"[Korvex/{tag}] {msg}"
    print(line, flush=True)
    if _file_path is None:
        return
    with _file_lock:
        try:
            _rotate_if_big()
            with open(_file_path, "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%H:%M:%S')} {line}\n")
        except OSError:
            pass


LOG_ONCE_MAX = 1000
_logged_once: "OrderedDict[str, None]" = OrderedDict()
_once_lock = threading.Lock()


def log_once(tag: str, msg: str):
    """Igual que log(), pero cada mensaje distinto solo se imprime una vez
    (para errores dentro del bucle de sondeo que se repetirían cada 250 ms)."""
    key = f"{tag}|{msg}"
    with _once_lock:
        if key in _logged_once:
            _logged_once.move_to_end(key)      # sigue repitiéndose: se recuerda más
            return
        # Muchos mensajes llevan índices o PIDs: sin límite crecería sin parar en
        # una sesión de semanas en la bandeja. Se olvidan los más antiguos (antes
        # se borraba todo de golpe y volvían a salir los que aún se repetían).
        _logged_once[key] = None
        if len(_logged_once) > LOG_ONCE_MAX: _logged_once.popitem(last=False)
    log(tag, msg)
