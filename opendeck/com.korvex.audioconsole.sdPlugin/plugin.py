#!/usr/bin/env python3
"""Plugin de KORVEX Audio Console para OpenDeck (Stream Deck en Linux).

Solo usa la biblioteca estándar de Python. Habla con dos sitios:

* OpenDeck, por WebSocket (protocolo de plugins de Stream Deck): recibe las
  pulsaciones y giros y le dice qué pintar en cada tecla y en la pantalla de
  cada rueda.
* KORVEX Audio Console, por su socket local (ver korvex/ipc.py): le manda las
  órdenes y recibe el estado SOLO cuando cambia (no hay sondeos).

Consumo: un proceso dormido casi siempre. Los giros rápidos de una rueda se
juntan en una sola orden cada ~40 ms.
"""

import asyncio, base64, hashlib, json, os, struct, sys, time

ACTION_CHANNEL = "com.korvex.audioconsole.channel"
ACTION_MIC = "com.korvex.audioconsole.mic"
ACTION_COMMAND = "com.korvex.audioconsole.command"

COALESCE_S = 0.04            # giros de una rueda: una orden cada 40 ms como mucho
HOLD_S = 0.6                 # tras tocar algo, manda lo que se ve hasta que KORVEX lo confirme
RECONNECT_MAX_S = 5.0
MAX_FRAME = 16 << 20
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

TEXTS = {
    "es": {"muted": "Silenciado", "closed": "KORVEX cerrado", "pick": "Elige canal",
           "missing": "No existe", "mic": "Micrófono", "all": "Todo", "out": "Salida",
           "noise": "Ruido", "comp": "Compresor", "monitor": "Oírte", "night": "Noche"},
    "en": {"muted": "Muted", "closed": "KORVEX closed", "pick": "Pick a channel",
           "missing": "Not found", "mic": "Microphone", "all": "All", "out": "Output",
           "noise": "Noise", "comp": "Compressor", "monitor": "Monitor", "night": "Night"},
}

# Órdenes de la acción «Orden» -> (texto corto, cómo saber si está activa)
COMMANDS = {
    "mute:*": ("all", lambda st, ch: bool(st["channels"]) and
               all(c["mute"] for c in st["channels"])),
    "mic:mute": ("mic", lambda st, ch: st["mic"]["mute"]),
    "mic:noise": ("noise", lambda st, ch: st["mic"]["noise"]),
    "mic:comp": ("comp", lambda st, ch: st["mic"]["comp"]),
    "mic:monitor": ("monitor", lambda st, ch: st["mic"]["monitor"]),
    "duck": ("Ducking", lambda st, ch: st["ducking"]),
    "limiter": ("Limit.", lambda st, ch: st["limiter"]),
    "output:next": ("out", None),
    "show": ("KORVEX", None),
    "eq": ("EQ", lambda st, ch: bool(ch) and ch["eq"] and not ch["eq_bypass"]),
    "night": ("night", lambda st, ch: bool(ch) and ch["night"]),
}


def korvex_socket_path() -> str:
    """El mismo que korvex.ipc.socket_path() (copiado: el plugin va aparte)."""
    base = os.environ.get("XDG_RUNTIME_DIR")
    if not base or not os.path.isdir(base):
        base = f"/tmp/korvex-{os.getuid()}"
    return os.path.join(base, "korvex-audio-console.sock")


def parse_args(argv):
    """-port 57116 -pluginUUID … -registerEvent registerPlugin -info {…}"""
    out = {}
    it = iter(argv)
    for a in it:
        if a.startswith("-"): out[a.lstrip("-")] = next(it, "")
    return out


# =============================================================================
# WebSocket (cliente mínimo, RFC 6455): lo justo para hablar con OpenDeck
# =============================================================================
def ws_accept_key(key: str) -> str:
    return base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()


def ws_frame(payload: bytes, opcode: int = 1, mask: bytes = None) -> bytes:
    """Trama de cliente (siempre enmascarada, como exige el protocolo)."""
    mask = mask if mask is not None else os.urandom(4)
    n = len(payload)
    head = bytes([0x80 | opcode])
    if n < 126: head += bytes([0x80 | n])
    elif n < 1 << 16: head += bytes([0x80 | 126]) + struct.pack("!H", n)
    else: head += bytes([0x80 | 127]) + struct.pack("!Q", n)
    return head + mask + ws_mask(payload, mask)


def ws_mask(data: bytes, mask: bytes) -> bytes:
    if not data: return b""
    reps = (len(data) + 3) // 4
    m = int.from_bytes((mask * reps)[:len(data)], "big")
    return (int.from_bytes(data, "big") ^ m).to_bytes(len(data), "big")


