"""Locuras con la Stream Deck: girar muy rápido, dos ruedas a la vez, ráfagas
de órdenes, clientes que no paran… La app no se puede atascar ni caer, y al
final el volumen tiene que ser el que se ve."""

import asyncio, json, os, random, subprocess, sys, textwrap, time

import pytest

from korvex import ipc
from korvex.actions import Action, VolumeBatch, parse_action
from tests.test_streamdeck import (FakeWindow, _fake_opendeck, client, load_plugin, pump,
                                   read_line, sample_state)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# =============================================================================
# Órdenes nuevas
# =============================================================================
def test_parse_new_actions():
    assert parse_action("mic:set:80") == Action("global", "mic:set", 80)
    assert parse_action("mic:set:0") == Action("global", "mic:set", 0)
    assert parse_action("mic:set:250") == Action("global", "mic:set", 100)
    assert parse_action("mic:set") is None and parse_action("mic:set:x") is None
    assert parse_action("second:toggle") == Action("global", "second:toggle")
    assert parse_action("second:up:3") == Action("global", "second:up", 3)
    assert parse_action("second:set:40") == Action("global", "second:set", 40)
    assert parse_action("output:Auriculares USB") == Action("output", "Auriculares USB")
    assert parse_action("output:next") == Action("global", "output:next")
    assert parse_action("output:") is None


def test_volume_batch():
    b = VolumeBatch()
    for _ in range(50): b.add(("ch", "Gaming"), "up", 2)
    b.add(("ch", "Music"), "down", None)                # sin paso: 5 %
    b.add(("mic",), "up", 3); b.add(("mic",), "down", 3)   # se anulan
    assert sorted(b.take()) == [(("ch", "Gaming"), "up", 100), (("ch", "Music"), "down", 5)]
    assert not b and b.take() == []
    b.add(("ch", "G"), "up", 2); b.add(("ch", "G"), "set", 50); b.add(("ch", "G"), "up", 2)
    assert b.take() == [(("ch", "G"), "set", 52)]
    b.add(("ch", "G"), "set", 98); b.add(("ch", "G"), "up", 20)
    assert b.take() == [(("ch", "G"), "set", 100)]


def test_worker_new_actions(worker):
    sets = []
    worker._mic_step = lambda d, absolute=None: sets.append(("mic", d, absolute))
    worker.global_action("mic:set:80"); worker.global_action("mic:set")
    assert sets == [("mic", 0, 80)]
    # Doble salida
    worker.config["second_output"] = {"enabled": False, "sink": "", "volume": 60}
    said = []
    worker.action_feedback.connect(lambda info: said.append(info))
    worker.global_action("second:toggle")               # sin configurar: solo avisa
    assert worker._second_cfg()["enabled"] is False and said
    vols = []
    worker.set_second_volume = vols.append
    worker.global_action("second:up:5"); worker.global_action("second:set:30")
    worker.global_action("second:down")
    assert vols == [65, 30, 55]
    toggles = []
    worker.config["second_output"]["sink"] = "alsa_hdmi"
    worker.set_second_output = lambda on, sink: toggles.append((on, sink))
    worker.global_action("second:toggle")
    assert toggles == [(True, "alsa_hdmi")]


def test_worker_pick_output(worker):
    worker._running = True
    worker.pulse = object()
    worker._get_physical_sinks_raw = lambda *a: [
        {"name": "alsa_usb", "description": "Auriculares USB"},
        {"name": "alsa_hdmi", "description": "HDMI"}]
    routed = []
    worker._update_output_routing = lambda: routed.append(worker.config["output_sink"])
    worker._active_output = "alsa_usb"
    worker.global_action("output:hdmi")                 # por nombre, sin mayúsculas
    assert worker.config["output_sink"] == "alsa_hdmi" and routed == ["alsa_hdmi"]
    worker._active_output = "alsa_hdmi"
    worker.global_action("output:alsa_usb")             # o por sink
    assert routed == ["alsa_hdmi", "alsa_usb"]
    worker.global_action("output:No existe")            # desconectada: no se toca nada
    assert worker.config["output_sink"] == "alsa_usb"
    assert worker._ops_lock.acquire(timeout=0.1)        # el candado quedó libre
    worker._ops_lock.release()


