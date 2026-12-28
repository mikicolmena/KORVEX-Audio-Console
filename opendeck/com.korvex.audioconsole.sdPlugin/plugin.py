#!/usr/bin/env python3
"""Plugin de KORVEX Audio Console para OpenDeck (Stream Deck en Linux).

Solo usa la biblioteca estándar de Python. Habla con dos sitios:

* OpenDeck, por WebSocket (protocolo de plugins de Stream Deck): recibe las
  pulsaciones y giros y le dice qué pintar en cada tecla y en la pantalla de
  cada rueda.
* KORVEX Audio Console, por su socket local (ver korvex/ipc.py): le manda las
  órdenes y recibe el estado SOLO cuando cambia (no hay sondeos).

Lo que se toca se ve al momento (sin esperar a KORVEX) y se mantiene hasta
que KORVEX lo confirma: girar muy rápido no hace saltar el número hacia
atrás. Los giros se juntan en una orden cada ~40 ms por canal (aunque haya
dos ruedas del mismo canal), con el volumen exacto que se ve.

Consumo: un proceso dormido casi siempre.
"""

import asyncio, base64, hashlib, json, os, socket, struct, sys, time, zlib

ACTION_CHANNEL = "com.korvex.audioconsole.channel"
ACTION_MIC = "com.korvex.audioconsole.mic"
ACTION_SECOND = "com.korvex.audioconsole.second"
ACTION_COMMAND = "com.korvex.audioconsole.command"
ACTION_PLAYPAUSE = "com.korvex.audioconsole.playpause"
ACTION_NEXT = "com.korvex.audioconsole.next"
ACTION_PREVIOUS = "com.korvex.audioconsole.previous"
ACTION_NOWPLAYING = "com.korvex.audioconsole.nowplaying"
VOLUME_ACTIONS = (ACTION_CHANNEL, ACTION_MIC, ACTION_SECOND)
# Música (KORVEX ≥ 1.11.6, protocolo 3): la orden la hace KORVEX por MPRIS,
# así funciona también con OpenDeck en Flatpak (que no ve los reproductores)
MEDIA_ACTIONS = {ACTION_PLAYPAUSE: "media:playpause", ACTION_NEXT: "media:next",
                 ACTION_PREVIOUS: "media:previous", ACTION_NOWPLAYING: "media:playpause"}
MEDIA_PROTO = 3
# «Sonando» (KORVEX ≥ 1.11.7, protocolo 4): la portada de lo que suena, ya
# dibujada por KORVEX como la imagen de la tecla; pulsar = reproducir / pausar
NOW_PROTO = 4
MAX_NOW_IMAGE = 512 << 10
# Vúmetro en la pantalla de las ruedas (KORVEX ≥ 1.11.6): diseño propio con
# una barra de nivel encima de la del volumen
METER_PROTO = 3
VU_LAYOUT = "layouts/vu.json"
METER_ACTIONS = (ACTION_CHANNEL, ACTION_MIC)

COALESCE_S = 0.04            # giros: una orden cada 40 ms como mucho por canal
CONFIRM_S = 0.3              # lo tocado se da por bueno si KORVEX dice lo mismo pasado esto…
HOLD_MAX_S = 2.0             # …y, si no lo dice nunca, se deja de mantener a los 2 s
RECONNECT_MAX_S = 5.0
PAINT_MIN_S = 0.033          # lo tocado se repinta como mucho ~30 veces/s
DIAL_VALUE_MAX = 8           # letras que caben en el valor de la pantalla de una rueda
MAX_FRAME = 16 << 20
MAX_STATE_LINE = 1 << 20
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
HERE = os.path.dirname(os.path.abspath(__file__))
# OpenDeck en Flatpak no ve el socket de KORVEX: entra por el abstracto (KORVEX ≥ 1.11.4)
IN_FLATPAK = os.path.exists("/.flatpak-info")

TEXTS = {
    "es": {"muted": "Silenciado", "closed": "KORVEX cerrado", "pick": "Elige canal",
           "missing": "No existe", "mic": "Micrófono", "all": "Todo", "out": "Salida",
           "noise": "Ruido", "comp": "Compresor", "monitor": "Oírte", "night": "Noche",
           "second": "Doble salida", "off": "Apagada", "setup": "Sin configurar",
           "pick_out": "Elige salida", "mic_eq": "EQ micro"},
    "en": {"muted": "Muted", "closed": "KORVEX closed", "pick": "Pick a channel",
           "missing": "Not found", "mic": "Microphone", "all": "All", "out": "Output",
           "noise": "Noise", "comp": "Compressor", "monitor": "Monitor", "night": "Night",
           "second": "Dual output", "off": "Off", "setup": "Not set up",
           "pick_out": "Pick output", "mic_eq": "Mic EQ"},
}


def _mic_eq_on(st, ch):
    m = st["mic"]
    return bool(m.get("eq")) and not m.get("eq_bypass")


