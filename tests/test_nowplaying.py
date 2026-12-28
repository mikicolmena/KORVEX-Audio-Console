"""Tecla «Sonando»: qué reproductor se enseña, de dónde sale la portada, la
imagen de la tecla, el protocolo («nowplaying») y el plugin de OpenDeck."""

import asyncio, base64, json, os, shutil, subprocess, sys

import pytest

from korvex import ipc
from korvex import nowplaying as np
from tests.test_media import ROOT, deck, make_plugin
from tests.test_streamdeck import client, load_plugin, pump, read_line, sample_state

A, B, C = "org.mpris.MediaPlayer2.a", "org.mpris.MediaPlayer2.b", "org.mpris.MediaPlayer2.c"
ART = {"mpris:artUrl": "file:///tmp/x.jpg"}


def test_pick_prefers_playing_with_artwork():
    assert np.pick([], None) is None
    # Firefox: su reproductor (sin portada) y el de Plasma (con ella), los dos sonando
    assert np.pick([(A, "Playing", {}), (B, "Playing", ART)], A) == B
    assert np.pick([(A, "Playing", ART), (B, "Playing", ART)], B) == B   # el último que empezó
    assert np.pick([(A, "Playing", {}), (B, "Playing", {})], B) == B
    assert np.pick([(A, "Paused", ART), (B, "Playing", {})], None) == B  # lo que suena gana
    # Nada suena: el último que sonó, si no el primero en pausa
    assert np.pick([(A, "Stopped", {}), (B, "Paused", {})], None) == B
    assert np.pick([(A, "Paused", {}), (B, "Paused", {})], A) == A
    assert np.pick([(A, "Stopped", {})], C) == A


def test_art_sources(tmp_path):
    assert np.art_url({"mpris:artUrl": " https://i.scdn.co/x "}) == "https://i.scdn.co/x"
    for bad in ({}, None, {"mpris:artUrl": 5}, {"mpris:artUrl": "javascript:x"},
                {"mpris:artUrl": "/tmp/a.jpg"}, {"mpris:artUrl": "ftp://x"}):
        assert np.art_url(bad) == "", bad
    raw = b"\x89PNG fake"
    assert np.read_local_art("data:image/png;base64," + base64.b64encode(raw).decode()) == raw
    assert np.read_local_art("data:text/html;base64,PGI+") is None
    assert np.read_local_art("data:image/png;base64,@@@") is None
    f = tmp_path / "carátula 1.jpg"; f.write_bytes(b"jpeg")
    assert np.read_local_art("file://" + str(f).replace(" ", "%20")) == b"jpeg"
    assert np.read_local_art("file:///no/existe.jpg") is None
    assert np.read_local_art("file://" + str(tmp_path)) is None          # una carpeta
    (tmp_path / "vacio.jpg").write_bytes(b"")
    assert np.read_local_art("file://" + str(tmp_path / "vacio.jpg")) is None
    assert np.read_local_art("https://x/y.jpg") is None                 # eso va por red
    assert np.track({"xesam:title": "T", "xesam:artist": ["A", "", "B"]}) == \
        {"title": "T", "artist": "A, B"}
    assert np.track(None) == {"title": "", "artist": ""}
    assert len(np.track({"xesam:title": "x" * 5000})["title"]) == 200


def test_desktop_icon(tmp_path, monkeypatch):
    apps = tmp_path / "applications"; apps.mkdir()
    (apps / "org.example.Player.desktop").write_text(
        "[Desktop Entry]\nName=P\nIcon=org.example.Player\n", encoding="utf-8")
    (apps / "roto.desktop").write_bytes(b"\xff\xfe basura")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setattr(np, "_ICONS", {})
    assert np.desktop_icon("org.example.Player") == "org.example.Player"
    assert np.desktop_icon("roto") == ""
    assert np.desktop_icon("../../etc/passwd") == "" and np.desktop_icon("") == ""


def _jpeg(w, h):
    from PyQt6.QtCore import QBuffer, QByteArray, QIODevice
    from PyQt6.QtGui import QColor, QImage
    img = QImage(w, h, QImage.Format.Format_RGB32); img.fill(QColor("#3070C0"))
    ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "JPEG"); return bytes(ba)


def _decode(uri):
    from PyQt6.QtGui import QImage
    assert uri.startswith("data:image/png;base64,")
    img = QImage(); assert img.loadFromData(base64.b64decode(uri.split(",", 1)[1]))
    return img


