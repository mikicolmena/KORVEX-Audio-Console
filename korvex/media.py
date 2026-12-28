"""Música: reproducir / pausar, siguiente y anterior (Stream Deck, --action).

Habla con los reproductores por MPRIS (D-Bus): Spotify, el navegador,
Jellyfin, VLC… Todo va en un hilo aparte: un reproductor colgado no congela
la ventana (cada llamada espera como mucho CALL_MS).

A qué reproductor va cada orden (``plan``):

* Reproducir / pausar: si algo suena, se pausa todo lo que suena; si no,
  vuelve a sonar el último que sonó (o el primero en pausa).
* Siguiente / anterior: al que suena (el último que empezó a sonar si son
  varios); si no suena nada, al último que sonó.

El estado que se manda a la Stream Deck (``media`` en korvex.ipc) solo dice
si suena algo y cuántos reproductores hay. Se actualiza con las señales de
los reproductores (sin sondeos) y solo mientras alguien lo usa.
"""

import time
from typing import Dict, List, Optional, Sequence, Tuple

from PyQt6.QtCore import QObject, QThread, QTimer, pyqtSignal, pyqtSlot

from korvex.log import log, log_once

try:
    from PyQt6 import QtDBus
    _MSG = QtDBus.QDBusMessage
except ImportError:                 # PyQt sin QtDBus: no hay control de música
    QtDBus, _MSG = None, "PyQt_PyObject"

PREFIX = "org.mpris.MediaPlayer2."
PATH = "/org/mpris/MediaPlayer2"
PLAYER_IFACE = "org.mpris.MediaPlayer2.Player"
PROPS_IFACE = "org.freedesktop.DBus.Properties"
# playerctld reenvía al último reproductor: mandarle también a él repetiría la orden
SKIP = frozenset({PREFIX + "playerctld"})
OPS = {"playpause": None, "next": "Next", "previous": "Previous"}
CALL_MS = 300
MAX_PLAYERS = 16
MAX_QUEUED = 4               # órdenes esperando al hilo; más se descartan
REFRESH_MS = 120             # señales seguidas (cambio de canción…): una consulta
SLOW_S = 30.0                # un reproductor que no contesta se deja de preguntar un rato
_TIMEOUT = object()


def plan(players: Sequence[Tuple[str, str]], last: Optional[str], op: str) -> List[Tuple[str, str]]:
    """players: [(nombre D-Bus, PlaybackStatus)] -> [(nombre, método MPRIS)]."""
    names = [n for n, _s in players]
    playing = [n for n, s in players if s == "Playing"]
    paused = [n for n, s in players if s == "Paused"]
    if op == "playpause":
        if playing: return [(n, "Pause") for n in playing]
        target = last if last in names else (paused or names or [None])[0]
        return [(target, "Play")] if target else []
    method = OPS.get(op)
    if not method: return []
    if playing:
        target = last if last in playing else playing[0]
    else:
        target = last if last in names else (paused or names or [None])[0]
    return [(target, method)] if target else []


def summary(players: Sequence[Tuple[str, str]]) -> dict:
    return {"playing": any(s == "Playing" for _n, s in players), "players": len(players)}


