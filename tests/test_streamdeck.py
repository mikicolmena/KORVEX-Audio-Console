"""Stream Deck: paso de las órdenes, canal de control (korvex.ipc /
ControlServer) y plugin de OpenDeck. Nada de esto necesita una Stream Deck:
OpenDeck y KORVEX se simulan con sockets locales."""

import asyncio, base64, importlib.util, json, os, pathlib, socket, struct, threading, time

import pytest

from korvex.actions import Action, parse_action
from korvex.audio.models import AppState, ChannelInfo
from korvex import ipc

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLUGIN_DIR = ROOT / "opendeck" / "com.korvex.audioconsole.sdPlugin"


def load_plugin():
    spec = importlib.util.spec_from_file_location("korvex_od_plugin", PLUGIN_DIR / "plugin.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def sample_state(gaming_vol=50, gaming_mute=False):
    st = AppState()
    st.channels = {
        "korvex_ch_system": ChannelInfo("korvex_ch_system", "System", 1, 80, is_system=True),
        "korvex_ch_gaming": ChannelInfo("korvex_ch_gaming", "Gaming", 2, gaming_vol, gaming_mute,
                                        eq=[3.0, 0.0, 0.0], night=True),
    }
    st.channel_order = ["korvex_ch_system", "korvex_ch_gaming"]
    st.mic = {"enabled": False, "active": False, "system_mute": True, "system_volume": 70,
              "volume": 100, "noise_enabled": True, "comp": False, "monitor": False}
    st.ducking = {"enabled": True, "trigger": "korvex_ch_discord", "targets": ["korvex_ch_gaming"]}
    st.limiter = {"enabled": False}
    st.physical_sinks = [{"name": "alsa_out", "description": "Scarlett 2i2"}]
    st.current_output_sink = "alsa_out"
    return st


# =============================================================================
# 1. Paso configurable
# =============================================================================
def test_parse_step():
    assert parse_action("up:Gaming:2") == Action("up", "Gaming", 2)
    assert parse_action("down:Mi Canal:10") == Action("down", "Mi Canal", 10)
    assert parse_action("up:Gaming") == Action("up", "Gaming", None)        # como antes
    assert parse_action("up:Canal:raro") == Action("up", "Canal:raro", None)
    assert parse_action("up:Gaming:0") == Action("up", "Gaming:0", None)    # fuera de 1-100
    assert parse_action("mic:up:3") == Action("global", "mic:up", 3)
    assert parse_action("mic:down") == Action("global", "mic:down")
    assert parse_action("mic:up:500") is None


def test_channel_step(worker):
    worker._channel_volumes = {"korvex_ch_gaming": 50}
    worker._channel_mutes = {"korvex_ch_gaming": False}
    worker.config["channels"].append({"name": "Gaming", "sink_name": "korvex_ch_gaming"})
    worker.set_volume = lambda sn, v: worker._channel_volumes.__setitem__(sn, max(0, min(100, v)))
    worker.channel_action("up", "Gaming", 2)
    assert worker._channel_volumes["korvex_ch_gaming"] == 52
    worker.channel_action("down", "Gaming", 12)
    assert worker._channel_volumes["korvex_ch_gaming"] == 40
    worker.channel_action("up", "Gaming", -1)                 # sin paso: 5 %
    assert worker._channel_volumes["korvex_ch_gaming"] == 45


def test_mic_step(worker):
    got = []
    worker._mic_step = got.append
    worker.global_action("mic:up:3"); worker.global_action("mic:down:7")
    worker.global_action("mic:up"); worker.global_action("mic:down:abc")
    assert got == [3, -7, 5, -5]


class FakeWindow:
    """Lo justo de MainWindow para probar handle_action y el lote de volumen."""
    from korvex.ui.main_window import MainWindow as _MW
    VOLUME_BATCH_MS = 30
    handle_action, _batch, _flush_volume_batch = _MW.handle_action, _MW._batch, _MW._flush_volume_batch
    _send, _on_action_done, MAX_INFLIGHT, _inflight = (_MW._send, _MW._on_action_done,
                                                      _MW.MAX_INFLIGHT, 0)

    def __init__(self):
        from PyQt6.QtCore import QTimer
        from korvex.actions import VolumeBatch
        self.sent = []
        sig = lambda tag: type("S", (), {"emit": staticmethod(
            lambda *a: self.sent.append((tag,) + a))})()
        self.global_action_requested = sig("g")
        self.channel_action_requested = sig("ch")
        self.mic_mute_requested = sig("micmute")
        # El motor «atiende» al momento: cada orden queda hecha al enviarse
        self.action_ack_requested = type("S", (), {"emit": staticmethod(
            lambda: self._on_action_done())})()
        self._volume_batch = VolumeBatch()
        self._batch_timer = QTimer(); self._batch_timer.setSingleShot(True)
        self._batch_timer.setInterval(self.VOLUME_BATCH_MS)
        self._batch_timer.timeout.connect(self._flush_volume_batch)


def test_window_passes_mic_step(qapp):
    w = FakeWindow()
    w.handle_action("mic:up:4"); w.handle_action("mic:down")
    w._flush_volume_batch()
    assert w.sent == [("g", "mic:down:1")]          # +4 -5 = -1, en una sola orden
    w.handle_action("mic:up:4"); w._flush_volume_batch()
    assert w.sent[-1] == ("g", "mic:up:4")
    w.handle_action("duck")                          # lo que no es volumen: tal cual
    assert w.sent[-1] == ("g", "duck")


# =============================================================================
# 2. --action sin cargar Qt
# =============================================================================
class FakeKorvex:
    """Servidor Unix que apunta lo que le llega."""
    def __init__(self, path):
        self.path, self.got = path, []
        self.sock = socket.socket(socket.AF_UNIX); self.sock.bind(path); self.sock.listen(4)
        self.t = threading.Thread(target=self._run, daemon=True); self.t.start()

    def _run(self):
        while True:
            try: c, _ = self.sock.accept()
            except OSError: return
            data = b""
            while True:
                piece = c.recv(4096)
                if not piece: break
                data += piece
            self.got.append(data); c.close()

    def close(self): self.sock.close()


def test_fast_action(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    srv = FakeKorvex(ipc.socket_path())
    try:
        assert ipc.fast_action(["--action", "up:Gaming:2"])
        assert ipc.fast_action(["--action=mute:Mi  Canal"])
        assert ipc.fast_action(["--action"])                          # = show
        assert not ipc.fast_action(["--minimized"])                   # no es --action
        for _ in range(100):
            if len(srv.got) == 3: break
            time.sleep(0.01)
        assert srv.got == [b"action up:Gaming:2\n", b"action mute:Mi Canal\n", b"action show\n"]
    finally:
        srv.close()
    os.remove(ipc.socket_path())
    assert not ipc.fast_action(["--action", "show"])                  # no está abierta


def test_launcher_does_not_import_qt_for_actions(tmp_path):
    """Con la app abierta, --action no carga PyQt6 (por eso tarda ms)."""
    import subprocess, sys
    env = dict(os.environ, XDG_RUNTIME_DIR=str(tmp_path))
    srv = FakeKorvex(os.path.join(str(tmp_path), ipc.SOCKET_NAME))
    try:
        code = ("import runpy, sys; sys.argv=['korvexaudioconsole.py','--action','mute:*'];\n"
                "try: runpy.run_path('korvexaudioconsole.py', run_name='__main__')\n"
                "except SystemExit as e: assert e.code == 0, e.code\n"
                "assert not any(m.startswith('PyQt6') for m in sys.modules), 'Qt cargado'")
        r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env,
                           capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, r.stderr
    finally:
        srv.close()


# =============================================================================
# 3. Estado para la Stream Deck y servidor de control
# =============================================================================
def test_deck_state():
    snap = ipc.deck_state(sample_state(), "9.9.9")
    assert snap["v"] == ipc.PROTOCOL_VERSION and snap["app"] == "9.9.9"
    assert [c["id"] for c in snap["channels"]] == ["korvex_ch_system", "korvex_ch_gaming"]
    g = snap["channels"][1]
    assert g == {"id": "korvex_ch_gaming", "name": "Gaming", "volume": 50, "mute": False,
                 "system": False, "eq": True, "eq_bypass": False, "night": True}
    # Sin KORVEX Mic: el micro del sistema
    assert snap["mic"]["korvex"] is False and snap["mic"]["mute"] is True
    assert snap["mic"]["volume"] == 70 and snap["mic"]["noise"] is True
    assert snap["ducking"] and snap["ducking_ready"] and not snap["limiter"]
    assert snap["output"] == "Scarlett 2i2"
    json.dumps(snap)                                             # se puede mandar tal cual


def pump(qapp, cond, timeout=2.0):
    end = time.time() + timeout
    while time.time() < end:
        qapp.processEvents()
        if cond(): return True
        time.sleep(0.005)
    return False


@pytest.fixture
def server(qapp, tmp_path):
    from korvex.control_server import ControlServer
    calls = {"action": [], "show": 0}
    srv = ControlServer(str(tmp_path / "k.sock"), calls["action"].append,
                        lambda: calls.__setitem__("show", calls["show"] + 1), abstract=None)
    assert srv.listen()
    srv.calls = calls
    yield srv
    srv.close()


def client(path, data=b"", timeout=1.0):
    s = socket.socket(socket.AF_UNIX); s.settimeout(timeout); s.connect(path)
    if data: s.sendall(data)
    return s


def test_server_old_clients(qapp, server):
    # Como las versiones anteriores de --action: una orden y cerrar
    client(server.path, b"action mute:Gaming\n").close()
    assert pump(qapp, lambda: server.calls["action"] == ["mute:Gaming"])
    # Sin «\n» al final también vale
    client(server.path, b"action up:Gaming:3").close()
    assert pump(qapp, lambda: server.calls["action"][-1:] == ["up:Gaming:3"])
    # Abrir la app otra vez: conectar y cerrar = mostrar la ventana
    client(server.path).close()
    assert pump(qapp, lambda: server.calls["show"] == 1)
    assert server.calls["show"] == 1 and len(server.calls["action"]) == 2


def read_line(s):
    buf = b""
    while not buf.endswith(b"\n"):
        piece = s.recv(65536)
        if not piece: break
        buf += piece
    return buf


def test_server_subscribe_pushes_only_changes(qapp, server):
    server.MIN_PUSH_INTERVAL = 0.0
    server.on_state_updated(sample_state(50))
    s = client(server.path, b"subscribe\n")
    s.setblocking(False)
    lines = []

    def got(n):
        try: lines.extend(l for l in read_line(s).split(b"\n") if l)
        except BlockingIOError: pass
        return len(lines) >= n
    assert pump(qapp, lambda: got(1))
    assert json.loads(lines[0][6:])["channels"][1]["volume"] == 50
    server.on_state_updated(sample_state(50))               # igual: no se manda nada
    pump(qapp, lambda: got(2), timeout=0.3)
    assert len(lines) == 1
    server.on_state_updated(sample_state(61, True))          # cambio: se manda
    assert pump(qapp, lambda: got(2))
    ch = json.loads(lines[1][6:])["channels"][1]
    assert ch["volume"] == 61 and ch["mute"] is True
    s.close()


def test_server_without_subscribers_costs_nothing(qapp, server, monkeypatch):
    import korvex.control_server as cs
    calls = []
    monkeypatch.setattr(cs, "deck_state", lambda st, v: calls.append(1) or {"x": 1})
    for _ in range(20): server.on_state_updated(sample_state())
    assert calls == []                      # nadie escucha: no se resume nada
    s = client(server.path, b"state\n")
    s.setblocking(False)
    out = []

    def got():
        try: out.append(read_line(s))
        except BlockingIOError: pass
        return bool(out)
    assert pump(qapp, got)
    assert out[0] == b'state {"x":1,"media":{"playing":false,"players":0}}\n' and calls == [1]
    s.close()


def test_server_rejects_garbage(qapp, server):
    s = client(server.path, b"x" * 10000)            # sin «\n» y enorme
    assert pump(qapp, lambda: not server._clients)
    s.close()
    client(server.path, b"rm -rf /\nping\n").close()   # orden desconocida: se ignora
    pump(qapp, lambda: False, timeout=0.2)
    assert server.calls["action"] == [] and server.calls["show"] == 0


# =============================================================================
# 4. Plugin de OpenDeck
# =============================================================================
def test_plugin_manifest():
    from korvex.meta import APP_VERSION
    m = json.loads((PLUGIN_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert m["Version"] == APP_VERSION, "sube también la versión del plugin"
    assert m["CodePathLin"] == "plugin.py" and {"Platform": "linux"} in m["OS"]
    for a in m["Actions"]:
        for st in a["States"]:
            assert (PLUGIN_DIR / (st["Image"] + "@2x.png")).is_file(), st["Image"]
        if "Encoder" in a: assert a["Encoder"]["layout"] == "$B1"
    assert (PLUGIN_DIR / "pi" / "index.html").is_file()
    assert os.access(PLUGIN_DIR / "plugin.py", os.X_OK)


def test_plugin_render_and_commands():
    p = load_plugin()
    snap = ipc.deck_state(sample_state(), "x")
    chan = {"channel": "korvex_ch_gaming"}
    r = p.render(p.ACTION_CHANNEL, chan, snap, "es")
    assert r == {"title": "Gaming", "value": "50 %", "indicator": 50, "state": 0,
                 "level": 50, "muted": False}
    snap["channels"][1]["mute"] = True
    assert p.render(p.ACTION_CHANNEL, chan, snap, "en")["value"] == "Muted"
    assert p.render(p.ACTION_CHANNEL, {}, snap, "es")["value"] == "Elige canal"
    assert p.render(p.ACTION_CHANNEL, {"channel": "korvex_ch_nada"}, snap, "es")["value"] == "No existe"
    assert p.render(p.ACTION_CHANNEL, chan, None, "es")["value"] == "KORVEX cerrado"
    m = p.render(p.ACTION_MIC, {}, snap, "es")
    assert m["state"] == 1 and m["value"] == "Silenciado"
    assert p.render(p.ACTION_COMMAND, {"command": "duck"}, snap, "es")["state"] == 1
    assert p.render(p.ACTION_COMMAND, {"command": "limiter"}, snap, "es")["state"] == 0
    assert p.render(p.ACTION_COMMAND, {"command": "night", "channel": "korvex_ch_gaming"},
                    snap, "es")["state"] == 1
    out = p.render(p.ACTION_COMMAND, {"command": "output", "output": "alsa_out"}, snap, "es")
    assert out["title"] == "Scarlett 2i2" and out["state"] == 1
    # Doble salida sin configurar / apagada / encendida
    assert p.render(p.ACTION_SECOND, {}, snap, "es")["value"] == "Sin configurar"
    snap["second"] = {"ready": True, "enabled": False, "volume": 40, "name": "Altavoces"}
    sec = p.render(p.ACTION_SECOND, {}, snap, "es")
    assert sec["value"] == "Apagada" and sec["state"] == 1 and sec["level"] == 40
    # La rueda: «Silenciado» no cabe -> «Mute»; «KORVEX cerrado» va al título
    fb = p.Plugin.feedback(p.ACTION_CHANNEL, p.render(p.ACTION_CHANNEL, chan, snap, "es"))
    assert fb["value"]["value"] == "Mute" and fb["icon"] == "icons/dial_channel_muted.png"
    assert (PLUGIN_DIR / fb["icon"]).is_file()
    fb = p.Plugin.feedback(p.ACTION_CHANNEL, p.render(p.ACTION_CHANNEL, chan, None, "es"))
    assert fb["title"] == "KORVEX cerrado" and fb["value"]["value"] == ""
    # Órdenes
    ch = ("ch", "korvex_ch_gaming")
    assert p.volume_command(ch, "set", 62) == "set:korvex_ch_gaming:62"
    assert p.volume_command(ch, "up", 6) == "up:korvex_ch_gaming:6"
    assert p.volume_command(ch, "mute") == "mute:korvex_ch_gaming"
    assert p.volume_command(("mic",), "set", 80) == "mic:set:80"
    assert p.volume_command(("mic",), "set", 80, proto=1) == ""        # KORVEX antiguo
    assert p.volume_command(("second",), "toggle") == "second:toggle"
    assert p.volume_command(None, "mute") == ""
    assert p.command_for({"command": "eq", "channel": "x"}) == "eq:x"
    assert p.command_for({"command": "eq"}) == ""
    assert p.command_for({"command": "output", "output": "alsa_out"}) == "output:alsa_out"
    assert p.command_for({"command": "rm -rf"}) == ""
    assert p.press_of(p.ACTION_SECOND, {"press": "mute"}) == "toggle"
    assert p.press_of(p.ACTION_CHANNEL, {"press": "set"}) == "set"
    # Todo lo que manda el plugin lo entiende KORVEX
    for cmd in ("set:korvex_ch_gaming:62", "up:korvex_ch_gaming:6", "mic:down:2", "mic:set:0",
                "mute:*", "output:next", "output:alsa_out", "eq:x", "second:toggle",
                "second:set:40", "mic:eq"):
        assert parse_action(cmd) is not None, cmd
    for cmd in p.COMMANDS:
        if cmd not in ("eq", "night", "output"): assert parse_action(cmd) is not None, cmd


def test_plugin_key_images():
    """La barra de volumen de las teclas: PNG válido, y no se recalcula si se repite."""
    p = load_plugin()
    ki = p.KeyImages(str(PLUGIN_DIR / "icons"))
    url = ki.get("channel_key", 62, False)
    assert url.startswith("data:image/png;base64,")
    w, h, px = p.png_decode(base64.b64decode(url.split(",", 1)[1]))
    assert (w, h) == (144, 144) and len(px) == 144 * 144 * 4
    # Arriba de la barra: el fondo; abajo: el color del volumen
    x = int(144 * 0.83)
    assert px[(int(144 * 0.17) * 144 + x) * 4:][:4] == p.BAR_TRACK
    assert px[(int(144 * 0.58) * 144 + x) * 4:][:4] == p.BAR_FILL
    assert ki.get("channel_key", 62, False) is url
    assert ki.get("no_existe", 5, False) is None                     # sin icono: sin imagen
    for name in ("channel_key", "channel_muted_key", "mic_key", "mic_muted_key",
                 "second_key", "second_muted_key"):
        assert ki.get(name, 50, False), name


def test_plugin_websocket_frames():
    p = load_plugin()
    mask = b"\x01\x02\x03\x04"
    for n in (0, 5, 200, 70000):
        data = bytes(range(256)) * (n // 256) + bytes(range(n % 256))
        f = p.ws_frame(data, 1, mask)
        assert f[0] == 0x81
        off = 2 if n < 126 else (4 if n < 65536 else 10)
        assert f[off:off + 4] == mask
        assert p.ws_mask(f[off + 4:], mask) == data
    # Ejemplo del RFC 6455, apartado 1.3
    assert p.ws_accept_key("dGhlIHNhbXBsZSBub25jZQ==") == "s3pPLMBiTxaQ9kYGzzhZRbK+xOo="


async def _fake_opendeck(events_in, sent_out, ready):
    """Servidor WebSocket mínimo que hace de OpenDeck."""
    async def handle(reader, writer):
        head = await reader.readuntil(b"\r\n\r\n")
        key = next(l.split(b":", 1)[1].strip() for l in head.split(b"\r\n")
                   if l.lower().startswith(b"sec-websocket-key"))
        acc = base64.b64encode(__import__("hashlib").sha1(
            key + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest())
        writer.write(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                     b"Connection: Upgrade\r\nSec-WebSocket-Accept: " + acc + b"\r\n\r\n")

        async def reader_task():
            while True:
                b0, b1 = await reader.readexactly(2)
                n = b1 & 0x7F
                if n == 126: n = struct.unpack("!H", await reader.readexactly(2))[0]
                mask = await reader.readexactly(4)
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(await reader.readexactly(n)))
                sent_out.append(json.loads(data))
        t = asyncio.ensure_future(reader_task())
        while True:
            ev = await events_in.get()
            if ev is None: break
            raw = json.dumps(ev).encode()
            writer.write(bytes([0x81, len(raw)]) + raw if len(raw) < 126 else
                         bytes([0x81, 126]) + struct.pack("!H", len(raw)) + raw)
            await writer.drain()
        writer.write(b"\x88\x00"); await writer.drain()
        await asyncio.sleep(0.05); t.cancel()
    srv = await asyncio.start_server(handle, "127.0.0.1", 0)
    ready.set_result(srv.sockets[0].getsockname()[1])
    return srv


def test_plugin_end_to_end(tmp_path):
    """OpenDeck y KORVEX simulados: giros rápidos -> UNA orden con el paso
    sumado, y la pantalla de la rueda cambia al momento."""
    p = load_plugin()
    p.COALESCE_S = 0.05
    k_path = str(tmp_path / "k.sock")
    to_korvex, meters = [], []
    snap = ipc.deck_state(sample_state(50), "x")

    async def scenario():
        async def korvex(reader, writer):
            line = await reader.readline()
            assert line == b"subscribe\n"
            writer.write(ipc.encode_state(snap)); await writer.drain()
            while True:
                line = await reader.readline()
                if not line: break
                if line.startswith(b"meters "):          # vúmetro de la rueda
                    meters.append(line.decode()[7:].strip()); continue
                assert line.startswith(b"action ")
                to_korvex.append(line.decode()[7:].strip())
        ksrv = await asyncio.start_unix_server(korvex, k_path)
        events, sent, ready = asyncio.Queue(), [], asyncio.get_running_loop().create_future()
        wsrv = await _fake_opendeck(events, sent, ready)
        port = await ready
        plugin = p.Plugin(port, "uuid-1", "registerPlugin", {"application": {"language": "es"}},
                          korvex_abstract=None, korvex_path=k_path)
        run = asyncio.ensure_future(plugin.run())
        for _ in range(100):
            if plugin.state is not None: break
            await asyncio.sleep(0.01)
        ctx = "dev.Default.Encoder.0.0"
        await events.put({"event": "willAppear", "action": p.ACTION_CHANNEL, "context": ctx,
                          "payload": {"controller": "Encoder", "settings":
                                      {"channel": "korvex_ch_gaming", "step": 2}}})
        for _ in range(3):                       # giro rápido: 3 eventos en ~20 ms
            await events.put({"event": "dialRotate", "action": p.ACTION_CHANNEL, "context": ctx,
                              "payload": {"ticks": 2}})
            await asyncio.sleep(0.007)
        await asyncio.sleep(0.02)
        await events.put({"event": "dialDown", "action": p.ACTION_CHANNEL, "context": ctx,
                          "payload": {}})
        await asyncio.sleep(0.3)
        await events.put(None)
        await asyncio.wait_for(run, 2)
        wsrv.close(); ksrv.close()
        return sent

    sent = asyncio.run(scenario())
    assert sent[0] == {"event": "registerPlugin", "uuid": "uuid-1"}
    # Los tres giros (2 ticks x paso 2) se juntan en una sola orden, con el
    # volumen exacto que se ve
    assert [c for c in to_korvex if not c.startswith("mute:")] == ["set:korvex_ch_gaming:62"]
    # El mute llega DESPUÉS del giro que se hizo antes (mismo orden que en la mano)
    assert to_korvex.index("mute:korvex_ch_gaming") > to_korvex.index("set:korvex_ch_gaming:62")
    feedback = [m["payload"] for m in sent if m["event"] == "setFeedback"]
    assert feedback[0]["value"]["value"] == "50 %"
    assert any(f["value"]["value"] == "62 %" for f in feedback)        # al momento
    assert feedback[-1]["value"]["value"] == "Mute"                    # mute al momento
    states = [m["payload"]["state"] for m in sent if m["event"] == "setState"]
    assert states[-1] == 1
    # La rueda pide el vúmetro de su canal y usa el diseño con vúmetro
    assert meters == ["korvex_ch_gaming"]
    assert {"event": "setFeedbackLayout", "context": "dev.Default.Encoder.0.0",
            "payload": {"layout": p.VU_LAYOUT}} in sent


def test_install_plugin(tmp_path, isolated_home):
    from korvex import opendeck
    from korvex.meta import APP_VERSION
    assert opendeck.installed_version() == ""
    dirs = opendeck.install_plugin()
    assert dirs == [str(isolated_home / ".config/opendeck/plugins" / opendeck.PLUGIN_ID)]
    assert opendeck.installed_version() == APP_VERSION
    assert os.access(os.path.join(dirs[0], "plugin.py"), os.X_OK)
    # Otra vez (actualizar): sin restos
    opendeck.install_plugin()
    assert sorted(os.listdir(isolated_home / ".config/opendeck/plugins")) == [opendeck.PLUGIN_ID]
    # Con el Flatpak de OpenDeck instalado, también en su carpeta
    (isolated_home / ".var/app" / opendeck.FLATPAK_ID).mkdir(parents=True)
    assert len(opendeck.install_plugin()) == 2
