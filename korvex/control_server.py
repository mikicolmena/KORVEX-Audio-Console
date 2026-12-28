"""Servidor del canal de control (ver korvex.ipc para el protocolo).

Vive en el hilo de la interfaz. Atiende órdenes (``--action``, atajos de
otros escritorios, plugin de Stream Deck) y, a quien se suscribe, le manda el
estado SOLO cuando cambia: sin sondeos ni vúmetros, para no gastar CPU."""

import json, time
from typing import Callable, Dict, Optional

from PyQt6.QtCore import QObject, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

from korvex.ipc import MAX_LINE, abstract_name, deck_state, encode_state, peer_allowed
from korvex.log import log, log_once
from korvex.meta import APP_VERSION


class ControlServer(QObject):
    MAX_CLIENTS = 32                  # una Stream Deck usa 1; más es un error
    MAX_PENDING_WRITE = 1 << 20       # un cliente que no lee: se le cierra
    MIN_PUSH_INTERVAL = 0.25          # como mucho 4 estados por segundo
    # Órdenes por conexión: 100/s seguidas (ráfagas de hasta 200). Una
    # Stream Deck manda ~25/s por rueda; un cliente desbocado no atasca nada
    ACTION_RATE, ACTION_BURST = 100.0, 200.0
    # Y entre todas: abrir una conexión nueva por cada ráfaga ya no se salta
    # el límite (cada una empezaba con su ráfaga llena)
    GLOBAL_RATE, GLOBAL_BURST = 300.0, 1000.0
    subscribed = pyqtSignal()         # alguien quiere el estado (arranca la música)
    meters_wanted = pyqtSignal(list)  # vúmetros que quieren los clientes (todos juntos)
    MAX_METERS = 16                   # por cliente (una Stream Deck+ tiene 4 ruedas)
    METERS_MAX_PENDING = 64 << 10     # cliente que no lee: se saltan niveles, no se cierra
    nowplaying_wanted = pyqtSignal(bool)  # alguna Stream Deck tiene una tecla «Sonando»

    def __init__(self, path: str, on_action: Callable[[str], None],
                 on_show: Callable[[], None], parent=None, abstract: Optional[str] = ""):
        super().__init__(parent)
        self.path = path
        self._on_action, self._on_show = on_action, on_show
        self._server = QLocalServer(self)
        self._server.newConnection.connect(lambda: self._on_conn(self._server, False))
        # Socket abstracto para OpenDeck en Flatpak (ver korvex.ipc). None = sin él
        self.abstract = abstract_name() if abstract == "" else abstract
        self._abstract: Optional[QLocalServer] = None
        self._clients: Dict[QLocalSocket, dict] = {}
        self._global = {"tokens": self.GLOBAL_BURST, "t": time.monotonic()}
        self._latest = None               # último AppState sin resumir
        self._snapshot: Optional[dict] = None
        self._base: Optional[dict] = None     # deck_state del último AppState
        self.media = {"playing": False, "players": 0}
        self._now_line = b"nowplaying null\n"   # lo que suena, ya codificado
        self._now_wanted = False
        self._encoded: bytes = b""
        self._dirty = False               # hay un resumen nuevo sin mandar
        self._last_push = 0.0
        self._push_timer = QTimer(self); self._push_timer.setSingleShot(True)
        self._push_timer.timeout.connect(self._push)

    # ---------------- Servidor ----------------
    def listen(self) -> bool:
        QLocalServer.removeServer(self.path)    # socket huérfano de un cierre brusco
        if not self._server.listen(self.path):
            log("START", f"instancia única no disponible: {self._server.errorString()}")
            return False
        self._listen_abstract()
        return True

    def _listen_abstract(self):
        """Opcional: si falla (nombre ocupado por otro usuario…), todo sigue
        igual salvo OpenDeck en Flatpak sin el permiso extra."""
        if not self.abstract: return
        srv = QLocalServer(self)
        srv.setSocketOptions(QLocalServer.SocketOption.AbstractNamespaceOption)
        if srv.listen(self.abstract):
            srv.newConnection.connect(lambda: self._on_conn(srv, True))
            self._abstract = srv
        else:
            log("IPC", f"socket para OpenDeck en Flatpak no disponible: {srv.errorString()}")
            srv.deleteLater()

    def close(self):
        for c in list(self._clients): c.abort()
        self._server.close()
        if self._abstract is not None: self._abstract.close()

    def subscribers(self) -> int:
        return sum(1 for st in self._clients.values() if st["sub"])

    def _on_conn(self, server: QLocalServer, check: bool):
        while True:
            c = server.nextPendingConnection()
            if c is None: return
            if check and not peer_allowed(int(c.socketDescriptor())):
                log_once("IPC", "conexión rechazada en el socket abstracto (otro usuario u otra app)")
                c.abort(); c.deleteLater(); continue
            if len(self._clients) >= self.MAX_CLIENTS:
                log_once("IPC", "demasiadas conexiones a la vez; se rechaza una")
                c.abort(); c.deleteLater(); continue
            self._clients[c] = {"buf": bytearray(), "lines": 0, "sub": False, "done": False,
                                "tokens": self.ACTION_BURST, "t": time.monotonic(),
                                "meters": (), "sent_peaks": None, "np": False}
            c.readyRead.connect(lambda c=c: self._on_read(c))
            c.disconnected.connect(lambda c=c: self._on_disconnected(c))
            if c.state() != QLocalSocket.LocalSocketState.ConnectedState:
                # Se conectó y cerró antes de llegar aquí (p. ej. abrir la app otra vez)
                self._on_disconnected(c)

    def _on_read(self, c: QLocalSocket):
        st = self._clients.get(c)
        if st is None: return
        st["buf"].extend(bytes(c.readAll()))
        while True:
            nl = st["buf"].find(b"\n")
            if nl < 0: break
            line = bytes(st["buf"][:nl]); del st["buf"][:nl + 1]
            self._handle_line(c, st, line)
            if c not in self._clients: return       # cerrado mientras tanto
        if len(st["buf"]) > MAX_LINE:
            log_once("IPC", "línea demasiado larga: se cierra la conexión")
            self._drop(c)

    def _on_disconnected(self, c: QLocalSocket):
        st = self._clients.get(c)
        if st is None or st["done"]: return
        st["done"] = True
        try: st["buf"].extend(bytes(c.readAll()))
        except Exception: pass
        rest = bytes(st["buf"]).strip(); st["buf"].clear()
        if rest and len(rest) <= MAX_LINE:
            self._handle_line(c, st, rest)          # última orden sin «\n»
        elif st["lines"] == 0:
            self._on_show()                         # abrir la app otra vez = mostrar esta
        self._clients.pop(c, None)
        if st["meters"]: self._sync_meters()
        if st["np"]: self._sync_nowplaying()
        c.deleteLater()

    def _drop(self, c: QLocalSocket):
        st = self._clients.pop(c, None)
        if st is not None:
            st["done"] = True
            if st["meters"]: self._sync_meters()
            if st["np"]: self._sync_nowplaying()
        c.abort(); c.deleteLater()

    # ---------------- Órdenes ----------------
    def _handle_line(self, c: QLocalSocket, st: dict, raw: bytes):
        st["lines"] += 1
        line = raw.decode("utf-8", "replace").strip()
        if not line: return
        cmd, _sep, arg = line.partition(" ")
        if cmd == "action":
            if self._allow(st) and self._allow(self._global, self.GLOBAL_RATE,
                                               self.GLOBAL_BURST):
                self._on_action(arg.strip())
            else: log_once("IPC", "demasiadas órdenes seguidas: se descartan las que sobran")
        elif cmd == "state":
            self._send(c, self._current())
        elif cmd == "subscribe":
            if not st["sub"]:
                st["sub"] = True
                log("IPC", f"cliente suscrito al estado (Stream Deck…): {self.subscribers()}")
                self.subscribed.emit()
            self._send(c, self._current())
        elif cmd == "ping":
            self._send(c, b"pong\n")
        elif cmd == "meters":
            # «meters korvex_ch_gaming,mic»: sus niveles, ~15 veces por segundo y
            # solo si cambian («peaks {…}»). «meters» a secas: ninguno.
            if not self._allow(st): return
            keys = []
            for k in arg.split(","):
                k = k.strip()
                if k and len(k) <= 128 and k not in keys: keys.append(k)
                if len(keys) >= self.MAX_METERS: break
            st["meters"], st["sent_peaks"] = tuple(keys), None
            self._sync_meters()
        elif cmd == "nowplaying":
            # «nowplaying on»: lo que suena con su portada («nowplaying {…}»)
            # ahora y cada vez que cambia de canción. «nowplaying off»: ya no.
            if not self._allow(st): return
            on = arg.strip() == "on"
            if on != st["np"]:
                st["np"] = on
                self._sync_nowplaying()
            if on: self._send(c, self._now_line)
        else:
            log_once("IPC", f"orden desconocida: {cmd[:40]!r}")

    def _allow(self, st: dict, rate: float = 0.0, burst: float = 0.0) -> bool:
        rate, burst = rate or self.ACTION_RATE, burst or self.ACTION_BURST
        now = time.monotonic()
        st["tokens"] = min(burst, st["tokens"] + (now - st["t"]) * rate)
        st["t"] = now
        if st["tokens"] < 1.0: return False
        st["tokens"] -= 1.0
        return True

    def _send(self, c: QLocalSocket, data: bytes):
        if c.state() != QLocalSocket.LocalSocketState.ConnectedState: return
        if c.bytesToWrite() > self.MAX_PENDING_WRITE:
            log_once("IPC", "un cliente no lee lo que se le manda: se cierra")
            self._drop(c); return
        c.write(data)

    # ---------------- Vúmetros ----------------
    def _sync_meters(self):
        want = sorted({k for st in self._clients.values() for k in st["meters"]})
        if want != getattr(self, "_meters_sent", None):
            self._meters_sent = want
            self.meters_wanted.emit(want)

    @pyqtSlot(dict)
    def on_peaks(self, peaks: dict):
        """Niveles del motor (0-100) -> a cada cliente, los suyos."""
        for c, st in list(self._clients.items()):
            if not st["meters"]: continue
            mine = {k: int(peaks.get(k, 0)) for k in st["meters"]}
            if mine == st["sent_peaks"]: continue
            if c.bytesToWrite() > self.METERS_MAX_PENDING: continue   # ya le llegarán los siguientes
            st["sent_peaks"] = mine
            self._send(c, ("peaks " + json.dumps(mine, separators=(",", ":")) + "\n").encode())

    # ---------------- «Sonando» ----------------
    def _sync_nowplaying(self):
        want = any(st["np"] for st in self._clients.values())
        if want != self._now_wanted:
            self._now_wanted = want
            self.nowplaying_wanted.emit(want)

    @pyqtSlot(object)
    def set_nowplaying(self, info):
        """Cambió lo que suena (korvex.media): solo a quien lo pidió. Se
        manda al cambiar de canción, no al pausar (eso va en «media»)."""
        line = ("nowplaying " + json.dumps(info, separators=(",", ":")) + "\n").encode() \
            if isinstance(info, dict) else b"nowplaying null\n"
        if line == self._now_line: return
        self._now_line = line
        for c, st in list(self._clients.items()):
            if st["np"]: self._send(c, line)

    # ---------------- Estado ----------------
    @pyqtSlot(object)
    def on_state_updated(self, state):
        """Cada sondeo del motor (250 ms). Si nadie está suscrito solo se
        guarda la referencia (coste cero); si no, se manda solo si cambió."""
        self._latest = state
        self._maybe_push()

    @pyqtSlot(dict)
    def set_media(self, info: dict):
        """La música empezó o dejó de sonar (korvex.media)."""
        self.media = {"playing": bool(info.get("playing")), "players": int(info.get("players") or 0)}
        self._maybe_push(force=True)

    def _maybe_push(self, force: bool = False):
        if any(st["sub"] for st in self._clients.values()):
            if self._refresh(force) and not self._push_timer.isActive():
                wait = self.MIN_PUSH_INTERVAL - (time.monotonic() - self._last_push)
                if wait <= 0: self._push()
                else: self._push_timer.start(int(wait * 1000) + 1)

    def _current(self) -> bytes:
        """El último estado codificado (calculado ahora si hacía falta)."""
        self._refresh()
        return self._encoded or encode_state(None)

    def _refresh(self, force: bool = False) -> bool:
        """Recalcula el resumen del último estado (force: aunque no haya
        AppState nuevo, p. ej. cambió la música). True si cambió."""
        state, self._latest = self._latest, None
        if state is None and not force: return False
        if state is not None:
            try: self._base = deck_state(state, APP_VERSION)
            except Exception as e:
                log_once("IPC", f"estado: {e}"); return False
        if self._base is None: return False
        snap = dict(self._base, media=dict(self.media))
        if snap == self._snapshot: return False
        self._snapshot = snap
        self._encoded = encode_state(snap)
        self._dirty = True
        return True

    def _push(self):
        if not self._dirty: return
        self._dirty = False
        self._last_push = time.monotonic()
        for c, st in list(self._clients.items()):
            if st["sub"]: self._send(c, self._encoded)
