"""Vúmetros en la pantalla de las ruedas de la Stream Deck: escala, lectores
que se arrancan aunque la ventana esté oculta, el canal de control
(«meters» / «peaks») y el plugin. También la salida por defecto «antigua»
que hacía que KORVEX la corrigiera 4 veces por segundo sin fin."""

import asyncio, json

from korvex.audio.worker_meters import deck_level
from tests.test_media import deck, make_plugin
from tests.test_streamdeck import client, load_plugin, pump, read_line


def test_deck_level_follows_the_volume_curve():
    gain = 1.8
    assert deck_level(0.0) == 0
    assert deck_level(0.0005 * gain) == 0                # ruido de fondo (< -60 dB)
    assert deck_level(1.0 * gain) == 100 and deck_level(5.0) == 100
    # Música a tope con el canal al 50 % (1/8 de amplitud): la barra llega al 50 %
    assert deck_level(0.125 * gain) == 50
    assert deck_level((0.25 ** 3) * gain) in (24, 26)
    assert all(v % 2 == 0 for v in (deck_level(x / 100) for x in range(200)))
    assert deck_level(-1) == 0


# ---------------- Motor: qué lectores van ----------------
class FakeReader:
    def __init__(self, sink, cache, lock, stream_index=None, device=None):
        self.started = self.stopped = False
        self.stream_index, self.device = stream_index, device

    def start(self): self.started = True

    def stop(self): self.stopped = True

    def is_alive(self): return self.started and not self.stopped


def test_worker_deck_meters_run_with_hidden_window(worker, monkeypatch):
    import korvex.audio.worker_meters as wm
    monkeypatch.setattr(wm, "PeakReader", FakeReader)
    monkeypatch.setattr(wm, "HAS_PAREC", True)
    w = worker
    w._running, w._reconnecting = True, False
    w._sink_exists = lambda sn: sn in ("korvex_ch_gaming", "korvex_ch_music")
    w.set_meter_mode("off")                              # ventana oculta
    assert w._peak_readers == {} and not w._meters_enabled
    w.set_deck_meters(["korvex_ch_gaming", "korvex_ch_music", "rm -rf", 5, None, "mic"])
    assert w._deck_meters == {"korvex_ch_gaming", "korvex_ch_music", "mic"}
    assert set(w._peak_readers) == {"korvex_ch_gaming", "korvex_ch_music"}
    assert w._meters_enabled
    # Ventana a la vista en otra pestaña: los de la Stream Deck siguen
    w.set_meter_mode("apps")
    assert set(w._peak_readers) == {"korvex_ch_gaming", "korvex_ch_music"}
    # La Stream Deck ya no los quiere y la ventana está en Aplicaciones: se paran
    gaming = w._peak_readers["korvex_ch_gaming"]
    w.set_deck_meters(["korvex_ch_music"])
    assert gaming.stopped and set(w._peak_readers) == {"korvex_ch_music"}
    # Mezclador a la vista: un canal que también quiere la Stream Deck no se duplica
    w.set_meter_mode("channels")
    w.set_deck_meters([])
    assert "korvex_ch_music" in w._peak_readers         # lo sigue usando el Mezclador
    w.set_meter_mode("off")
    assert w._peak_readers == {} and not w._meters_enabled
    # Una lista enorme no arranca cientos de lectores
    w.set_deck_meters([f"korvex_ch_{i}" for i in range(500)])
    assert len(w._deck_meters) == w.MAX_DECK_METERS


def test_worker_deck_peaks_only_when_they_change(worker):
    w = worker
    w._running, w._stopping, w._reconnecting = True, False, False
    w._deck_meters = {"korvex_ch_gaming", "korvex_ch_off"}
    w._channel_volumes = {"korvex_ch_gaming": 50, "korvex_ch_off": 80}
    w._channel_mutes = {"korvex_ch_off": True}
    w._meter_mode = "off"
    got, pages = [], []
    w.deck_peaks.connect(got.append); w.peaks_updated.connect(pages.append)
    w._peak_cache.update({"korvex_ch_gaming": 0.125 * 1.8, "korvex_ch_off": 0.9})
    for _ in range(6): w._emit_peaks()
    # ~15 por segundo (uno de cada 2 ticks) y solo si cambia; muteado = 0
    assert got == [{"korvex_ch_gaming": 50, "korvex_ch_off": 0}]
    assert pages == []                                   # ventana oculta: las páginas no
    w._peak_cache["korvex_ch_gaming"] = 0.0
    for _ in range(2): w._emit_peaks()
    assert got[-1] == {"korvex_ch_gaming": 0, "korvex_ch_off": 0}