def test_key_images(qapp, tmp_path):
    imgs = np.key_images(_jpeg(500, 750))                  # póster: alto
    assert set(imgs) == {"image", "image_paused"}
    play, paused = _decode(imgs["image"]), _decode(imgs["image_paused"])
    assert play.width() == play.height() == np.KEY_PX
    # Sonando: la portada; en pausa: más oscura
    assert play.pixelColor(10, 10).blue() > 150
    assert paused.pixelColor(10, 10).blue() < play.pixelColor(10, 10).blue()
    assert len(imgs["image"]) < 512 << 10                 # cabe en lo que acepta el plugin
    # Sin portada: el icono de la aplicación (ruta del .desktop)
    from PyQt6.QtGui import QColor, QImage
    icon = QImage(64, 64, QImage.Format.Format_ARGB32); icon.fill(QColor("#E54D4D"))
    path = tmp_path / "app.png"; icon.save(str(path))
    only = _decode(np.key_images(None, str(path))["image"])
    assert only.pixelColor(72, 72).red() > 200
    # Ni portada ni icono, o una portada que no es una imagen
    assert np.key_images(None, "", "") is None
    assert np.key_images(b"no es una imagen", "", "") is None


def test_media_control_draws_on_the_gui_thread(qapp):
    from korvex.media import MediaControl
    mc, out = MediaControl(), []
    mc.nowplaying.connect(out.append)
    mc._on_now({"player": "Jellyfin", "title": "45 años", "artist": "", "entry": "",
                "icon": "", "art": _jpeg(100, 100)})
    mc._on_now(None)
    mc._on_now({"player": "X", "title": "", "artist": "", "entry": "", "icon": "", "art": None})
    assert out[0]["id"] == 1 and out[0]["title"] == "45 años" and out[0]["image"]
    assert out[1] is None
    assert out[2]["id"] == 2 and out[2]["image"] == ""     # sin nada que enseñar: el icono del plugin


# ---------------- Servidor ----------------
@pytest.fixture
def server(qapp, tmp_path):
    from korvex.control_server import ControlServer
    srv = ControlServer(str(tmp_path / "k.sock"), lambda a: None, lambda: None, abstract=None)
    assert srv.listen()
    yield srv
    srv.close()


def _reader(s):
    lines = []

    def got(n):
        try:
            data = read_line(s)
            while data:
                lines.extend(l for l in data.split(b"\n") if l)
                try: data = read_line(s)
                except BlockingIOError: data = b""
        except BlockingIOError: pass
        return len(lines) >= n
    return lines, got


def test_server_nowplaying(qapp, server):
    server.MIN_PUSH_INTERVAL = 0.0
    wanted = []
    server.nowplaying_wanted.connect(wanted.append)
    server.on_state_updated(sample_state())
    deck_sock = client(server.path, b"subscribe\nnowplaying on\n"); deck_sock.setblocking(False)
    other = client(server.path, b"subscribe\n"); other.setblocking(False)
    lines, got = _reader(deck_sock)
    olines, ogot = _reader(other)
    assert pump(qapp, lambda: got(2))
    assert json.loads(lines[0][6:])["v"] == ipc.PROTOCOL_VERSION >= 4
    assert lines[1] == b"nowplaying null" and wanted == [True]
    info = {"id": 1, "title": "T", "artist": "", "player": "P",
            "image": "data:image/png;base64,AAAA", "image_paused": "data:image/png;base64,BBBB"}
    server.set_nowplaying(info)
    assert pump(qapp, lambda: got(3))
    assert json.loads(lines[2][11:]) == info
    server.set_nowplaying(dict(info))                      # lo mismo: no se repite
    server.set_nowplaying(None)
    assert pump(qapp, lambda: got(4))
    assert lines[3] == b"nowplaying null" and len(lines) == 4
    pump(qapp, lambda: ogot(5), timeout=0.3)
    assert all(not l.startswith(b"nowplaying") for l in olines)   # quien no lo pidió, nada
    # Pedirlo otra vez manda lo de ahora; «off» y cerrar dejan de pedirlo
    server.set_nowplaying(info)
    deck_sock.sendall(b"nowplaying off\n")
    assert pump(qapp, lambda: wanted == [True, False])
    deck_sock.sendall(b"nowplaying on\n")
    assert pump(qapp, lambda: wanted == [True, False, True])
    deck_sock.close()
    assert pump(qapp, lambda: wanted == [True, False, True, False])
    other.close()


# ---------------- Plugin ----------------
def now_line(p, playing="PLAY", paused="PAUSE"):
    return {"id": 1, "title": "T", "artist": "A", "player": "P",
            "image": "data:image/png;base64," + playing, "image_paused": "data:image/png;base64," + paused}