def test_deck_state_new_fields():
    st = sample_state()
    st.second_output = {"enabled": True, "sink": "alsa_hdmi", "desc": "HDMI", "volume": 0}
    st.mic.update({"enabled": True, "active": True, "eq_mode": "simple", "eq": [2, 0, 0],
                   "eq_bypass": False})
    snap = ipc.deck_state(st, "x")
    assert snap["v"] == ipc.PROTOCOL_VERSION
    assert snap["outputs"] == [{"id": "alsa_out", "name": "Scarlett 2i2"}]
    assert snap["output_id"] == "alsa_out"
    assert snap["second"] == {"ready": True, "enabled": True, "volume": 0, "name": "HDMI"}
    assert snap["mic"]["eq"] is True and snap["mic"]["eq_bypass"] is False
    json.dumps(snap)


# =============================================================================
# La ventana: miles de órdenes seguidas -> unas pocas al motor
# =============================================================================
def test_window_flood_two_channels(qapp):
    w = FakeWindow()
    t0 = time.perf_counter()
    for i in range(5000):
        w.handle_action("up:Gaming:1" if i % 2 else "down:Music:1")
    elapsed = time.perf_counter() - t0
    assert elapsed < 1.0, f"5000 órdenes en {elapsed:.2f} s"
    assert w.sent == []                                  # aún juntándose
    assert pump(qapp, lambda: w.sent, timeout=1.0)
    assert sorted(w.sent) == [("ch", "down", "Music", 100), ("ch", "up", "Gaming", 100)]
    # Un mute en medio: los volúmenes de antes van antes (orden real)
    w.sent.clear()
    w.handle_action("up:Gaming:2"); w.handle_action("mute:Gaming"); w.handle_action("up:Gaming:2")
    pump(qapp, lambda: len(w.sent) >= 3, timeout=1.0)
    assert w.sent == [("ch", "up", "Gaming", 2), ("ch", "mute", "Gaming", -1),
                      ("ch", "up", "Gaming", 2)]


# =============================================================================
# El motor de verdad (con un PipeWire de mentira): ráfagas sin atascarse
# =============================================================================
class CountingPulse:
    """Cuenta lo que se le pide a PipeWire; cada llamada tarda como una real."""
    def __init__(self, delay=0.0002):
        self.delay, self.calls = delay, 0
        self.vol = {}

    def _t(self):
        self.calls += 1
        if self.delay: time.sleep(self.delay)

    def sink_info(self, idx):
        self._t()
        from types import SimpleNamespace as NS
        return NS(volume=NS(values=[1.0, 1.0]))

    def sink_volume_set(self, idx, vol): self._t(); self.vol[idx] = vol.values[0]
    def sink_mute(self, idx, mute): self._t()


def test_worker_burst_is_cheap(worker):
    worker._running = True
    worker.pulse = CountingPulse()
    sinks = {"korvex_ch_gaming": 1, "korvex_ch_music": 2}
    worker._get_sink_index = sinks.get
    worker._channel_volumes = {"korvex_ch_gaming": 50, "korvex_ch_music": 50}
    worker._channel_mutes = {"korvex_ch_gaming": False, "korvex_ch_music": False}
    for sn, name in (("korvex_ch_gaming", "Gaming"), ("korvex_ch_music", "Music")):
        worker.config["channels"].append({"name": name, "sink_name": sn})
    saves = []
    worker._flush_config = lambda: saves.append(1)
    t0 = time.perf_counter()
    for i in range(2000):
        worker.channel_action("up" if i % 4 < 2 else "down", "Gaming" if i % 2 else "Music", 1)
        if i % 100 == 0: worker.channel_action("mute", "Gaming", -1)
    dt = time.perf_counter() - t0
    assert dt < 5.0, f"2000 órdenes en {dt:.2f} s"
    # Subir y bajar lo mismo: igual que al principio; 20 mutes: sin mutear
    assert worker._channel_volumes == {"korvex_ch_gaming": 50, "korvex_ch_music": 50}
    assert worker._channel_mutes["korvex_ch_gaming"] is False
    assert saves == []                       # el guardado se junta (QTimer, no en cada orden)
    assert worker._ops_lock.acquire(timeout=0.1); worker._ops_lock.release()


