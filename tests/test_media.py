"""Botones de música (reproducir / pausar, siguiente, anterior): a qué
reproductor va cada orden, el plugin de OpenDeck, el estado que llega a la
Stream Deck y, si hay dbus-run-session, reproductores MPRIS de verdad en un
bus propio (sin tocar la música del equipo)."""

import asyncio, json, os, pathlib, shutil, subprocess, sys

import pytest

from korvex import ipc
from korvex.actions import Action, parse_action
from korvex.media import plan, summary
from tests.test_streamdeck import client, load_plugin, pump, read_line, sample_state

ROOT = pathlib.Path(__file__).resolve().parent.parent
A, B, C = "org.mpris.MediaPlayer2.a", "org.mpris.MediaPlayer2.b", "org.mpris.MediaPlayer2.c"


def test_parse_media_actions():
    assert parse_action("media:playpause") == Action("media", "playpause")
    assert parse_action("media:next") == Action("media", "next")
    assert parse_action("media:previous") == Action("media", "previous")
    for bad in ("media:", "media:stop", "media:next:2", "media"):
        assert parse_action(bad) is None, bad


def test_plan_picks_the_right_player():
    # Nada suena: reproducir el último que sonó; si no, el primero en pausa
    assert plan([(A, "Stopped"), (B, "Paused")], None, "playpause") == [(B, "Play")]
    assert plan([(A, "Paused"), (B, "Paused")], B, "playpause") == [(B, "Play")]
    assert plan([(A, "Stopped")], None, "playpause") == [(A, "Play")]
    # Algo suena: se pausa todo lo que suena (navegador + su integración de Plasma)
    assert plan([(A, "Playing"), (B, "Paused"), (C, "Playing")], None, "playpause") == \
        [(A, "Pause"), (C, "Pause")]
    # Siguiente / anterior: al que suena; si son varios, al último que empezó
    assert plan([(A, "Playing"), (B, "Playing")], B, "next") == [(B, "Next")]
    assert plan([(A, "Playing"), (B, "Paused")], B, "next") == [(A, "Next")]
    assert plan([(A, "Paused"), (B, "Paused")], B, "previous") == [(B, "Previous")]
    # Sin reproductores, o con el último ya cerrado
    assert plan([], A, "playpause") == [] and plan([], None, "next") == []
    assert plan([(B, "Paused")], A, "next") == [(B, "Next")]
    assert plan([(A, "Playing")], None, "stop") == []
    assert summary([(A, "Paused"), (B, "Playing")]) == {"playing": True, "players": 2}
    assert summary([]) == {"playing": False, "players": 0}


def test_window_sends_media_to_media_control(qapp):
    from korvex.ui.main_window import MainWindow
    calls = []
    fake = type("W", (), {"_flush_volume_batch": lambda self: None,
                          "media": type("M", (), {"command": lambda self, op: calls.append(op)})()})()
    for spec in ("media:playpause", "media:next", "media:previous", "media:nope"):
        MainWindow.handle_action(fake, spec)
    assert calls == ["playpause", "next", "previous"]


# ---------------- Servidor: la música va en el estado ----------------
@pytest.fixture
def server(qapp, tmp_path):
    from korvex.control_server import ControlServer
    acts = []
    srv = ControlServer(str(tmp_path / "k.sock"), acts.append, lambda: None, abstract=None)
    assert srv.listen()
    srv.acts = acts
    yield srv
    srv.close()


def test_server_pushes_media_changes(qapp, server):
    server.MIN_PUSH_INTERVAL = 0.0
    started = []
    server.subscribed.connect(lambda: started.append(1))
    server.on_state_updated(sample_state())
    s = client(server.path, b"subscribe\n"); s.setblocking(False)
    lines = []

    def got(n):
        try: lines.extend(l for l in read_line(s).split(b"\n") if l)
        except BlockingIOError: pass
        return len(lines) >= n
    assert pump(qapp, lambda: got(1))
    first = json.loads(lines[0][6:])
    assert first["v"] == ipc.PROTOCOL_VERSION >= 3
    assert first["media"] == {"playing": False, "players": 0} and started == [1]
    server.set_media({"playing": True, "players": 2})        # sin AppState nuevo
    assert pump(qapp, lambda: got(2))
    snap = json.loads(lines[1][6:])
    assert snap["media"] == {"playing": True, "players": 2}
    assert snap["channels"] == first["channels"]              # lo demás, igual
    server.set_media({"playing": True, "players": 2})        # igual: no se manda
    pump(qapp, lambda: got(3), timeout=0.3)
    assert len(lines) == 2
    s.close()