def test_plugin_clean_now():
    p = load_plugin()
    assert p.clean_now(None) is None and p.clean_now([1]) is None
    c = p.clean_now({"image": "data:image/svg+xml;base64,PHN2Zz4=", "image_paused": 5,
                     "title": ["x"]})
    assert c["image"] == "" and c["image_paused"] == "" and c["title"] == ""
    big = {"image": "data:image/png;base64," + "A" * (p.MAX_NOW_IMAGE + 1)}
    assert p.clean_now(big)["image"] == ""


def _images(ws, ctx="k"):
    return [m["payload"]["image"] for m in ws if m["event"] == "setImage" and m["context"] == ctx]


def test_plugin_nowplaying_key():
    p = load_plugin()

    async def go():
        pl = make_plugin(p, deck(v=4, playing=True))
        await pl.on_event({"event": "willAppear", "action": p.ACTION_NOWPLAYING, "context": "k",
                           "payload": {"controller": "Keypad", "settings": {}}})
        assert pl.kw.lines == ["nowplaying on"]
        assert _images(pl.ws.sent) == [""]                 # aún nada: el icono de siempre
        pl.now = p.clean_now(now_line(p)); await pl.paint_all()
        assert _images(pl.ws.sent)[-1].endswith("PLAY")
        await pl.paint_all()                               # sin cambios: no se repinta
        assert len(_images(pl.ws.sent)) == 2
        # Pulsar: reproducir / pausar y se ve en pausa al momento
        await pl.on_event({"event": "keyDown", "action": p.ACTION_NOWPLAYING, "context": "k",
                           "payload": {}})
        await asyncio.sleep(0.06)
        assert pl.kw.lines[-1] == "action media:playpause"
        assert _images(pl.ws.sent)[-1].endswith("PAUSE")
        for t in pl._timers.values(): t.cancel()
        # Una segunda tecla no vuelve a pedirlo; quitar las dos, sí («off»)
        await pl.on_event({"event": "willAppear", "action": p.ACTION_NOWPLAYING, "context": "k2",
                           "payload": {"settings": {}}})
        assert pl.kw.lines.count("nowplaying on") == 1
        assert _images(pl.ws.sent, "k2")[-1].endswith("PAUSE")
        for ctx in ("k", "k2"):
            await pl.on_event({"event": "willDisappear", "action": p.ACTION_NOWPLAYING,
                               "context": ctx, "payload": {}})
        assert pl.kw.lines[-1] == "nowplaying off"

        # KORVEX 1.11.6 (protocolo 3): no se le pide; la tecla sigue siendo reproducir / pausar
        pl = make_plugin(p, deck(v=3))
        await pl.on_event({"event": "willAppear", "action": p.ACTION_NOWPLAYING, "context": "k",
                           "payload": {"settings": {}}})
        await pl.on_event({"event": "keyDown", "action": p.ACTION_NOWPLAYING, "context": "k",
                           "payload": {}})
        assert pl.kw.lines == ["action media:playpause"]
        for t in pl._timers.values(): t.cancel()
        # KORVEX cerrado: el icono de siempre aunque se supiera la portada
        pl = make_plugin(p, None); pl.kw = None
        pl.now = p.clean_now(now_line(p))
        await pl.on_event({"event": "willAppear", "action": p.ACTION_NOWPLAYING, "context": "k",
                           "payload": {"settings": {}}})
        assert _images(pl.ws.sent) == [""]
    asyncio.run(go())


def test_manifest_has_nowplaying():
    m = json.loads((ROOT / "opendeck" / "com.korvex.audioconsole.sdPlugin" / "manifest.json")
                   .read_text(encoding="utf-8"))
    by = {a["UUID"]: a for a in m["Actions"]}
    p = load_plugin()
    a = by[p.ACTION_NOWPLAYING]
    assert a["Controllers"] == ["Keypad"] and len(a["States"]) == 1
    icons = ROOT / "opendeck" / "com.korvex.audioconsole.sdPlugin"
    for name in (a["Icon"], a["States"][0]["Image"]):
        assert (icons / (name + ".png")).is_file() and (icons / (name + "@2x.png")).is_file()


# ---------------- D-Bus de verdad (bus propio) ----------------
@pytest.mark.skipif(not shutil.which("dbus-run-session"), reason="sin dbus-run-session")
def test_real_mpris_nowplaying(tmp_path):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", HOME=str(tmp_path))
    env.pop("DBUS_SESSION_BUS_ADDRESS", None)
    r = subprocess.run(["dbus-run-session", "--", sys.executable,
                        str(ROOT / "tests" / "nowplaying_dbus_scenario.py"), str(tmp_path)],
                       capture_output=True, text=True, timeout=90, env=env)
    line = next((l for l in r.stdout.splitlines() if l.startswith("RESULT ")), None)
    assert line, (r.stdout, r.stderr)
    out = json.loads(line[7:])
    assert all(out["steps"].values()), out