# =============================================================================
# El canal de control: clientes desbocados y dos a la vez
# =============================================================================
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


def test_server_flood_is_limited(qapp, server):
    """Un cliente que manda 20 000 órdenes de golpe: pasan unas 200 (la
    ráfaga), el resto se descarta y el servidor sigue contestando."""
    a = client(server.path); b = client(server.path)
    blob = b"".join(b"action up:Gaming:1\n" for _ in range(20000))
    a.setblocking(False); b.setblocking(False)
    sent_a = sent_b = 0
    end = time.time() + 5
    while (sent_a < len(blob) or sent_b < len(blob)) and time.time() < end:
        for s, n in ((a, "a"), (b, "b")):
            off = sent_a if n == "a" else sent_b
            if off >= len(blob): continue
            try: k = s.send(blob[off:off + 65536])
            except BlockingIOError: k = 0
            if n == "a": sent_a += k
            else: sent_b += k
        qapp.processEvents()
    pump(qapp, lambda: False, timeout=0.3)
    got = len(server.calls["action"])
    assert 2 * 200 <= got < 2 * 200 + 2 * 100 * 6, got     # ráfaga + 100/s cada uno
    # Sigue vivo: contesta a otro cliente al momento
    c = client(server.path, b"ping\n"); c.setblocking(False)
    out = []

    def pong():
        try: out.append(read_line(c))
        except BlockingIOError: pass
        return bool(out)
    assert pump(qapp, pong)
    assert out[0] == b"pong\n"
    for s in (a, b, c): s.close()


def test_server_many_clients_open_and_close(qapp, server):
    """--action lanzado sin parar desde dos macros a la vez: 2 x 300 órdenes
    con conexiones cortas, todas entregadas (aunque se llene la cola del
    socket) y ninguna conexión colgada."""
    import threading
    fails = []

    def macro(ch):
        for i in range(300):
            if not ipc.send_action(f"set:{ch}:{i % 101}", timeout=2.0, path=server.path):
                fails.append(i)
    ts = [threading.Thread(target=macro, args=(ch,)) for ch in ("Gaming", "Music")]
    for t in ts: t.start()
    assert pump(qapp, lambda: len(server.calls["action"]) == 600 or fails, timeout=20)
    for t in ts: t.join(5)
    assert fails == [] and len(server.calls["action"]) == 600
    assert pump(qapp, lambda: not server._clients, timeout=2)   # no queda ninguna colgada


# =============================================================================
# Un error dentro de Qt no cierra la app
# =============================================================================
def test_excepthook_keeps_app_alive(tmp_path):
    code = textwrap.dedent("""
        import sys
        sys.path.insert(0, %r)
        from PyQt6.QtCore import QCoreApplication, QTimer
        from korvex.log import install_excepthook, setup_file_log
        print("LOG=" + setup_file_log(), flush=True)
        install_excepthook()
        app = QCoreApplication([])
        def boom(): raise RuntimeError("fallo de prueba")
        QTimer.singleShot(0, boom)
        QTimer.singleShot(50, lambda: print("SIGUE VIVA", flush=True))
        QTimer.singleShot(80, app.quit)
        app.exec()
    """ % ROOT)
    env = dict(os.environ, HOME=str(tmp_path), QT_QPA_PLATFORM="offscreen")
    with_hook = subprocess.run([sys.executable, "-c", code], capture_output=True,
                               text=True, env=env, timeout=30)
    assert with_hook.returncode == 0, with_hook.stderr
    assert "SIGUE VIVA" in with_hook.stdout
    assert "error no controlado: RuntimeError: fallo de prueba" in with_hook.stdout
    # Va al registro de KORVEX (antes solo salía por la terminal)
    log_file = next(l[4:] for l in with_hook.stdout.splitlines() if l.startswith("LOG="))
    text = open(log_file, encoding="utf-8").read()
    assert "error no controlado: RuntimeError: fallo de prueba" in text
    assert "Traceback" in text and with_hook.stdout.count("error no controlado") == 1