def test_server_media_before_any_state(qapp, server):
    """La música cambia antes del primer sondeo del motor: no se manda nada a medias."""
    server.set_media({"playing": True, "players": 1})
    s = client(server.path, b"state\n"); s.setblocking(False)
    out = []

    def got():
        try: out.append(read_line(s))
        except BlockingIOError: pass
        return bool(out)
    assert pump(qapp, got)
    assert out[0] == b"state null\n"
    s.close()


# ---------------- Plugin ----------------
class FakeWS:
    def __init__(self): self.sent = []

    async def send(self, obj): self.sent.append(obj)


class FakeWriter:
    def __init__(self): self.lines = []

    def write(self, data): self.lines.append(data.decode().strip())

    async def drain(self): pass


def deck(v=3, playing=False, players=1):
    snap = ipc.deck_state(sample_state(), "x")
    snap["v"] = v
    snap["media"] = {"playing": playing, "players": players}
    return snap


def make_plugin(p, state):
    pl = p.Plugin(1, "u", "registerPlugin", {}, ws_factory=lambda: None, korvex_path="/x",
                  korvex_abstract=None)
    pl.ws, pl.kw = FakeWS(), FakeWriter()
    pl.state = p.clean_state(state) if state is not None else None
    return pl


def test_plugin_media_render_and_clean_state():
    p = load_plugin()
    st = p.clean_state(deck(playing=True, players=2))
    assert st["media"] == {"playing": True, "players": 2}
    assert p.render(p.ACTION_PLAYPAUSE, {}, st)["state"] == 1
    assert p.render(p.ACTION_PLAYPAUSE, {}, p.clean_state(deck()))["state"] == 0
    assert p.render(p.ACTION_NEXT, {}, st)["state"] == 0
    assert p.render(p.ACTION_PLAYPAUSE, {}, None)["state"] == 0          # KORVEX cerrado
    # KORVEX antiguo (sin «media») o con basura
    for odd in (None, 5, "x", [], {"playing": "sí", "players": "muchos"}):
        snap = deck(); snap["media"] = odd
        if odd is None: del snap["media"]
        clean = p.clean_state(snap)
        assert isinstance(clean["media"], dict)
        p.render(p.ACTION_PLAYPAUSE, {}, clean)


