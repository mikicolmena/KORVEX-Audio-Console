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

Si una tecla «Sonando» lo pide (``set_nowplaying``), además se lee qué suena
y su portada (ver korvex.nowplaying) y sale por ``nowplaying``.
"""

import time
from typing import Dict, List, Optional, Sequence, Tuple

from PyQt6.QtCore import QObject, QThread, QTimer, pyqtSignal, pyqtSlot

from korvex import nowplaying as np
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
ROOT_IFACE = "org.mpris.MediaPlayer2"
ART_TIMEOUT_MS = 5000        # portada por https (Spotify…)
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
    now = pyqtSignal(object)            # lo que suena (dict) o None; ver _update_now

    def __init__(self):
        super().__init__()
        self._bus = None
        self._dbus = None
        self._last: Optional[str] = None
        self._status: Dict[str, str] = {}
        self._summary: Optional[dict] = None
        self._timer: Optional[QTimer] = None
        self._slow: Dict[str, float] = {}       # nombre -> hasta cuándo no se le pregunta
        self._np = False                        # alguien quiere «Sonando»
        self._now_key = None                    # (reproductor, portada, título) enseñado
        self._apps: Dict[str, dict] = {}        # nombre -> Identity / DesktopEntry
        self._net = None
        self._reply = None                      # portada por https en curso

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
        if self._np:
            try: self._update_now()
            except Exception as e:
                log_once("MEDIA", f"no se pudo leer qué suena: {e!r}")

    @pyqtSlot(bool)
    def set_nowplaying(self, on: bool):
        if on == self._np: return
        self._np = on
        self._now_key = None
        self._abort_art()
        if on:
            if self._bus is None: self.start()
            else: self._update_now()

    # ---------------- «Sonando» ----------------
    def _meta(self, name: str) -> dict:
        m = self._call(name, PATH, PROPS_IFACE, "Get", PLAYER_IFACE, "Metadata")
        return m if isinstance(m, dict) else {}

    def _app(self, name: str) -> dict:
        if name not in self._apps:
            a = self._call(name, PATH, PROPS_IFACE, "GetAll", ROOT_IFACE)
            a = a if isinstance(a, dict) else {}
            entry = str(a.get("DesktopEntry") or "")[:200]
            if len(self._apps) > 32: self._apps.clear()
            self._apps[name] = {"player": str(a.get("Identity") or name[len(PREFIX):])[:80],
                                "entry": entry, "icon": np.desktop_icon(entry)}
        return self._apps[name]

    def _update_now(self):
        """Qué se enseña en «Sonando». Solo pregunta los metadatos de los que
        suenan (o del que se enseñaría si no suena nada)."""
        status = self._status
        playing = [n for n, s in status.items() if s == "Playing"]
        if playing:
            cands = [(n, "Playing", self._meta(n)) for n in sorted(playing)]
        else:
            n = np.pick([(n, s, {}) for n, s in sorted(status.items())], self._last)
            cands = [(n, status[n], self._meta(n))] if n else []
        name = np.pick(cands, self._last)
        if name is None:
            if self._now_key is not None:
                self._now_key = None; self._abort_art(); self.now.emit(None)
            return
        meta = next(m for n, _s, m in cands if n == name)
        url = np.art_url(meta)
        info = dict(self._app(name), **np.track(meta))
        key = (name, url, info["title"], info["artist"])
        if key == self._now_key: return
        self._now_key = key
        self._abort_art()
        if url.startswith(("http://", "https://")):
            self.now.emit(dict(info, art=None))         # el icono mientras llega
            self._fetch_art(url, key, info)
        else:
            self.now.emit(dict(info, art=np.read_local_art(url) if url else None))

    def _abort_art(self):
        r, self._reply = self._reply, None
        if r is not None:
            try: r.abort(); r.deleteLater()
            except RuntimeError: pass

    def _fetch_art(self, url: str, key, info: dict):
        try:
            from PyQt6.QtCore import QUrl
            from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkRequest
        except ImportError:
            return
        if self._net is None: self._net = QNetworkAccessManager(self)
        req = QNetworkRequest(QUrl(url))
        req.setTransferTimeout(ART_TIMEOUT_MS)
        req.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                         QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
        reply = self._net.get(req)
        self._reply = reply

        def progress(got, _total):
            if got > np.MAX_ART_BYTES: reply.abort()

        def finished():
            if self._reply is reply: self._reply = None
            ok = reply.error() == reply.NetworkError.NoError
            data = bytes(reply.readAll()) if ok else b""
            reply.deleteLater()
            if self._now_key == key and ok and 0 < len(data) <= np.MAX_ART_BYTES:
                self.now.emit(dict(info, art=data))
        reply.downloadProgress.connect(progress)
        reply.finished.connect(finished)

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
    # «Sonando»: {"id", "title", "artist", "player", "image", "image_paused"} o None
    nowplaying = pyqtSignal(object)
    _command = pyqtSignal(str)
    _start = pyqtSignal()
    _np = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._thread: Optional[QThread] = None
        self._worker: Optional[_MediaWorker] = None
        self._queued = 0
        self._now_id = 0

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
        self._np.connect(self._worker.set_nowplaying)
        self._worker.now.connect(self._on_now)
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

    @pyqtSlot(bool)
    def set_nowplaying(self, on: bool):
        """Una tecla «Sonando» en la Stream Deck (o ya ninguna)."""
        if on: self.start()
        if self._thread is not None: self._np.emit(bool(on))

    def _on_now(self, info):
        """Hilo de la interfaz: aquí se dibuja la tecla (QIcon del tema)."""
        if info is None:
            self.nowplaying.emit(None); return
        try:
            imgs = np.key_images(info.get("art"), info.get("icon", ""), info.get("entry", ""))
        except Exception as e:
            log_once("MEDIA", f"no se pudo dibujar la portada: {e!r}"); imgs = None
        self._now_id += 1
        self.nowplaying.emit({"id": self._now_id, "title": info.get("title", ""),
                              "artist": info.get("artist", ""), "player": info.get("player", ""),
                              **(imgs or {"image": "", "image_paused": ""})})

    def _on_done(self):
        self._queued = max(0, self._queued - 1)

    def stop(self):
        if self._thread is None: return
        self._thread.quit()
        if not self._thread.wait(1000):
            log("MEDIA", "el hilo de la música no terminó a tiempo")
        self._thread = None