# =============================================================================
# El plugin: dos ruedas a la vez girando sin parar
# =============================================================================
def test_plugin_two_dials_crazy(tmp_path):
    """Tres ruedas (dos del mismo canal) girando a lo loco a la vez, con
    pulsaciones en medio. KORVEX de mentira: aplica las órdenes y manda el
    estado como el de verdad (cada 250 ms, con retraso). Comprueba:
    * pocas órdenes (se juntan), nunca una cola enorme;
    * la rueda que solo sube nunca se ve bajar (sin saltos atrás);
    * al acabar, lo que se ve == lo que tiene KORVEX == lo esperado."""
    p = load_plugin()
    k_path = str(tmp_path / "k.sock")
    snap = ipc.deck_state(sample_state(50), "x")
    snap["channels"][0]["volume"] = 10                  # System empieza en 10
    korvex_cmds = []
    rnd = random.Random(7)

    def apply(cmd):
        act = parse_action(cmd)
        ch = next(c for c in snap["channels"] if c["id"] == act.channel)
        if act.kind == "set": ch["volume"] = act.value
        elif act.kind == "mute": ch["mute"] = not ch["mute"]
        else:
            ch["volume"] = max(0, min(100, ch["volume"] + (act.value if act.kind == "up" else -act.value)))

    async def scenario():
        async def korvex(reader, writer):
            assert await reader.readline() == b"subscribe\n"
            writer.write(ipc.encode_state(snap)); await writer.drain()

            async def pusher():                          # estado cada 250 ms si cambió
                last = None
                while True:
                    await asyncio.sleep(0.25)
                    enc = ipc.encode_state(snap)
                    if enc != last: writer.write(enc); await writer.drain(); last = enc
            t = asyncio.ensure_future(pusher())
            try:
                while True:
                    line = await reader.readline()
                    if not line: break
                    if line.startswith(b"meters"): continue      # vúmetros de las ruedas
                    cmd = line.decode()[7:].strip()
                    korvex_cmds.append((time.monotonic(), cmd))
                    await asyncio.sleep(0.003)          # lo que tarda el motor de verdad
                    apply(cmd)
            finally:
                t.cancel()
        ksrv = await asyncio.start_unix_server(korvex, k_path)
        events, sent, ready = asyncio.Queue(), [], asyncio.get_running_loop().create_future()
        wsrv = await _fake_opendeck(events, sent, ready)
        port = await ready
        plugin = p.Plugin(port, "uuid", "registerPlugin", {"application": {"language": "es"}},
                          korvex_abstract=None, korvex_path=k_path)
        run = asyncio.ensure_future(plugin.run())
        for _ in range(200):
            if plugin.state is not None: break
            await asyncio.sleep(0.01)
        dials = {"A": ("korvex_ch_gaming", 1), "B": ("korvex_ch_system", 2),
                 "C": ("korvex_ch_gaming", 3)}
        for name, (ch, step) in dials.items():
            await events.put({"event": "willAppear", "action": p.ACTION_CHANNEL,
                              "context": f"dev.P.Encoder.{name}.0",
                              "payload": {"controller": "Encoder",
                                          "settings": {"channel": ch, "step": step}}})
        await asyncio.sleep(0.05)
        expected = {"korvex_ch_gaming": 50, "korvex_ch_system": 10}
        mutes = {"korvex_ch_gaming": False, "korvex_ch_system": False}
        cpu0, t0 = time.process_time(), time.monotonic()
        for i in range(600):                            # ~1,2 s de locura
            name = rnd.choice("AABBC")
            ch, step = dials[name]
            ticks = rnd.choice((1, 1, 2, 3)) if name == "A" else rnd.choice((-3, -1, 1, 2, 4))
            if name == "C": ticks = rnd.choice((1, 2))
            expected[ch] = max(0, min(100, expected[ch] + ticks * step))
            await events.put({"event": "dialRotate", "action": p.ACTION_CHANNEL,
                              "context": f"dev.P.Encoder.{name}.0", "payload": {"ticks": ticks}})
            if i % 150 == 75:                           # pulsar B en medio = mute
                await events.put({"event": "dialDown", "action": p.ACTION_CHANNEL,
                                  "context": "dev.P.Encoder.B.0", "payload": {}})
                mutes["korvex_ch_system"] = not mutes["korvex_ch_system"]
            await asyncio.sleep(0.002)
        busy = time.monotonic() - t0
        cpu = time.process_time() - cpu0
        await asyncio.sleep(p.HOLD_MAX_S + 0.6)        # que KORVEX lo confirme todo
        shown = {k: plugin.sent[f"dev.P.Encoder.{k}.0"] for k in dials}
        await events.put(None)
        await asyncio.wait_for(run, 3)
        wsrv.close(); ksrv.close()
        return sent, expected, mutes, busy, cpu, shown

    sent, expected, mutes, busy, cpu, shown = asyncio.run(scenario())
    vols = {c["id"]: c["volume"] for c in snap["channels"]}
    assert vols == expected, (vols, expected)
    assert {c["id"]: c["mute"] for c in snap["channels"]} == mutes
    # Pocas órdenes: como mucho una cada 40 ms por canal (+ los mutes)
    n_vol = sum(1 for _t, c in korvex_cmds if c.startswith("set:"))
    assert n_vol <= 2 * (busy / p.COALESCE_S) + 10, (n_vol, busy)
    assert n_vol < 120
    # Lo que se ve al final es lo de KORVEX
    assert shown["A"]["value"] == f"{expected['korvex_ch_gaming']} %"
    assert shown["C"]["value"] == shown["A"]["value"]
    assert shown["B"]["muted"] is mutes["korvex_ch_system"]
    assert shown["B"]["indicator"] == expected["korvex_ch_system"]
    # La rueda A solo sube: su pantalla nunca baja (ni con estados atrasados)
    a_ctx = "dev.P.Encoder.A.0"
    a_vals = [m["payload"]["indicator"]["value"] for m in sent
              if m["event"] == "setFeedback" and m["context"] == a_ctx]
    # (C también sube el mismo canal, así que tampoco baja)
    assert all(b >= a for a, b in zip(a_vals, a_vals[1:])), a_vals
    # Y el plugin apenas gasta: menos de la mitad de un núcleo en plena locura
    assert cpu < busy * 0.5 + 0.2, (cpu, busy)