# Órdenes de la acción «Orden» -> (texto corto, cómo saber si está activa)
COMMANDS = {
    "mute:*": ("all", lambda st, ch: bool(st["channels"]) and
               all(c["mute"] for c in st["channels"])),
    "mic:mute": ("mic", lambda st, ch: st["mic"]["mute"]),
    "mic:noise": ("noise", lambda st, ch: st["mic"]["noise"]),
    "mic:comp": ("comp", lambda st, ch: st["mic"]["comp"]),
    "mic:eq": ("mic_eq", _mic_eq_on),
    "mic:monitor": ("monitor", lambda st, ch: st["mic"]["monitor"]),
    "duck": ("Ducking", lambda st, ch: st["ducking"]),
    "limiter": ("Limit.", lambda st, ch: st["limiter"]),
    "output:next": ("out", None),
    "output": ("out", None),                     # una salida concreta (settings.output)
    "second:toggle": ("second", lambda st, ch: (st.get("second") or {}).get("enabled")),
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


def korvex_abstract_name() -> str:
    """El mismo que korvex.ipc.abstract_name()."""
    return f"korvex-audio-console.{os.getuid()}"


async def open_korvex(path: str, abstract):
    """Conecta con KORVEX: su socket de siempre y, si no se ve (OpenDeck en
    Flatpak), el abstracto. En este último se comprueba que al otro lado hay
    un proceso de tu usuario: el nombre lo podría ocupar otro usuario."""
    try:
        return await asyncio.open_unix_connection(path, limit=MAX_STATE_LINE)
    except (FileNotFoundError, PermissionError, ConnectionRefusedError):
        if not abstract: raise
    reader, writer = await asyncio.open_unix_connection("\0" + abstract, limit=MAX_STATE_LINE)
    sock = writer.get_extra_info("socket")
    try:
        _pid, uid, _gid = struct.unpack("3i", sock.getsockopt(
            socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")))
    except OSError:
        uid = -1
    if uid != os.getuid():
        writer.close()
        raise ConnectionRefusedError("el socket abstracto de KORVEX no es de tu usuario")
    return reader, writer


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
        # Una sola escritura por mensaje: aunque se llame desde varias tareas
        # a la vez, las tramas nunca se mezclan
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
            if sum(map(len, parts)) > MAX_FRAME: raise ConnectionError("mensaje demasiado grande")
            if fin:
                try: msg = json.loads(b"".join(parts).decode("utf-8"))
                except ValueError: parts = []; continue
                if isinstance(msg, dict): return msg
                parts = []


# =============================================================================
# Imagen de las teclas: su icono + una barra con el volumen (PNG sin
# dependencias). Si algo falla, la tecla se queda con su icono y su texto.
# =============================================================================
def png_decode(data: bytes):
    """PNG RGBA/RGB de 8 bits sin entrelazar (los que genera make_icons.py)
    -> (ancho, alto, bytearray RGBA)."""
    if data[:8] != b"\x89PNG\r\n\x1a\n": raise ValueError("no es PNG")
    pos, idat, ihdr = 8, [], None
    while pos < len(data):
        n, kind = struct.unpack("!I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + n]; pos += 12 + n
        if kind == b"IHDR": ihdr = struct.unpack("!IIBBBBB", chunk)
        elif kind == b"IDAT": idat.append(chunk)
        elif kind == b"IEND": break
    if ihdr is None: raise ValueError("PNG sin cabecera")
    w, h, depth, ctype, _c, _f, interlace = ihdr
    if depth != 8 or ctype not in (2, 6) or interlace: raise ValueError("PNG no admitido")
    bpp = 4 if ctype == 6 else 3
    raw = zlib.decompress(b"".join(idat))
    stride = w * bpp
    out, prev = bytearray(), bytearray(stride)
    for y in range(h):
        f = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if f == 1: line[i] = (line[i] + a) & 255
            elif f == 2: line[i] = (line[i] + b) & 255
            elif f == 3: line[i] = (line[i] + ((a + b) >> 1)) & 255
            elif f == 4:
                p = a + b - c; pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        prev = line
        if bpp == 4: out += line
        else:
            for x in range(w): out += line[x * 3:x * 3 + 3] + b"\xff"
    return w, h, out


def png_encode(w: int, h: int, rgba) -> bytes:
    def chunk(kind, body):
        return struct.pack("!I", len(body)) + kind + body + \
            struct.pack("!I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    stride = w * 4
    raw = b"".join(b"\x00" + bytes(rgba[y * stride:(y + 1) * stride]) for y in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack("!IIBBBBB", w, h, 8, 6, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def _rgb(hexcolor: str):
    h = hexcolor.lstrip("#")
    return bytes(int(h[i:i + 2], 16) for i in (0, 2, 4)) + b"\xff"


BAR_TRACK, BAR_FILL, BAR_MUTED = _rgb("#2A2A35"), _rgb("#5E6AD2"), _rgb("#6B6B7A")


def draw_level(w: int, h: int, base, level: int, muted: bool) -> bytearray:
    """Barra vertical a la derecha del dibujo (la parte de arriba de la tecla;
    abajo va el texto)."""
    img = bytearray(base)
    x0, x1 = int(w * 0.80), int(w * 0.87)
    y0, y1 = int(h * 0.15), int(h * 0.60)
    fill_from = y1 - round((y1 - y0) * max(0, min(100, level)) / 100)
    fill = BAR_MUTED if muted else BAR_FILL
    for y in range(y0, y1):
        px = fill if y >= fill_from else BAR_TRACK
        row = (y * w + x0) * 4
        img[row:row + (x1 - x0) * 4] = px * (x1 - x0)
    return img


class KeyImages:
    """Imágenes de las teclas ya hechas (data: URL), guardadas por si se
    repiten: girar arriba y abajo no vuelve a comprimir nada."""
    LIMIT = 512

    def __init__(self, folder: str = os.path.join(HERE, "icons")):
        self.folder, self._bases, self._cache = folder, {}, {}

    def _base(self, name: str):
        if name not in self._bases:
            try:
                with open(os.path.join(self.folder, name + "@2x.png"), "rb") as f:
                    self._bases[name] = png_decode(f.read())
            except (OSError, ValueError, zlib.error, struct.error) as e:
                log(f"icono {name}: {e}")
                self._bases[name] = None
        return self._bases[name]

    def get(self, name: str, level: int, muted: bool):
        key = (name, int(level), bool(muted))
        url = self._cache.get(key)
        if url is not None: return url
        base = self._base(name)
        if base is None: return None
        w, h, px = base
        url = "data:image/png;base64," + base64.b64encode(
            png_encode(w, h, draw_level(w, h, px, level, muted))).decode()
        if len(self._cache) >= self.LIMIT: self._cache.clear()
        self._cache[key] = url
        return url


# =============================================================================
# Qué pintar y qué mandar (funciones puras: se prueban sin OpenDeck ni KORVEX)
# =============================================================================
def _int(v, lo: int = 0, hi: int = 100, default=None):
    """Entero acotado; `default` si no es un número (None, NaN, texto…)."""
    if isinstance(v, bool): return default
    try: return max(lo, min(hi, int(v)))
    except (TypeError, ValueError, OverflowError): return default


def clean_state(st):
    """El estado de KORVEX, con los tipos que espera el resto del plugin
    (o None si no sirve). Así un campo raro (versión futura, estado a
    medias…) no rompe el pintado: se ignora."""
    if not isinstance(st, dict) or not isinstance(st.get("channels"), list) \
            or not isinstance(st.get("mic"), dict):
        return None
    out = dict(st)
    out["channels"] = [
        {**c, "id": c["id"], "name": c["name"], "volume": _int(c.get("volume"), default=0),
         "mute": bool(c.get("mute")), "eq": bool(c.get("eq")), "night": bool(c.get("night"))}
        for c in st["channels"][:256]
        if isinstance(c, dict) and isinstance(c.get("id"), str) and c["id"]
        and isinstance(c.get("name"), str)]
    m = dict(st["mic"])
    m["volume"] = _int(m.get("volume"))
    m["mute"] = bool(m.get("mute"))
    out["mic"] = m
    sc = st.get("second")
    if isinstance(sc, dict):
        out["second"] = {**sc, "ready": bool(sc.get("ready")), "enabled": bool(sc.get("enabled")),
                         "volume": _int(sc.get("volume"), default=100),
                         "name": sc["name"] if isinstance(sc.get("name"), str) else ""}
    else:
        out["second"] = {}
    out["outputs"] = [o for o in (st.get("outputs") if isinstance(st.get("outputs"), list) else [])
                      if isinstance(o, dict) and isinstance(o.get("id"), str)
                      and isinstance(o.get("name"), str)][:64]
    for k in ("output", "output_id"):
        if not isinstance(out.get(k), str): out[k] = ""
    md = st.get("media")
    out["media"] = {"playing": bool(md.get("playing")),
                    "players": _int(md.get("players"), 0, 1000, 0)} if isinstance(md, dict) else {}
    return out


def clean_now(now):
    """Lo que suena según KORVEX (o None). Las imágenes, solo PNG en data:."""
    if not isinstance(now, dict): return None
    out = {}
    for k in ("image", "image_paused"):
        v = now.get(k)
        ok = isinstance(v, str) and v.startswith("data:image/png;base64,") and len(v) <= MAX_NOW_IMAGE
        out[k] = v if ok else ""
    for k in ("title", "artist", "player"):
        out[k] = now[k][:200] if isinstance(now.get(k), str) else ""
    return out


SETTING_STRS = ("channel", "name", "command", "press", "output", "output_name")


def meter_on(settings: dict) -> bool:
    """¿Vúmetro en la pantalla de la rueda? Sí, salvo que se quite en sus ajustes."""
    return settings.get("meter", True) is not False


def clean_settings(s) -> dict:
    """Ajustes de una tecla o rueda (los guarda OpenDeck; se pueden editar a
    mano): los de texto que no son texto se quitan."""
    if not isinstance(s, dict): return {}
    return {k: v for k, v in s.items() if k not in SETTING_STRS or isinstance(v, str)}


def find_channel(state, ch_id: str):
    if not state or not ch_id: return None
    chans = state.get("channels") or []
    return next((c for c in chans if c["id"] == ch_id), None) or \
        next((c for c in chans if c["name"].lower() == ch_id.lower()), None)


def target_key(action: str, settings: dict, state):
    """A qué controla una acción de volumen: ("ch", sink), ("mic",),
    ("second",) o None (canal sin elegir, KORVEX cerrado…)."""
    if action == ACTION_MIC: return ("mic",)
    if action == ACTION_SECOND: return ("second",)
    if action == ACTION_CHANNEL:
        ch = find_channel(state, settings.get("channel", ""))
        return ("ch", ch["id"]) if ch else None
    return None


def target_of(state, key):
    """El dict del estado que corresponde a una clave de target_key."""
    if state is None or key is None: return None
    if key[0] == "ch": return next((c for c in state.get("channels") or [] if c["id"] == key[1]), None)
    if key[0] == "mic": return state.get("mic")
    if key[0] == "second": return state.get("second")
    if key[0] == "media": return state.get("media")
    return None


def with_overlay(state, local: dict):
    """El estado tal como debe verse: lo de KORVEX con lo recién tocado encima."""
    if state is None or not local: return state
    st = dict(state)
    st["channels"] = [dict(c) for c in state.get("channels") or []]
    st["mic"] = dict(state.get("mic") or {})
    st["second"] = dict(state.get("second") or {})
    st["media"] = dict(state.get("media") or {})
    for key, o in local.items():
        t = target_of(st, key)
        if t is not None: t.update(o["fields"])
    return st


def setting_int(settings: dict, name: str, default: int, lo: int, hi: int) -> int:
    return _int(settings.get(name, default), lo, hi, default)


def step_of(settings: dict) -> int:
    return setting_int(settings, "step", 2, 1, 20)


def press_of(action: str, settings: dict) -> str:
    """Qué hace pulsar: mute (doble salida: toggle), up, down o set (preset)."""
    default = "toggle" if action == ACTION_SECOND else "mute"
    p = settings.get("press", default)
    return p if p in (default, "up", "down", "set") else default


def render(action: str, settings: dict, state, lang: str = "es") -> dict:
    """-> {"title", "value", "indicator", "state", "level", "muted"} de una
    tecla o rueda (level = None: sin barra de volumen)."""
    t = TEXTS.get(lang, TEXTS["en"])
    if state is None:
        return {"title": "KORVEX", "value": t["closed"], "indicator": 0, "state": 0,
                "level": None, "muted": False}
    if action == ACTION_CHANNEL:
        ch = find_channel(state, settings.get("channel", ""))
        if ch is None:
            return {"title": settings.get("name") or "KORVEX",
                    "value": t["missing"] if settings.get("channel") else t["pick"],
                    "indicator": 0, "state": 0, "level": None, "muted": False}
        return {"title": ch["name"], "value": t["muted"] if ch["mute"] else f"{ch['volume']} %",
                "indicator": ch["volume"], "state": 1 if ch["mute"] else 0,
                "level": ch["volume"], "muted": bool(ch["mute"])}
    if action == ACTION_MIC:
        m = state["mic"]; vol = m.get("volume")
        value = t["muted"] if m["mute"] else (f"{vol} %" if vol is not None else "—")
        return {"title": t["mic"], "value": value, "indicator": vol or 0,
                "state": 1 if m["mute"] else 0, "level": vol, "muted": bool(m["mute"])}
    if action == ACTION_SECOND:
        sc = state.get("second") or {}
        if not sc.get("ready"):
            return {"title": t["second"], "value": t["setup"], "indicator": 0, "state": 1,
                    "level": None, "muted": False}
        vol = int(sc.get("volume", 100))
        on = bool(sc.get("enabled"))
        return {"title": sc.get("name") or t["second"],
                "value": f"{vol} %" if on else t["off"], "indicator": vol,
                "state": 0 if on else 1, "level": vol, "muted": not on}
    if action in MEDIA_ACTIONS:
        # Solo el estado (reproducir o pausa): el título lo pone quien quiera
        playing = action == ACTION_PLAYPAUSE and bool((state.get("media") or {}).get("playing"))
        return {"title": "", "value": "", "indicator": 0, "state": 1 if playing else 0,
                "level": None, "muted": False}
    cmd = settings.get("command", "mute:*")
    label, is_on = COMMANDS.get(cmd, (cmd, None))
    label = t.get(label, label)
    ch = find_channel(state, settings.get("channel", "")) if cmd in ("eq", "night") else None
    if cmd in ("eq", "night") and ch: label = f"{label}\n{ch['name']}"
    on = False
    if cmd == "output:next": label = f"{label}\n{state.get('output', '')}"
    elif cmd == "output":
        want = settings.get("output", "")
        outs = state.get("outputs") or []
        name = next((o["name"] for o in outs if o["id"] == want), "") or settings.get("output_name", "")
        label = name or t["pick_out"]
        on = bool(want) and state.get("output_id") == want
    if is_on:
        try: on = bool(is_on(state, ch))
        except (KeyError, TypeError): on = False
    return {"title": label, "value": "", "indicator": 0, "state": 1 if on else 0,
            "level": None, "muted": False}


def volume_command(key, op: str, value: int = 0, proto: int = 2) -> str:
    """Orden de KORVEX para un canal, el micro o la doble salida.
    op: "set" (value = volumen), "up"/"down" (value = paso), "mute", "toggle"."""
    if key is None: return ""
    if key[0] == "ch":
        ch = key[1]
        if op == "mute": return f"mute:{ch}"
        if op == "set": return f"set:{ch}:{max(0, min(100, value))}"
        if op in ("up", "down") and value: return f"{op}:{ch}:{max(1, min(100, value))}"
        return ""
    if key[0] == "mic":
        if op == "mute": return "mic:mute"
        if op == "set" and proto >= 2: return f"mic:set:{max(0, min(100, value))}"
        if op in ("up", "down") and value: return f"mic:{op}:{max(1, min(100, value))}"
        return ""
    if key[0] == "second" and proto >= 2:
        if op in ("toggle", "mute"): return "second:toggle"
        if op == "set": return f"second:set:{max(0, min(100, value))}"
        if op in ("up", "down") and value: return f"second:{op}:{max(1, min(100, value))}"
    return ""


def command_for(settings: dict) -> str:
    """Orden de KORVEX de una tecla «Orden» (o "" si no hace nada)."""
    cmd = settings.get("command", "mute:*")
    if cmd in ("eq", "night"):
        ch = settings.get("channel", "")
        return f"{cmd}:{ch}" if ch else ""
    if cmd == "output":
        out = str(settings.get("output", "")).strip()
        return f"output:{out}" if out and "\n" not in out else ""
    return cmd if cmd in COMMANDS else ""


# =============================================================================
# El plugin
# =============================================================================
class Plugin:
    def __init__(self, port: int, uuid: str, register_event: str, info: dict, ws_factory=None,
                 korvex_path: str = None, images: KeyImages = None, korvex_abstract=""):
        self.port, self.uuid, self.register_event = port, uuid, register_event
        lang = ((info or {}).get("application") or {}).get("language", "en")
        self.lang = "es" if str(lang).startswith("es") else "en"
        self.ws = None
        self._ws_factory = ws_factory or (lambda: WebSocket.connect("127.0.0.1", port))
        self.korvex_path = korvex_path or korvex_socket_path()
        self.korvex_abstract = korvex_abstract_name() if korvex_abstract == "" else korvex_abstract
        self.images = images or KeyImages()
        self.kw = None                       # escritor del socket de KORVEX
        self.state = None                    # último estado de KORVEX (None = cerrado)
        self.contexts = {}                   # context -> {"action", "settings", "encoder"}
        self.sent = {}                       # context -> lo último pintado
        self.local = {}                      # destino -> {"fields": {...}, "t": cuándo}
        self.pending = {}                    # destino -> ("set", vol) | ("rel", suma)
        self._timers = {}                    # destino -> revisión programada de lo tocado
        self._tasks = set()                  # tareas sueltas (que no las borre el GC)
        self._flush_task = None
        self._repaint_soon = False
        self._last_paint = 0.0
        self.peaks = {}                      # nivel de cada canal (0-100) según KORVEX
        self._meters_asked = None            # lo último pedido a KORVEX («meters …»)
        self.now = None                      # lo que suena (portada) según KORVEX
        self._now_asked = None               # lo último pedido («nowplaying on/off»)

    @property
    def proto(self) -> int:
        try: return int((self.state or {}).get("v", 1))
        except (TypeError, ValueError): return 1

    def view(self):
        return with_overlay(self.state, self.local)

    def _spawn(self, coro):
        t = asyncio.ensure_future(coro)
        self._tasks.add(t); t.add_done_callback(self._task_done)
        return t

    def _task_done(self, t):
        self._tasks.discard(t)
        if not t.cancelled() and t.exception() is not None:
            log(f"tarea: {t.exception()!r}")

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
                except (KeyError, TypeError, ValueError, AttributeError) as e:
                    log(f"evento {msg.get('event')}: {e!r}")
        finally:
            korvex.cancel()
            for t in list(self._tasks): t.cancel()
            for h in self._timers.values(): h.cancel()

    async def on_event(self, m: dict):
        ev, ctx = m.get("event"), m.get("context")
        if isinstance(ctx, (dict, list)): ctx = json.dumps(ctx, sort_keys=True)
        p = m.get("payload") or {}
        if not isinstance(p, dict): p = {}
        if ev == "willAppear":
            settings = clean_settings(p.get("settings"))
            self.contexts[ctx] = {"action": m.get("action"), "settings": settings,
                                  "encoder": p.get("controller") == "Encoder", "ctx": ctx}
            self.sent.pop(ctx, None)
            await self.sync_layout(ctx)
            await self.paint(ctx)
            await self.ask_meters()
        elif ev == "willDisappear":
            self.contexts.pop(ctx, None); self.sent.pop(ctx, None)
            await self.ask_meters()
        elif ev == "didReceiveSettings" and ctx in self.contexts:
            self.contexts[ctx]["settings"] = clean_settings(p.get("settings"))
            self.sent.pop(ctx, None)
            await self.sync_layout(ctx)
            await self.paint(ctx)
            await self.ask_meters()
        elif ev == "dialRotate" and ctx in self.contexts:
            c = self.contexts[ctx]
            try: ticks = int(p.get("ticks", 0))
            except (TypeError, ValueError): ticks = 0
            ticks = max(-50, min(50, ticks))
            if c["action"] in VOLUME_ACTIONS and ticks:
                self.turn(c, ticks * step_of(c["settings"]))
        elif ev in ("dialDown", "touchTap", "keyDown") and ctx in self.contexts:
            await self.press(self.contexts[ctx])
        elif ev in ("sendToPlugin", "propertyInspectorDidAppear") and ctx in self.contexts:
            await self.send_lists(ctx, m.get("action"))

    async def send_lists(self, ctx, action):
        st = self.state or {}
        chans = [{"id": c["id"], "name": c["name"]} for c in st.get("channels") or []]
        outs = [{"id": o["id"], "name": o["name"]} for o in st.get("outputs") or []]
        await self.ws.send({"event": "sendToPropertyInspector", "action": action, "context": ctx,
                            "payload": {"channels": chans, "outputs": outs,
                                        "connected": self.state is not None,
                                        "flatpak": IN_FLATPAK,
                                        "proto": self.proto, "lang": self.lang}})

    # ---------------- Vúmetros de las ruedas ----------------
    def meter_key(self, c):
        """Qué nivel enseña esta rueda («korvex_ch_…» o "mic"), o None."""
        if not c["encoder"] or c["action"] not in METER_ACTIONS or not meter_on(c["settings"]):
            return None
        if self.state is not None and self.proto < METER_PROTO: return None
        key = target_key(c["action"], c["settings"], self.state)
        if key is None: return None
        return key[1] if key[0] == "ch" else "mic"

    async def sync_layout(self, ctx):
        """Diseño de la pantalla de la rueda: con vúmetro o el de siempre."""
        c = self.contexts.get(ctx)
        if c is None or not c["encoder"] or c["action"] not in METER_ACTIONS or self.ws is None:
            return
        want = VU_LAYOUT if meter_on(c["settings"]) else "$B1"
        if c.get("layout") == want: return
        c["layout"] = want
        c.pop("vu", None)
        self.sent.pop(ctx, None)              # el diseño nuevo empieza vacío: todo otra vez
        await self.ws.send({"event": "setFeedbackLayout", "context": ctx,
                            "payload": {"layout": want}})

    async def ask_meters(self):
        """Le dice a KORVEX qué niveles necesitan las ruedas (solo si cambia)
        y si hay alguna tecla «Sonando»."""
        await self.ask_nowplaying()
        if self.kw is None or self.state is None or self.proto < METER_PROTO: return
        keys = sorted({k for k in (self.meter_key(c) for c in self.contexts.values()) if k})
        if keys == (self._meters_asked or []): return     # conexión nueva = ninguno
        self._meters_asked = keys
        await self.send_line("meters " + ",".join(keys))

    async def ask_nowplaying(self):
        if self.kw is None or self.state is None or self.proto < NOW_PROTO: return
        want = any(c["action"] == ACTION_NOWPLAYING for c in self.contexts.values())
        if want == bool(self._now_asked): return          # conexión nueva = no
        self._now_asked = want
        await self.send_line("nowplaying " + ("on" if want else "off"))

    async def paint_now(self, ctx, c, force: bool = False, view=None):
        """«Sonando»: la portada (oscurecida con ❙❙ si está en pausa) o, sin
        nada sonando o con KORVEX cerrado, el icono de siempre."""
        view = self.view() if view is None else view
        img = ""
        if view is not None and isinstance(self.now, dict):
            playing = bool((view.get("media") or {}).get("playing"))
            img = self.now.get("image" if playing else "image_paused") or ""
        r = {"image": img}
        if not force and self.sent.get(ctx) == r: return
        self.sent[ctx] = r
        await self.ws.send({"event": "setImage", "context": ctx,
                            "payload": {"image": img, "target": 0}})

    async def paint_meters(self):
        for ctx, c in list(self.contexts.items()):
            if c.get("layout") != VU_LAYOUT: continue
            key = self.meter_key(c)
            level = _int(self.peaks.get(key), default=0) if key else 0
            if c.get("vu") == level: continue
            c["vu"] = level
            await self.ws.send({"event": "setFeedback", "context": ctx,
                                "payload": {"vu": {"value": level}}})

    # ---------------- Tocar: se ve al momento y se manda junto ----------------
    def turn(self, c, delta: int):
        """Girar una rueda (o una tecla de subir/bajar)."""
        key = target_key(c["action"], c["settings"], self.state)
        cur = target_of(self.view(), key)
        if cur is None or cur.get("volume") is None: return
        if key[0] == "second" and not cur.get("ready"): return
        new = max(0, min(100, int(cur["volume"]) + delta))
        self._set_local(key, volume=new)
        if self.proto >= 2 or key[0] == "ch":
            self.pending[key] = ("set", new)
        else:                                       # KORVEX antiguo: micro sin mic:set
            kind, val = self.pending.get(key, ("rel", 0))
            self.pending[key] = ("rel", (val if kind == "rel" else 0) + delta)
        if self._flush_task is None or self._flush_task.done():
            self._flush_task = self._spawn(self._flush_later())

    async def press(self, c):
        action, settings = c["action"], c["settings"]
        if action == ACTION_COMMAND:
            await self.flush()
            await self.send_korvex(command_for(settings))
            return
        if action in MEDIA_ACTIONS:            # también «Sonando»: reproducir / pausar
            await self.press_media(c)
            return
        if action not in VOLUME_ACTIONS: return
        mode = press_of(action, settings)
        if mode in ("up", "down"):
            self.turn(c, step_of(settings) * (1 if mode == "up" else -1)); return
        key = target_key(action, settings, self.state)
        cur = target_of(self.view(), key)
        if key is None or cur is None: return
        if mode == "set":
            preset = setting_int(settings, "preset", 50, 0, 100)
            self.turn(c, preset - int(cur.get("volume") or 0)); return
        await self.flush()                  # un giro aún sin mandar va antes que el mute
        if key[0] == "second":
            if not cur.get("ready"): return
            self._set_local(key, enabled=not cur.get("enabled"))
            await self.send_korvex(volume_command(key, "toggle", proto=self.proto))
        else:
            self._set_local(key, mute=not cur.get("mute"))
            await self.send_korvex(volume_command(key, "mute", proto=self.proto))

    async def press_media(self, c):
        """Música: si no puede ir a ningún sitio (KORVEX cerrado o antiguo,
        ningún reproductor abierto) la tecla lo dice con el aviso de OpenDeck."""
        media = (self.state or {}).get("media") or {}
        if self.kw is None or self.proto < MEDIA_PROTO or not media.get("players"):
            if c.get("ctx") is not None:
                await self.ws.send({"event": "showAlert", "context": c["ctx"]})
            return
        await self.flush()
        if c["action"] in (ACTION_PLAYPAUSE, ACTION_NOWPLAYING):
            cur = target_of(self.view(), ("media",)) or {}
            self._set_local(("media",), playing=not cur.get("playing"))
        await self.send_korvex(MEDIA_ACTIONS[c["action"]])

    def _set_local(self, key, **fields):
        o = self.local.setdefault(key, {"fields": {}, "t": 0.0})
        o["fields"].update(fields); o["t"] = time.monotonic()
        self.schedule_repaint()
        # Revisar si KORVEX ya lo confirmó en cuanto se pueda y, si no, al final
        old = self._timers.pop(key, None)
        if old: old.cancel()
        loop = asyncio.get_running_loop()
        self._timers[key] = loop.call_later(CONFIRM_S + 0.01, self._recheck, key)

    def _recheck(self, key):
        self._timers.pop(key, None)
        self.settle()
        if key in self.local:
            o = self.local[key]
            wait = max(0.05, o["t"] + HOLD_MAX_S - time.monotonic() + 0.01)
            self._timers[key] = asyncio.get_running_loop().call_later(wait, self._recheck, key)
        self.schedule_repaint()

    def settle(self):
        """Deja de mantener lo tocado que KORVEX ya confirmó (o que lleva
        demasiado sin confirmarse)."""
        now = time.monotonic()
        for key in list(self.local):
            if key in self.pending: continue
            o = self.local[key]
            real = target_of(self.state, key)
            age = now - o["t"]
            same = real is not None and all(real.get(k) == v for k, v in o["fields"].items())
            if (same and age >= CONFIRM_S) or age >= HOLD_MAX_S or real is None:
                del self.local[key]

    def schedule_repaint(self):
        """Repinta enseguida, pero como mucho ~30 veces por segundo: girar a
        lo loco no satura OpenDeck ni el USB de la Stream Deck."""
        if self._repaint_soon: return
        self._repaint_soon = True

        async def later():
            await asyncio.sleep(max(0.0, self._last_paint + PAINT_MIN_S - time.monotonic()))
            self._repaint_soon = False
            self._last_paint = time.monotonic()
            await self.paint_all()
        self._spawn(later())

    async def _flush_later(self):
        await asyncio.sleep(COALESCE_S)
        await self.flush()

    async def flush(self):
        pending, self.pending = self.pending, {}
        for key, (kind, val) in pending.items():
            if kind == "set":
                await self.send_korvex(volume_command(key, "set", val, self.proto))
            elif val:
                await self.send_korvex(volume_command(key, "up" if val > 0 else "down",
                                                      abs(val), self.proto))

    # ---------------- Pintar (solo si cambia) ----------------
    async def paint_all(self, force: bool = False):
        view = self.view()
        for ctx in list(self.contexts): await self.paint(ctx, force, view)

    async def paint(self, ctx, force: bool = False, view=None):
        c = self.contexts.get(ctx)
        if c is None or self.ws is None: return
        if c["action"] == ACTION_NOWPLAYING:
            await self.paint_now(ctx, c, force, view); return
        try:
            r = render(c["action"], c["settings"], self.view() if view is None else view, self.lang)
            fb = self.feedback(c["action"], r) if c["encoder"] and c["action"] in VOLUME_ACTIONS \
                else None
        except Exception as e:
            # Una tecla con algo raro no deja sin pintar a las demás (ni corta
            # la conexión con KORVEX, que es desde donde se pinta todo)
            if not c.get("bad"): log(f"no se pudo pintar {c['action']}: {e!r}")
            c["bad"] = True
            return
        c["bad"] = False
        if not force and self.sent.get(ctx) == r: return
        old, self.sent[ctx] = self.sent.get(ctx), r
        if old is None or old["state"] != r["state"]:
            await self.ws.send({"event": "setState", "context": ctx, "payload": {"state": r["state"]}})
        if fb is not None:
            if c.get("layout") == VU_LAYOUT:
                key = self.meter_key(c)
                c["vu"] = _int(self.peaks.get(key), default=0) if key else 0
                fb["vu"] = {"value": c["vu"]}
            await self.ws.send({"event": "setFeedback", "context": ctx, "payload": fb})
            return
        if c["action"] in MEDIA_ACTIONS: return       # su icono y el título que elijas
        title = r["title"] + (f"\n{r['value']}" if r["value"] else "")
        if old is None or (old["title"], old["value"]) != (r["title"], r["value"]):
            await self.ws.send({"event": "setTitle", "context": ctx,
                                "payload": {"title": title, "target": 0}})
        if old is None or (old["level"], old["muted"]) != (r["level"], r["muted"]):
            img = None
            if r["level"] is not None:
                img = self.images.get(self.key_icon(c["action"], r), r["level"], r["muted"])
            await self.ws.send({"event": "setImage", "context": ctx,
                                "payload": {"image": img or "", "target": 0}})

    @staticmethod
    def key_icon(action: str, r: dict) -> str:
        base = {ACTION_CHANNEL: "channel", ACTION_MIC: "mic", ACTION_SECOND: "second"}.get(action, "channel")
        return f"{base}_muted_key" if r["state"] == 1 else f"{base}_key"

    @staticmethod
    def feedback(action: str, r: dict) -> dict:
        """Pantalla de una rueda (diseño $B1: título, icono, valor y barra)."""
        base = {ACTION_CHANNEL: "channel", ACTION_MIC: "mic", ACTION_SECOND: "second"}.get(action, "channel")
        dim = r["state"] == 1
        # En la rueda el valor va grande (24 px en 108 px): «Silenciado» no cabe.
        # Muteado -> «Mute»; otro texto largo («KORVEX cerrado») -> al título.
        title, value = r["title"], r["value"]
        if r["muted"] and action != ACTION_SECOND and not value.endswith("%"): value = "Mute"
        elif len(value) > DIAL_VALUE_MAX: title, value = value, ""
        return {"title": title,
                "icon": f"icons/dial_{base}{'_muted' if dim else ''}.png",
                "value": {"value": value, "color": "#E54D4D" if r["muted"] else "#ECECF1"},
                "indicator": {"value": max(0, min(100, int(r["indicator"] or 0))),
                              "bar_fill_c": "#6B6B7A" if r["muted"] else "#5E6AD2"}}

    # ---------------- KORVEX ----------------
    async def send_korvex(self, cmd: str):
        if cmd: await self.send_line(f"action {cmd}")

    async def send_line(self, line: str):
        if self.kw is None: return
        try:
            self.kw.write(f"{line}\n".encode()); await self.kw.drain()
        except (OSError, ConnectionError):
            self.kw = None

    async def korvex_loop(self):
        wait = 1.0
        while True:
            try:
                reader, self.kw = await open_korvex(self.korvex_path, self.korvex_abstract)
                self.kw.write(b"subscribe\n"); await self.kw.drain()
                wait = 1.0
                while True:
                    line = await reader.readline()
                    if not line: break
                    if line.startswith(b"nowplaying "):
                        try: now = json.loads(line[11:])
                        except ValueError: continue
                        self.now = clean_now(now)
                        await self.paint_all()
                    elif line.startswith(b"peaks "):
                        try: pk = json.loads(line[6:])
                        except ValueError: continue
                        if isinstance(pk, dict):
                            self.peaks = pk
                            await self.paint_meters()
                    elif line.startswith(b"state "):
                        try: st = json.loads(line[6:])
                        except ValueError: continue
                        st = clean_state(st)
                        if st is not None:
                            self.state = st
                            self.settle()
                            await self.paint_all()
                            await self.ask_meters()   # un canal renombrado, KORVEX nuevo…
            except asyncio.CancelledError:
                raise
            except Exception as e:          # socket cerrado, línea enorme, estado raro…
                if not isinstance(e, (OSError, ConnectionError, asyncio.IncompleteReadError)):
                    log(f"KORVEX: {e!r}")
            if self.kw is not None:
                try: self.kw.close()
                except Exception: pass
            self.kw = None
            self._meters_asked = None               # al volver se piden otra vez
            self._now_asked, self.now = None, None
            if self.peaks:
                self.peaks = {}
                await self.paint_meters()
            if self.state is not None:
                self.state = None; self.local.clear(); self.pending.clear()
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
