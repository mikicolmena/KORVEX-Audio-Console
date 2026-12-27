"""Registro: consola y, desde setup_file_log(), también un archivo rotativo en
~/.local/state/korvex-audio-console/ (útil para diagnosticar fallos: la app
suele arrancar sin terminal, desde el menú o con el sistema)."""

import os
import sys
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


LIMIT_PER_MIN = 30
_limited: dict = {}                # tag -> [tokens, último, omitidos]
_limited_lock = threading.Lock()


def log_limited(tag: str, msg: str):
    """Igual que log(), pero como mucho ~30 líneas por minuto de cada tag.
    Para lo que puede llegar en ráfaga desde fuera (órdenes de --action o de
    un script): sin esto, un script desbocado llenaba el registro y se perdía
    lo útil. Al volver a escribir, dice cuántas se omitieron."""
    now = time.monotonic()
    with _limited_lock:
        st = _limited.setdefault(tag, [float(LIMIT_PER_MIN), now, 0])
        st[0] = min(float(LIMIT_PER_MIN), st[0] + (now - st[1]) * LIMIT_PER_MIN / 60.0)
        st[1] = now
        if st[0] < 1.0:
            st[2] += 1; return
        st[0] -= 1.0
        skipped, st[2] = st[2], 0
    if skipped: msg += f"  (y {skipped} parecidas omitidas)"
    log(tag, msg)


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


def install_excepthook():
    """Un error que se escapa de un slot de Qt (o del hilo de audio) va al
    registro de KORVEX, no solo a la terminal: abierta desde el menú o la
    bandeja nadie lo veía. Cada error distinto se apunta una vez (con su
    traza) para no llenar el disco si se repite cada sondeo. La app sigue
    (algunas versiones de PyQt, sin un sys.excepthook propio, la abortan)."""
    import traceback

    def hook(etype, value, tb):
        if issubclass(etype, KeyboardInterrupt):
            sys.__excepthook__(etype, value, tb); return
        where = traceback.extract_tb(tb)[-1] if tb else None
        at = f" ({os.path.basename(where.filename)}:{where.lineno} {where.name})" if where else ""
        key = f"{etype.__name__}: {value}{at}"
        with _once_lock:
            first = key not in _logged_once
        log_once("ERROR", f"error no controlado: {key}")
        if first:
            for line in "".join(traceback.format_exception(etype, value, tb)).rstrip().splitlines():
                log("ERROR", line)

    sys.excepthook = hook