def test_plugin_survives_korvex_garbage(tmp_path):
    """KORVEX manda basura, una línea enorme o se cierra: el plugin no se cae
    y vuelve a conectar."""
    p = load_plugin()
    p.RECONNECT_MAX_S = 0.2
    k_path = str(tmp_path / "k.sock")
    conns = []

    async def scenario():
        async def korvex(reader, writer):
            try: await korvex_inner(reader, writer)
            except (ConnectionError, OSError): pass       # el plugin cuelga: es lo esperado

        async def korvex_inner(reader, writer):
            conns.append(1)
            await reader.readline()
            if len(conns) == 1:
                writer.write(b"state {no es json\nstate [1,2]\nstate {\"channels\": 5}\n")
                writer.write(b"state " + b"x" * (2 << 20) + b"\n")     # 2 MB: demasiado
                await writer.drain()
            else:
                writer.write(ipc.encode_state(ipc.deck_state(sample_state(), "x")))
                await writer.drain()
                await asyncio.sleep(5)
        ksrv = await asyncio.start_unix_server(korvex, k_path)
        events, sent, ready = asyncio.Queue(), [], asyncio.get_running_loop().create_future()
        wsrv = await _fake_opendeck(events, sent, ready)
        plugin = p.Plugin(await ready, "uuid", "registerPlugin", {}, korvex_abstract=None, korvex_path=k_path)
        run = asyncio.ensure_future(plugin.run())
        # OpenDeck también manda cosas raras
        for ev in ({"event": "dialRotate", "context": "nadie"}, {"event": "willAppear"},
                   {"event": "willAppear", "context": "k", "action": p.ACTION_CHANNEL,
                    "payload": {"settings": "no es un dict"}},
                   {"event": "dialRotate", "context": "k", "payload": {"ticks": "mucho"}},
                   {"event": "keyDown", "context": "k", "payload": None}):
            await events.put(ev)
        for _ in range(300):
            if plugin.state is not None: break
            await asyncio.sleep(0.01)
        ok = plugin.state is not None and not run.done()
        await events.put(None)
        await asyncio.wait_for(run, 3)
        wsrv.close(); ksrv.close()
        return ok

    assert asyncio.run(scenario()) is True
    assert len(conns) >= 2