def test_plugin_media_press():
    p = load_plugin()

    async def go():
        pl = make_plugin(p, deck(players=1))
        for action in (p.ACTION_PLAYPAUSE, p.ACTION_NEXT, p.ACTION_PREVIOUS):
            await pl.on_event({"event": "willAppear", "action": action, "context": action,
                               "payload": {"controller": "Keypad", "settings": {}}})
        ws = pl.ws.sent
        # Las de música no tocan el título ni la imagen (quedan las tuyas)
        assert {m["event"] for m in ws} == {"setState"}
        ws.clear()
        await pl.on_event({"event": "keyDown", "action": p.ACTION_PLAYPAUSE,
                           "context": p.ACTION_PLAYPAUSE, "payload": {}})
        await asyncio.sleep(0.06)                  # repintado (≤30/s)
        assert pl.kw.lines == ["action media:playpause"]
        # Se ve al momento como «sonando» aunque KORVEX aún no lo diga
        assert {"event": "setState", "context": p.ACTION_PLAYPAUSE,
                "payload": {"state": 1}} in ws
        await pl.on_event({"event": "keyDown", "action": p.ACTION_NEXT,
                           "context": p.ACTION_NEXT, "payload": {}})
        await pl.on_event({"event": "keyDown", "action": p.ACTION_PREVIOUS,
                           "context": p.ACTION_PREVIOUS, "payload": {}})
        assert pl.kw.lines[1:] == ["action media:next", "action media:previous"]
        # KORVEX confirma que suena: sigue en «pausa» (state 1)
        pl.state = p.clean_state(deck(playing=True)); pl.settle()
        assert p.render(p.ACTION_PLAYPAUSE, {}, pl.view())["state"] == 1
        for t in pl._timers.values(): t.cancel()

        # Sin reproductores, KORVEX cerrado o antiguo: aviso en la tecla, nada a KORVEX
        for state, kw in ((deck(players=0), True), (deck(), False), (deck(v=2), True)):
            pl = make_plugin(p, state)
            if not kw: pl.kw = None
            await pl.on_event({"event": "willAppear", "action": p.ACTION_NEXT, "context": "k",
                               "payload": {"settings": {}}})
            await pl.on_event({"event": "keyDown", "action": p.ACTION_NEXT, "context": "k",
                               "payload": {}})
            assert {"event": "showAlert", "context": "k"} in pl.ws.sent
            assert not kw or pl.kw.lines == []
        pl = make_plugin(p, None); pl.kw = None
        await pl.on_event({"event": "willAppear", "action": p.ACTION_PLAYPAUSE, "context": "k",
                           "payload": {"settings": {}}})
        await pl.on_event({"event": "keyDown", "action": p.ACTION_PLAYPAUSE, "context": "k",
                           "payload": {}})
        assert {"event": "showAlert", "context": "k"} in pl.ws.sent
    asyncio.run(go())


def test_plugin_media_hammering():
    """Machacar las teclas de música: cada pulsación es una orden y nada se rompe."""
    p = load_plugin()

    async def go():
        pl = make_plugin(p, deck())
        await pl.on_event({"event": "willAppear", "action": p.ACTION_PLAYPAUSE, "context": "k",
                           "payload": {"settings": {}}})
        for _ in range(500):
            await pl.on_event({"event": "keyDown", "action": p.ACTION_PLAYPAUSE, "context": "k",
                               "payload": {}})
        await asyncio.sleep(0.05)
        assert pl.kw.lines.count("action media:playpause") == 500
        # 500 pulsaciones (par): se queda como estaba
        assert p.render(p.ACTION_PLAYPAUSE, {}, pl.view())["state"] == 0
        for t in pl._timers.values(): t.cancel()
    asyncio.run(go())


def test_manifest_has_media_actions():
    m = json.loads((ROOT / "opendeck" / "com.korvex.audioconsole.sdPlugin" / "manifest.json")
                   .read_text(encoding="utf-8"))
    by = {a["UUID"]: a for a in m["Actions"]}
    p = load_plugin()
    for uuid in (p.ACTION_PLAYPAUSE, p.ACTION_NEXT, p.ACTION_PREVIOUS):   # «Sonando», aparte
        assert by[uuid]["Controllers"] == ["Keypad"] and by[uuid]["SupportedInMultiActions"]
    assert len(by[p.ACTION_PLAYPAUSE]["States"]) == 2


# ---------------- D-Bus de verdad (bus propio) ----------------
@pytest.mark.skipif(not shutil.which("dbus-run-session"), reason="sin dbus-run-session")
def test_real_mpris_players(tmp_path):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", HOME=str(tmp_path))
    env.pop("DBUS_SESSION_BUS_ADDRESS", None)
    r = subprocess.run(["dbus-run-session", "--", sys.executable,
                        str(ROOT / "tests" / "media_dbus_scenario.py")],
                       capture_output=True, text=True, timeout=90, env=env)
    line = next((l for l in r.stdout.splitlines() if l.startswith("RESULT ")), None)
    assert line, (r.stdout, r.stderr)
    out = json.loads(line[7:])
    assert all(out["steps"].values()), out
    # Un reproductor colgado no congela la ventana ni el cierre
    assert out["burst"]["worst_gui_stall_ms"] < 100, out
    assert out["paced"] == {"accepted": 20, "next_calls": 20}, out
    assert out["stop_ms"] < 1500, out