class _MediaWorker(QObject):
    """Vive en su hilo: aquí van las llamadas que esperan respuesta."""
    changed = pyqtSignal(dict)
    done = pyqtSignal()

    def __init__(self):
        super().__init__()
        self._bus = None
        self._dbus = None
        self._last: Optional[str] = None
        self._status: Dict[str, str] = {}
        self._summary: Optional[dict] = None
        self._timer: Optional[QTimer] = None
        self._slow: Dict[str, float] = {}       # nombre -> hasta cuándo no se le pregunta

    @pyqtSlot()
    def start(self):
        try:
            if QtDBus is None: raise RuntimeError("PyQt6 sin QtDBus")
            bus = QtDBus.QDBusConnection.sessionBus()
            if not bus.isConnected(): raise RuntimeError("sin bus de sesión")
        except Exception as e:
            log_once("MEDIA", f"control de música no disponible: {e}"); return
        self._dbus, self._bus = QtDBus, bus
        self._timer = QTimer(self); self._timer.setSingleShot(True)
        self._timer.setInterval(REFRESH_MS)
        self._timer.timeout.connect(self.refresh)
        bus.connect("", PATH, PROPS_IFACE, "PropertiesChanged", self._on_signal)
        bus.connect("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                    "NameOwnerChanged", self._on_name)
        self.refresh()

    def _call(self, service: str, path: str, iface: str, method: str, *args):
        msg = self._dbus.QDBusMessage.createMethodCall(service, path, iface, method)
        if args: msg.setArguments(list(args))
        reply = self._bus.call(msg, self._dbus.QDBus.CallMode.Block, CALL_MS)
        if reply.type() != self._dbus.QDBusMessage.MessageType.ReplyMessage:
            err = reply.errorName() or ""
            return _TIMEOUT if err.endswith((".NoReply", ".Timeout", ".TimedOut")) else None
        a = reply.arguments()
        return a[0] if a else None

    def players(self) -> List[Tuple[str, str]]:
        names = self._call("org.freedesktop.DBus", "/org/freedesktop/DBus",
                           "org.freedesktop.DBus", "ListNames") or []
        if names is _TIMEOUT: names = []
        out, now = [], time.monotonic()
        for n in sorted(str(x) for x in names):
            if not n.startswith(PREFIX) or n in SKIP: continue
            if self._slow.get(n, 0.0) > now: continue       # colgado hace poco
            st = self._call(n, PATH, PROPS_IFACE, "Get", PLAYER_IFACE, "PlaybackStatus")
            if st is _TIMEOUT:
                log_once("MEDIA", f"un reproductor no contesta ({n[len(PREFIX):]}): se ignora un rato")
                self._slow[n] = now + SLOW_S; continue
            self._slow.pop(n, None)
            out.append((n, st if isinstance(st, str) else "Stopped"))
            if len(out) >= MAX_PLAYERS: break
        # El último que EMPIEZA a sonar es al que van siguiente / anterior
        for n, s in out:
            if s == "Playing" and self._status.get(n) != "Playing": self._last = n
        self._status = dict(out)
        if self._last is not None and self._last not in self._status: self._last = None
        return out

    @pyqtSlot()
    def refresh(self):
        if self._bus is None: return
        try: info = summary(self.players())
        except Exception as e:
            log_once("MEDIA", f"no se pudo leer el estado de la música: {e!r}"); return
        if info != self._summary:
            self._summary = info
            self.changed.emit(info)

    @pyqtSlot(str)
    def command(self, op: str):
        try:
            if self._bus is None: self.start()
            if self._bus is None: return
            steps = plan(self.players(), self._last, op)
            if not steps: log_once("MEDIA", "no hay ningún reproductor de música abierto")
            for name, method in steps:
                msg = self._dbus.QDBusMessage.createMethodCall(name, PATH, PLAYER_IFACE, method)
                self._bus.send(msg)            # sin esperar respuesta
                if method != "Pause": self._last = name
            if self._timer is not None: self._timer.start()
        except Exception as e:
            log_once("MEDIA", f"orden de música: {e!r}")
        finally:
            self.done.emit()

    @pyqtSlot(_MSG)
    def _on_signal(self, msg):
        try:
            if msg.arguments() and msg.arguments()[0] != PLAYER_IFACE: return
        except Exception:
            pass
        if self._timer is not None and not self._timer.isActive(): self._timer.start()

    @pyqtSlot(_MSG)
    def _on_name(self, msg):
        try: name = str(msg.arguments()[0])
        except Exception: return
        if name.startswith(PREFIX) and self._timer is not None and not self._timer.isActive():
            self._timer.start()


class MediaControl(QObject):
    """Lo que usa la ventana: ``command("next")``. El hilo arranca la
    primera vez que hace falta (una orden o una Stream Deck suscrita)."""
    changed = pyqtSignal(dict)          # {"playing": bool, "players": int}
    _command = pyqtSignal(str)
    _start = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._thread: Optional[QThread] = None
        self._worker: Optional[_MediaWorker] = None
        self._queued = 0

    @pyqtSlot()
    def start(self):
        if self._thread is not None: return
        self._thread = QThread(); self._thread.setObjectName("korvex-media")
        self._worker = _MediaWorker()
        self._worker.moveToThread(self._thread)
        self._thread.finished.connect(self._worker.deleteLater)
        self._worker.changed.connect(self.changed)
        self._worker.done.connect(self._on_done)
        self._command.connect(self._worker.command)
        self._start.connect(self._worker.start)
        self._thread.start()
        self._start.emit()

    def command(self, op: str) -> bool:
        if op not in OPS: return False
        self.start()
        if self._queued >= MAX_QUEUED:
            log_once("MEDIA", "demasiadas órdenes de música seguidas: se descartan")
            return False
        self._queued += 1
        self._command.emit(op)
        return True

    def _on_done(self):
        self._queued = max(0, self._queued - 1)

    def stop(self):
        if self._thread is None: return
        self._thread.quit()
        if not self._thread.wait(1000):
            log("MEDIA", "el hilo de la música no terminó a tiempo")
        self._thread = None