def test_plugin_keys(tmp_path):
    """Teclas normales (Stream Deck sin ruedas): título + imagen con la barra,
    «subir un paso» al pulsar y una tecla de salida concreta."""
    p = load_plugin()
    k_path = str(tmp_path / "k.sock")
    snap = ipc.deck_state(sample_state(50), "x")
    got = []

    async def scenario():
        async def korvex(reader, writer):
            await reader.readline()
            writer.write(ipc.encode_state(snap)); await writer.drain()
            while True:
                line = await reader.readline()
                if not line: break
                got.append(line.decode()[7:].strip())
        ksrv = await asyncio.start_unix_server(korvex, k_path)
        events, sent, ready = asyncio.Queue(), [], asyncio.get_running_loop().create_future()
        wsrv = await _fake_opendeck(events, sent, ready)
        plugin = p.Plugin(await ready, "uuid", "registerPlugin", {"application": {"language": "es"}},
                          korvex_abstract=None, korvex_path=k_path)
        run = asyncio.ensure_future(plugin.run())
        for _ in range(200):
            if plugin.state is not None: break
            await asyncio.sleep(0.01)
        await events.put({"event": "willAppear", "action": p.ACTION_CHANNEL, "context": "k1",
                          "payload": {"controller": "Keypad", "settings":
                                      {"channel": "Gaming", "press": "up", "step": 5}}})
        await events.put({"event": "willAppear", "action": p.ACTION_COMMAND, "context": "k2",
                          "payload": {"controller": "Keypad", "settings":
                                      {"command": "output", "output": "alsa_out"}}})
        await asyncio.sleep(0.05)
        for _ in range(3):
            await events.put({"event": "keyDown", "action": p.ACTION_CHANNEL, "context": "k1",
                              "payload": {}})
        await events.put({"event": "keyDown", "action": p.ACTION_COMMAND, "context": "k2",
                          "payload": {}})
        await asyncio.sleep(0.3)
        await events.put(None)
        await asyncio.wait_for(run, 3)
        wsrv.close(); ksrv.close()
        return sent

    sent = asyncio.run(scenario())
    titles = [m["payload"]["title"] for m in sent if m["event"] == "setTitle" and m["context"] == "k1"]
    assert titles[0] == "Gaming\n50 %" and titles[-1] == "Gaming\n65 %"
    imgs = [m["payload"]["image"] for m in sent if m["event"] == "setImage" and m["context"] == "k1"]
    assert imgs and all(i.startswith("data:image/png;base64,") for i in imgs)
    out = [m["payload"]["title"] for m in sent if m["event"] == "setTitle" and m["context"] == "k2"]
    assert out == ["Scarlett 2i2"]
    assert got == ["set:korvex_ch_gaming:65", "output:alsa_out"]