# ---------------- Canal de control ----------------
def test_server_meters_subscription(qapp, tmp_path):
    from korvex.control_server import ControlServer
    srv = ControlServer(str(tmp_path / "k.sock"), lambda a: None, lambda: None, abstract=None)
    assert srv.listen()
    wanted = []
    srv.meters_wanted.connect(wanted.append)
    try:
        a = client(srv.path, b"meters korvex_ch_a,korvex_ch_b,korvex_ch_a\n"); a.setblocking(False)
        assert pump(qapp, lambda: wanted == [["korvex_ch_a", "korvex_ch_b"]])
        b = client(srv.path, b"meters korvex_ch_b,mic\n"); b.setblocking(False)
        assert pump(qapp, lambda: wanted[-1] == ["korvex_ch_a", "korvex_ch_b", "mic"])
        got = {"a": [], "b": []}

        def read(s, k):
            try: got[k].extend(json.loads(l[6:]) for l in read_line(s).split(b"\n") if l)
            except BlockingIOError: pass
            return got[k]
        srv.on_peaks({"korvex_ch_a": 40, "korvex_ch_b": 10, "mic": 70})
        assert pump(qapp, lambda: read(a, "a") and read(b, "b"))
        assert got["a"] == [{"korvex_ch_a": 40, "korvex_ch_b": 10}]
        assert got["b"] == [{"korvex_ch_b": 10, "mic": 70}]
        # Lo de b no cambia: a b no se le manda nada
        srv.on_peaks({"korvex_ch_a": 42, "korvex_ch_b": 10, "mic": 70})
        assert pump(qapp, lambda: len(read(a, "a")) == 2)
        pump(qapp, lambda: False, timeout=0.2); read(b, "b")
        assert len(got["b"]) == 1
        # Se va un cliente: ya no se leen sus canales
        a.close()
        assert pump(qapp, lambda: wanted[-1] == ["korvex_ch_b", "mic"])
        b.sendall(b"meters\n")
        assert pump(qapp, lambda: wanted[-1] == [])
        # Basura: una lista enorme se corta, nombres larguísimos se ignoran
        b.sendall(b"meters " + b",".join(b"korvex_ch_%d" % i for i in range(300)) + b"," +
                  b"x" * 300 + b"\n")
        assert pump(qapp, lambda: len(wanted[-1]) == srv.MAX_METERS)
        b.close()
        assert pump(qapp, lambda: wanted[-1] == [])
    finally:
        srv.close()