class WebSocket:
    def __init__(self, reader, writer):
        self.r, self.w = reader, writer

    @classmethod
    async def connect(cls, host: str, port: int):
        reader, writer = await asyncio.open_connection(host, port)
        key = base64.b64encode(os.urandom(16)).decode()
        writer.write((f"GET / HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n"
                      f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                      f"Sec-WebSocket-Version: 13\r\n\r\n").encode())
        await writer.drain()
        head = await reader.readuntil(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        if " 101 " not in lines[0] + " ":
            raise ConnectionError(f"OpenDeck rechazó el WebSocket: {lines[0]}")
        hdrs = {k.strip().lower(): v.strip() for k, _s, v in
                (l.partition(":") for l in lines[1:] if ":" in l)}
        if hdrs.get("sec-websocket-accept") != ws_accept_key(key):
            raise ConnectionError("respuesta WebSocket no válida")
        return cls(reader, writer)

    async def send(self, obj):
        self.w.write(ws_frame(json.dumps(obj, separators=(",", ":")).encode()))
        await self.w.drain()

    async def recv(self):
        """Siguiente mensaje de texto (dict), o None si se cierra."""
        parts = []
        while True:
            b0, b1 = await self.r.readexactly(2)
            fin, op = b0 & 0x80, b0 & 0x0F
            n = b1 & 0x7F
            if n == 126: n = struct.unpack("!H", await self.r.readexactly(2))[0]
            elif n == 127: n = struct.unpack("!Q", await self.r.readexactly(8))[0]
            if n > MAX_FRAME: raise ConnectionError("trama demasiado grande")
            mask = await self.r.readexactly(4) if b1 & 0x80 else None
            data = await self.r.readexactly(n) if n else b""
            if mask: data = ws_mask(data, mask)
            if op == 8: return None                            # cierre
            if op == 9:                                        # ping -> pong
                self.w.write(ws_frame(data, 10)); await self.w.drain(); continue
            if op == 10: continue
            parts.append(data)
            if fin:
                try: return json.loads(b"".join(parts).decode("utf-8"))
                except ValueError: parts = []; continue


# =============================================================================
# Qué pintar (funciones puras: se prueban sin OpenDeck ni KORVEX)
# =============================================================================
def find_channel(state, ch_id: str):
    if not state or not ch_id: return None
    return next((c for c in state["channels"] if c["id"] == ch_id), None) or \
        next((c for c in state["channels"] if c["name"].lower() == ch_id.lower()), None)


def render(action: str, settings: dict, state, lang: str = "es") -> dict:
    """-> {"title", "value", "indicator", "state"} de una tecla o rueda."""
    t = TEXTS.get(lang, TEXTS["en"])
    if state is None:
        return {"title": "KORVEX", "value": t["closed"], "indicator": 0, "state": 0}
    if action == ACTION_CHANNEL:
        ch = find_channel(state, settings.get("channel", ""))
        if ch is None:
            return {"title": settings.get("name") or "KORVEX",
                    "value": t["missing"] if settings.get("channel") else t["pick"],
                    "indicator": 0, "state": 0}
        return {"title": ch["name"], "value": t["muted"] if ch["mute"] else f"{ch['volume']} %",
                "indicator": 0 if ch["mute"] else ch["volume"], "state": 1 if ch["mute"] else 0}
    if action == ACTION_MIC:
        m = state["mic"]; vol = m.get("volume")
        value = t["muted"] if m["mute"] else (f"{vol} %" if vol is not None else "—")
        return {"title": t["mic"], "value": value,
                "indicator": 0 if m["mute"] or vol is None else vol, "state": 1 if m["mute"] else 0}
    cmd = settings.get("command", "mute:*")
    base = cmd.split(":", 1)[0] if cmd.startswith(("eq:", "night:")) else cmd
    label, is_on = COMMANDS.get(base, (cmd, None))
    label = t.get(label, label)
    ch = find_channel(state, settings.get("channel", "")) if base in ("eq", "night") else None
    if base in ("eq", "night") and ch: label = f"{label}\n{ch['name']}"
    if base == "output:next": label = f"{label}\n{state.get('output', '')}"
    on = bool(is_on(state, ch)) if is_on else False
    return {"title": label, "value": "", "indicator": 0, "state": 1 if on else 0}


def command_for(action: str, settings: dict, event: str, delta: int = 0) -> str:
    """Orden de KORVEX para un evento (o "" si no hace nada)."""
    ch = settings.get("channel", "")
    if action == ACTION_CHANNEL:
        if not ch: return ""
        if event == "rotate":
            return f"{'up' if delta > 0 else 'down'}:{ch}:{min(100, abs(delta))}" if delta else ""
        return f"mute:{ch}"
    if action == ACTION_MIC:
        if event == "rotate":
            return f"mic:{'up' if delta > 0 else 'down'}:{min(100, abs(delta))}" if delta else ""
        return "mic:mute"
    if event == "rotate": return ""
    cmd = settings.get("command", "mute:*")
    if cmd in ("eq", "night"):
        return f"{cmd}:{ch}" if ch else ""
    return cmd if cmd in COMMANDS else ""


def step_of(settings: dict) -> int:
    try: return max(1, min(20, int(settings.get("step", 2))))
    except (TypeError, ValueError): return 2


# =============================================================================
# El plugin
# =============================================================================
class Plugin:
    def __init__(self, port: int, uuid: str, register_event: str, info: dict, ws_factory=None,
                 korvex_path: str = None):
        self.port, self.uuid, self.register_event = port, uuid, register_event
        lang = ((info or {}).get("application") or {}).get("language", "en")
        self.lang = "es" if str(lang).startswith("es") else "en"
        self.ws = None
        self._ws_factory = ws_factory or (lambda: WebSocket.connect("127.0.0.1", port))
        self.korvex_path = korvex_path or korvex_socket_path()
        self.kw = None                       # escritor del socket de KORVEX
        self.state = None                    # último estado de KORVEX (None = cerrado)
        self.contexts = {}                   # context -> {"action", "settings", "encoder"}
        self.sent = {}                       # context -> lo último pintado
        self.pending = {}                    # context -> giro acumulado sin mandar
        self.hold = {}                       # context -> hasta cuándo manda lo que se ve
        self._flush_task = None

    # ---------------- OpenDeck ----------------
    async def run(self):
        self.ws = await self._ws_factory()
        await self.ws.send({"event": self.register_event, "uuid": self.uuid})
        korvex = asyncio.ensure_future(self.korvex_loop())
        try:
            while True:
                msg = await self.ws.recv()
                if msg is None: break
                try: await self.on_event(msg)
                except Exception as e: log(f"evento {msg.get('event')}: {e}")
        finally:
            korvex.cancel()

    async def on_event(self, m: dict):
        ev, ctx = m.get("event"), m.get("context")
        p = m.get("payload") or {}
        if ev == "willAppear":
            self.contexts[ctx] = {"action": m.get("action"), "settings": p.get("settings") or {},
                                  "encoder": p.get("controller") == "Encoder"}
            self.sent.pop(ctx, None)
            await self.paint(ctx)
        elif ev == "willDisappear":
            for d in (self.contexts, self.sent, self.pending, self.hold): d.pop(ctx, None)
        elif ev == "didReceiveSettings" and ctx in self.contexts:
            self.contexts[ctx]["settings"] = p.get("settings") or {}
            self.sent.pop(ctx, None)
            await self.paint(ctx)
        elif ev == "dialRotate" and ctx in self.contexts:
            c = self.contexts[ctx]
            self.optimistic(ctx, int(p.get("ticks", 0)) * step_of(c["settings"]))
        elif ev in ("dialDown", "touchTap", "keyDown") and ctx in self.contexts:
            c = self.contexts[ctx]
            cmd = command_for(c["action"], c["settings"], "press")
            await self.flush()          # un giro aún sin mandar va antes que la pulsación
            if cmd and self.kw is not None and c["action"] in (ACTION_CHANNEL, ACTION_MIC):
                target = self._target(c)
                if target is not None:
                    target["mute"] = not target["mute"]     # se ve al momento
                    self._touch(ctx)
            await self.send_korvex(cmd)
        elif ev == "sendToPlugin" and ctx in self.contexts:
            await self.send_channels(ctx, m.get("action"))
        elif ev == "propertyInspectorDidAppear" and ctx in self.contexts:
            await self.send_channels(ctx, m.get("action"))

    async def send_channels(self, ctx, action):
        chans = [{"id": c["id"], "name": c["name"]} for c in (self.state or {}).get("channels", [])]
        await self.ws.send({"event": "sendToPropertyInspector", "action": action, "context": ctx,
                            "payload": {"channels": chans, "connected": self.state is not None,
                                        "lang": self.lang}})

    # ---------------- Giros: se muestra al momento y se manda junto ----------------
    def optimistic(self, ctx, delta: int):
        if not delta: return
        self.pending[ctx] = self.pending.get(ctx, 0) + delta
        # Lo que se ve cambia ya (sin esperar a KORVEX); KORVEX confirma después
        target = self._target(self.contexts[ctx])
        if target is not None and target.get("volume") is not None:
            target["volume"] = max(0, min(100, target["volume"] + delta))
            self._touch(ctx)
        if self._flush_task is None or self._flush_task.done():
            self._flush_task = asyncio.ensure_future(self._flush_later())

    def _target(self, c):
        if self.state is None: return None
        if c["action"] == ACTION_MIC: return self.state["mic"]
        if c["action"] == ACTION_CHANNEL:
            return find_channel(self.state, c["settings"].get("channel", ""))
        return None

    def _touch(self, ctx):
        """Pinta ya lo tocado (y lo que muestra lo mismo) y lo mantiene un
        momento: un estado de KORVEX que llegue antes de la confirmación no
        lo hace parpadear hacia atrás."""
        until = time.monotonic() + HOLD_S
        same = self.contexts[ctx]["settings"].get("channel"), self.contexts[ctx]["action"]
        for k, c in self.contexts.items():
            if (c["settings"].get("channel"), c["action"]) == same: self.hold[k] = until
        asyncio.ensure_future(self.paint_all(force=True))
        asyncio.get_running_loop().call_later(HOLD_S + 0.05,
                                            lambda: asyncio.ensure_future(self.paint_all()))

    async def _flush_later(self):
        await asyncio.sleep(COALESCE_S)
        await self.flush()

    async def flush(self):
        pending, self.pending = self.pending, {}
        for ctx, delta in pending.items():
            c = self.contexts.get(ctx)
            if c: await self.send_korvex(command_for(c["action"], c["settings"], "rotate", delta))

    # ---------------- Pintar (solo si cambia) ----------------
    async def paint_all(self, force: bool = False):
        for ctx in list(self.contexts): await self.paint(ctx, force)

    async def paint(self, ctx, force: bool = False):
        c = self.contexts.get(ctx)
        if c is None or self.ws is None: return
        if not force and time.monotonic() < self.hold.get(ctx, 0.0): return
        r = render(c["action"], c["settings"], self.state, self.lang)
        if self.sent.get(ctx) == r: return
        old, self.sent[ctx] = self.sent.get(ctx), r
        if old is None or old["state"] != r["state"]:
            await self.ws.send({"event": "setState", "context": ctx, "payload": {"state": r["state"]}})
        if c["encoder"]:
            await self.ws.send({"event": "setFeedback", "context": ctx, "payload": {
                "title": r["title"], "value": r["value"], "indicator": {"value": r["indicator"]}}})
        else:
            title = r["title"] + (f"\n{r['value']}" if r["value"] else "")
            await self.ws.send({"event": "setTitle", "context": ctx,
                                "payload": {"title": title, "target": 0}})

    # ---------------- KORVEX ----------------
    async def send_korvex(self, cmd: str):
        if not cmd or self.kw is None: return
        try:
            self.kw.write(f"action {cmd}\n".encode()); await self.kw.drain()
        except (OSError, ConnectionError):
            self.kw = None

    async def korvex_loop(self):
        wait = 1.0
        while True:
            try:
                reader, self.kw = await asyncio.open_unix_connection(self.korvex_path)
                self.kw.write(b"subscribe\n"); await self.kw.drain()
                wait = 1.0
                while True:
                    line = await reader.readline()
                    if not line: break
                    if line.startswith(b"state "):
                        try: st = json.loads(line[6:])
                        except ValueError: continue
                        if isinstance(st, dict) and "channels" in st:
                            self.state = st
                            await self.paint_all()     # (lo recién tocado espera: ver _touch)
            except (OSError, ConnectionError, asyncio.IncompleteReadError):
                pass
            if self.kw is not None:
                try: self.kw.close()
                except Exception: pass
            self.kw = None
            if self.state is not None:
                self.state = None; self.hold.clear()
                await self.paint_all()              # «KORVEX cerrado»
            await asyncio.sleep(wait)
            wait = min(RECONNECT_MAX_S, wait * 2)


def log(msg: str):
    print(f"[korvex-plugin] {msg}", file=sys.stderr, flush=True)


def main(argv):
    a = parse_args(argv)
    try: info = json.loads(a.get("info") or "{}")
    except ValueError: info = {}
    plugin = Plugin(int(a["port"]), a["pluginUUID"], a.get("registerEvent", "registerPlugin"), info)
    try:
        asyncio.run(plugin.run())
    except (ConnectionError, OSError, asyncio.IncompleteReadError) as e:
        log(f"conexión con OpenDeck perdida: {e}")
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main(sys.argv[1:])