def test_plugin_auto_update(tmp_path, isolated_home):
    import json as _json
    from korvex import opendeck
    from korvex.meta import APP_VERSION
    assert opendeck.auto_update() == []                  # no instalado: no se instala solo
    dest = opendeck.install_plugin()[0]
    assert opendeck.auto_update() == []                  # misma versión: nada
    m = os.path.join(dest, "manifest.json")
    data = _json.load(open(m)); data["Version"] = "1.0.0"; _json.dump(data, open(m, "w"))
    assert opendeck.auto_update() == [dest]              # antigua: se actualiza
    assert opendeck.installed_version() == APP_VERSION
    # Más nueva (actualizada desde la tienda de OpenDeck): no se pisa con la antigua
    for newer in ("99.0.0", "1.11.10" if APP_VERSION.startswith("1.11.") and
                  int(APP_VERSION.split(".")[2]) < 10 else "99.1.0"):
        data = _json.load(open(m)); data["Version"] = newer; _json.dump(data, open(m, "w"))
        assert opendeck.auto_update() == [] and opendeck.installed_version() == newer
    # Versión rara: se pone la buena
    data = _json.load(open(m)); data["Version"] = "beta"; _json.dump(data, open(m, "w"))
    assert opendeck.auto_update() == [dest]


def test_pages_only_update_when_visible(qapp):
    """Ventana oculta (bandeja) o minimizada: las páginas no se recalculan.
    Al mostrarla reciben el último estado una vez."""
    from korvex.ui.main_window import MainWindow
    calls = []

    class W:
        _on_state_for_pages = MainWindow._on_state_for_pages
        _refresh_pages = MainWindow._refresh_pages
        _dispatch_to_pages = MainWindow._dispatch_to_pages
        visible = False
        def _pages_visible(self): return self.visible
    w = W()
    w._latest_state, w._pages_stale = None, False
    def broken(st): raise RuntimeError("página rota")
    w._page_handlers = (lambda st: calls.append(("a", st)), broken,
                        lambda st: calls.append(("b", st)))
    for i in range(100): w._on_state_for_pages(i)
    assert calls == []                                   # oculta: coste cero
    w.visible = True; w._refresh_pages()
    assert calls == [("a", 99), ("b", 99)]               # el último, y la rota no corta
    w._refresh_pages()
    assert len(calls) == 2                               # sin estado nuevo: nada
    w._on_state_for_pages(100)
    assert calls[-2:] == [("a", 100), ("b", 100)]


# =============================================================================
# Ráfagas sin fin: ni se salta el límite ni se atasca el motor
# =============================================================================
def test_server_global_limit_many_connections(qapp, server):
    """Abrir una conexión nueva por cada ráfaga no se salta el límite: entre
    todas, como mucho la ráfaga global y su ritmo."""
    t0 = time.monotonic()
    blob = b"".join(b"action up:Gaming:1\n" for _ in range(200))
    for _ in range(40):                           # 40 x 200 = 8000 órdenes
        client(server.path, blob).close()
        qapp.processEvents()
    pump(qapp, lambda: False, timeout=0.5)
    took = time.monotonic() - t0
    got = len(server.calls["action"])
    assert got <= server.GLOBAL_BURST + server.GLOBAL_RATE * took + 5, (got, took)
    assert got >= 200                            # lo normal sí pasa