# ---------------- Plugin ----------------
def test_plugin_dial_meter():
    p = load_plugin()

    async def go():
        pl = make_plugin(p, deck())
        ctx = "dial"
        await pl.on_event({"event": "willAppear", "action": p.ACTION_CHANNEL, "context": ctx,
                           "payload": {"controller": "Encoder",
                                       "settings": {"channel": "korvex_ch_gaming"}}})
        ws = pl.ws.sent
        assert ws[0] == {"event": "setFeedbackLayout", "context": ctx,
                         "payload": {"layout": p.VU_LAYOUT}}
        fb = next(m["payload"] for m in ws if m["event"] == "setFeedback")
        assert fb["vu"] == {"value": 0} and fb["indicator"]["value"] == 50
        assert pl.kw.lines == ["meters korvex_ch_gaming"]
        # Llegan niveles: solo se repinta la barra del vúmetro, y solo si cambia
        ws.clear()
        for lvl in (40, 40, 44):
            pl.peaks = {"korvex_ch_gaming": lvl}
            await pl.paint_meters()
        assert ws == [{"event": "setFeedback", "context": ctx, "payload": {"vu": {"value": 40}}},
                      {"event": "setFeedback", "context": ctx, "payload": {"vu": {"value": 44}}}]
        # Niveles con basura: no rompen nada
        for odd in ({"korvex_ch_gaming": "mucho"}, {"korvex_ch_gaming": None}, {}):
            pl.peaks = odd; await pl.paint_meters()
        # Una tecla (no rueda) y el micro con el vúmetro quitado no piden nada
        await pl.on_event({"event": "willAppear", "action": p.ACTION_CHANNEL, "context": "key",
                           "payload": {"controller": "Keypad",
                                       "settings": {"channel": "korvex_ch_system"}}})
        await pl.on_event({"event": "willAppear", "action": p.ACTION_MIC, "context": "mic",
                           "payload": {"controller": "Encoder", "settings": {"meter": False}}})
        assert pl.kw.lines == ["meters korvex_ch_gaming"]
        assert {"event": "setFeedbackLayout", "context": "mic",
                "payload": {"layout": "$B1"}} in pl.ws.sent
        # Quitar el vúmetro de la rueda: vuelve al diseño de siempre y deja de pedirlo
        ws.clear()
        await pl.on_event({"event": "didReceiveSettings", "action": p.ACTION_CHANNEL,
                           "context": ctx, "payload": {"settings": {"channel": "korvex_ch_gaming",
                                                                    "meter": False}}})
        assert ws[0]["event"] == "setFeedbackLayout" and ws[0]["payload"]["layout"] == "$B1"
        assert "vu" not in next(m["payload"] for m in ws if m["event"] == "setFeedback")
        assert pl.kw.lines[-1] == "meters"
        # La rueda desaparece (cambio de perfil)
        await pl.on_event({"event": "didReceiveSettings", "action": p.ACTION_CHANNEL,
                           "context": ctx, "payload": {"settings": {"channel": "korvex_ch_gaming"}}})
        assert pl.kw.lines[-1] == "meters korvex_ch_gaming"
        await pl.on_event({"event": "willDisappear", "context": ctx, "payload": {}})
        assert pl.kw.lines[-1] == "meters"
        # KORVEX antiguo (protocolo 2): no se le piden vúmetros
        old = make_plugin(p, deck(v=2))
        await old.on_event({"event": "willAppear", "action": p.ACTION_CHANNEL, "context": ctx,
                            "payload": {"controller": "Encoder",
                                        "settings": {"channel": "korvex_ch_gaming"}}})
        assert old.kw.lines == []
    asyncio.run(go())


# ---------------- Salida por defecto «antigua» ----------------
def test_stale_default_sink_is_not_fixed_forever(worker, monkeypatch):
    w = worker
    sets = []
    w.pulse = type("P", (), {"default_set": lambda self, so: sets.append(so)})()
    w._get_sink_by_name = lambda name: "SYSTEM" if name == "korvex_ch_system" else None
    w._graph_ready_at = 0.0
    fresh = {"v": "korvex_ch_system"}
    calls = []
    monkeypatch.setattr(type(w), "_fresh_default_sink",
                        staticmethod(lambda: calls.append(1) or fresh["v"]))
    clock = {"t": 1000.0}
    import korvex.audio.worker_routing as wr
    monkeypatch.setattr(wr.time, "time", lambda: clock["t"])
    # De verdad está en la Scarlett: se corrige
    fresh["v"] = "alsa_scarlett"
    w._enforce_default_sink("alsa_scarlett")
    assert sets == ["SYSTEM"]
    # Ya está en System, pero esta conexión sigue diciendo Scarlett: no se insiste
    fresh["v"] = "korvex_ch_system"
    for _ in range(40):                                  # 10 s de sondeos
        clock["t"] += 0.25
        w._enforce_default_sink("alsa_scarlett")
    assert sets == ["SYSTEM"]
    assert len(calls) <= 7                              # como mucho una comprobación cada 2 s
    # WirePlumber la cambia de verdad a otra: se corrige al momento
    w._enforce_default_sink("bluez_cascos")
    assert sets == ["SYSTEM", "SYSTEM"]
    # Y si vuelve DE VERDAD a la que salía antigua, se nota en ≤ 2 s
    w._enforce_default_sink("korvex_ch_system")
    fresh["v"] = "alsa_scarlett"
    clock["t"] += 10
    w._enforce_default_sink("alsa_scarlett")
    assert sets[-1] == "SYSTEM" and len(sets) == 3