def test_window_caps_engine_queue(qapp):
    """Si el motor no da abasto, la ventana no le encola más de MAX_INFLIGHT
    órdenes: el resto se descarta y el volumen espera en el lote."""
    w = FakeWindow()
    done = []
    w.action_ack_requested = type("S", (), {"emit": staticmethod(lambda: done.append(1))})()
    for _ in range(500):
        w.handle_action("duck")
    assert len(w.sent) == w.MAX_INFLIGHT == w._inflight
    w.handle_action("up:Gaming:5"); w._flush_volume_batch()
    assert len(w.sent) == w.MAX_INFLIGHT              # el volumen espera…
    assert w._volume_batch.take() == [(("ch", "Gaming"), "up", 5)]   # …sin perderse
    w.handle_action("up:Gaming:5")
    for _ in range(w.MAX_INFLIGHT): w._on_action_done()   # el motor se pone al día
    w._flush_volume_batch()
    assert w.sent[-1] == ("ch", "up", "Gaming", 5) and w._inflight == 1


def test_worker_skips_queue_when_stopping(worker):
    """Al cerrar, lo que quede en cola no se ejecuta (stop llega enseguida)."""
    ran = []
    worker._mic_step = lambda *a, **k: ran.append("mic")
    worker._try_lock = lambda *a, **k: ran.append("lock") or False
    worker.stop_pending = True
    worker.global_action("mic:up")
    worker.channel_action("mute", "*")
    worker.toggle_mic_mute()
    assert ran == []
    worker.stop_pending = False
    worker.global_action("mic:up")
    assert ran == ["mic"]


def test_plugin_cleans_odd_state_and_settings():
    """Estado de KORVEX o ajustes de OpenDeck con tipos raros: se limpian y
    el pintado nunca revienta (antes una tecla rara cortaba la conexión con
    KORVEX en bucle y dejaba sin pintar a las demás)."""
    p = load_plugin()
    raw = {"channels": [{"id": "korvex_ch_g", "name": "Gaming", "volume": "x", "mute": "si"},
                        {"id": 5, "name": "Mal"}, "basura", None,
                        {"id": "korvex_ch_m", "name": 7}],
           "mic": {"volume": float("nan"), "mute": None},
           "second": "no es un dict", "outputs": [{"id": 1}, {"id": "a", "name": "A"}],
           "output_id": 3}
    st = p.clean_state(raw)
    assert [c["id"] for c in st["channels"]] == ["korvex_ch_g"]
    assert st["channels"][0]["volume"] == 0 and st["channels"][0]["mute"] is True
    assert st["mic"]["volume"] is None and st["second"] == {} and st["output_id"] == ""
    assert st["outputs"] == [{"id": "a", "name": "A"}]
    assert p.clean_state({"channels": "x", "mic": {}}) is None
    s = p.clean_settings({"channel": 1e300, "name": {}, "step": float("inf"), "command": ["x"]})
    assert s == {"step": float("inf")} and p.step_of(s) == 2
    for action in p.VOLUME_ACTIONS + (p.ACTION_COMMAND,):
        r = p.render(action, s, st, "es")
        if action in p.VOLUME_ACTIONS: p.Plugin.feedback(action, r)


def test_plugin_bad_context_does_not_break_others():
    """Si pintar una tecla falla, las demás se pintan igual."""
    p = load_plugin()
    sent = []

    class WS:
        async def send(self, m): sent.append(m)
    plugin = p.Plugin(1, "u", "registerPlugin", {}, korvex_abstract=None, korvex_path="/no")
    plugin.ws = WS()
    plugin.state = p.clean_state({"channels": [{"id": "korvex_ch_g", "name": "Gaming",
                                               "volume": 40, "mute": False}], "mic": {}})
    plugin.contexts = {"bad": {"action": p.ACTION_CHANNEL, "settings": {"channel": "korvex_ch_g"},
                               "encoder": True},
                       "good": {"action": p.ACTION_CHANNEL, "settings": {"channel": "korvex_ch_g"},
                                "encoder": False}}
    real = p.render
    p.render = lambda a, s, st, lang="es", _r=real: (_ for _ in ()).throw(RuntimeError("x")) \
        if s is plugin.contexts["bad"]["settings"] else _r(a, s, st, lang)
    try:
        asyncio.run(plugin.paint_all())
    finally:
        p.render = real
    assert {m["context"] for m in sent} == {"good"}
    assert plugin.contexts["bad"]["bad"] is True
