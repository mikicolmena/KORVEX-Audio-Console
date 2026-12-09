"""Modo noche, compresor de voz, limitador de salida, «Comparar», atajos nuevos
y analizador de espectro."""

import json, math
from types import SimpleNamespace

import pytest

from korvex.audio import filters
from korvex.audio.filters import FilterProcess

SN = "korvex_ch_juegos"


@pytest.fixture
def dyn_ok(monkeypatch):
    """Como si swh-plugins estuviera instalado."""
    monkeypatch.setattr(filters, "dynamics_available", lambda: True)
    for mod in ("korvex.audio.worker_routing", "korvex.audio.worker_mic",
                "korvex.audio.worker_actions", "korvex.audio.worker"):
        monkeypatch.setattr(f"{mod}.dynamics_available", lambda: True, raising=False)


class FakePulse:
    def __init__(self):
        self.sinks = [SimpleNamespace(name=n, index=i, description=d, proplist={})
                      for i, (n, d) in enumerate([
                          ("korvex_master", "Master"), ("korvex_ch_system", "System"),
                          (SN, "Juegos"), ("alsa_cascos", "Cascos"), ("alsa_altavoces", "Altavoces")])]
        self.loaded, self.unloaded = [], []

    def sink_list(self): return self.sinks
    def module_load(self, name, args): self.loaded.append(args); return len(self.loaded)
    def module_unload(self, mid): self.unloaded.append(mid)
    def server_info(self): return SimpleNamespace(default_sink_name="korvex_ch_system",
                                                  default_source_name="")
    def source_list(self): return []


def make(qapp, tmp_path, extra=None):
    from korvex.audio.worker import AudioWorker
    cfg = tmp_path / "cfg"; cfg.mkdir(exist_ok=True)
    base = {"volume_model": 2, "channels": [
        {"name": "System", "sink_name": "korvex_ch_system"},
        {"name": "Juegos", "sink_name": SN, "eq": [6, 0, 0]}]}
    base.update(extra or {})
    (cfg / "config.json").write_text(json.dumps(base), encoding="utf-8")
    w = AudioWorker(str(cfg))
    w.pulse = FakePulse(); w._has_fx = True; w._running = True
    started = []
    return w, started


@pytest.fixture
def no_procs(monkeypatch):
    """FilterProcess.start sin lanzar nada (y apuntando qué se arrancó)."""
    started = []
    def fake_start(self):
        self.started_at = 0.0; started.append(self); self.proc = SimpleNamespace(poll=lambda: None)
        return True
    monkeypatch.setattr(FilterProcess, "start", fake_start)
    monkeypatch.setattr(FilterProcess, "stop", lambda self: setattr(self, "proc", None))
    monkeypatch.setattr(FilterProcess, "set_params", lambda self, eq, p, n=None: (
        setattr(self, "eq", filters.normalize_eq(eq)) or True))
    return started


def test_night_mode_adds_compressor_and_limiter(qapp, tmp_path, no_procs, dyn_ok):
    w, _ = make(qapp, tmp_path)
    w.config["channels"][1].update(eq=[0, 0, 0], night=True)   # sin EQ, solo modo noche
    assert w._sync_channel_links(only=SN)
    fx = w._fx[f"lb:{SN}->master"]
    assert fx.comp == "night" and fx.limiter and fx.eq == [0.0, 0.0, 0.0]
    w.config["channels"][1]["night"] = False                   # ni EQ ni modo noche: sin filtro
    w._sync_channel_links(only=SN)
    assert f"lb:{SN}->master" not in w._fx
    assert any(a.startswith(f"source={SN}.monitor sink=korvex_master") for a in w.pulse.loaded)


def test_compare_flattens_eq_live_without_saving(qapp, tmp_path, no_procs):
    w, _ = make(qapp, tmp_path)
    w._sync_channel_links(only=SN)
    fx = w._fx[f"lb:{SN}->master"]
    assert fx.eq == [6.0, 0.0, 0.0]
    w.set_eq_bypass(SN, True)
    assert w._fx[f"lb:{SN}->master"] is fx and fx.eq == [0.0, 0.0, 0.0]   # en directo
    assert w.config["channels"][1]["eq"] == [6, 0, 0]                      # lo guardado, intacto
    w.set_eq_bypass(SN, False)
    assert fx.eq == [6.0, 0.0, 0.0]


def test_output_limiter_replaces_the_plain_link(qapp, tmp_path, no_procs, dyn_ok):
    w, _ = make(qapp, tmp_path, {"limiter": True, "main_delay_ms": 120})
    assert w._set_output_link("main", "korvex_master", "alsa_cascos", 120)
    fx = w._fx["out:main"]
    assert fx.limiter and fx.delay_ms == 120 and fx.eq == []
    assert fx.playback["target.object"] == "alsa_cascos" and not w.pulse.loaded
    # mismo destino: no se reinicia
    assert w._set_output_link("main", "korvex_master", "alsa_cascos", 120)
    assert len(no_procs) == 1
    w.config["limiter"] = False
    assert w._set_output_link("main", "korvex_master", "alsa_cascos", 0)
    assert "out:main" not in w._fx
    assert any("sink=alsa_cascos" in a for a in w.pulse.loaded)


def test_limiter_that_cannot_start_falls_back(qapp, tmp_path, monkeypatch, dyn_ok):
    w, _ = make(qapp, tmp_path, {"limiter": True, "output_sink": "alsa_cascos"})
    monkeypatch.setattr(FilterProcess, "start", lambda self: False)
    notices = []; w.notice.connect(notices.append)
    w._update_output_routing()
    assert w._limiter_broken and len(notices) == 1 and "out:main" not in w._fx
    assert w._active_output == "alsa_cascos"
    assert any(a.startswith("source=korvex_master.monitor sink=alsa_cascos") for a in w.pulse.loaded)


def test_mic_voice_compressor(qapp, tmp_path, no_procs, dyn_ok):
    w, _ = make(qapp, tmp_path, {"mic": {"enabled": True, "source": "alsa_micro", "comp": True}})
    src = SimpleNamespace(name="alsa_micro", description="Micro", monitor_of_sink=0xFFFFFFFF)
    w._sync_mic([src], 100.0)
    assert w._fx["mic"].comp == "voice"
    w._mic_safe = True                         # si los plugins fallaban, sin compresor
    w._sync_mic([src], 200.0)
    assert w._fx["mic"].comp == ""


# ---------------- Atajos ----------------

def test_parse_new_actions():
    from korvex.actions import Action, GLOBAL_ACTIONS, parse_action
    assert parse_action("eq:Juegos") == Action("eq", "Juegos")
    assert parse_action("night:Mi canal") == Action("night", "Mi canal")
    for g in GLOBAL_ACTIONS:
        assert parse_action(g) == Action("global", g)
    assert parse_action("mic:mute") == Action("mic_mute")
    assert parse_action("mic:raro") is None and parse_action("eq:") is None


def test_channel_eq_and_night_shortcuts(qapp, tmp_path, no_procs, dyn_ok):
    w, _ = make(qapp, tmp_path)
    w._channel_volumes = {"korvex_ch_system": 100, SN: 100}
    got = []; w.action_feedback.connect(got.append)
    w.channel_action("eq", "juegos", -1)
    assert SN in w._eq_bypass and got[-1]["kind"] == "text" and "Juegos" in got[-1]["text"]
    w.channel_action("eq", "Juegos", -1)
    assert SN not in w._eq_bypass
    w.channel_action("night", "Juegos", -1)
    assert w.config["channels"][1]["night"] is True
    w.channel_action("eq", "System", -1)                     # sin EQ: solo lo dice
    assert "korvex_ch_system" not in w._eq_bypass


def test_global_shortcuts(qapp, tmp_path, no_procs, dyn_ok):
    w, _ = make(qapp, tmp_path)
    got = []; w.action_feedback.connect(got.append)
    calls = []
    w.set_limiter = lambda on: calls.append(("limiter", on))
    w.global_action("limiter")
    assert calls[-1] == ("limiter", True) and got[-1]["kind"] == "text"
    w.global_action("duck")                                  # sin configurar: solo avisa
    assert "Ajustes" in got[-1]["text"] or "Settings" in got[-1]["text"]
    w.global_action("mic:noise")                             # KORVEX Mic apagado
    assert "KORVEX Mic" in got[-1]["text"]
    # siguiente salida: de los cascos a los altavoces y vuelta
    w._active_output = "alsa_cascos"
    w._update_output_routing = lambda: setattr(w, "_active_output", w.config["output_sink"])
    w.global_action("output:next")
    assert w.config["output_sink"] == "alsa_altavoces" and "Altavoces" in got[-1]["text"]
    w.global_action("output:next")
    assert w.config["output_sink"] == "alsa_cascos"


def test_mic_volume_shortcut_on_korvex_mic(qapp, tmp_path, no_procs):
    w, _ = make(qapp, tmp_path, {"mic": {"enabled": True, "volume": 50}})
    mic = SimpleNamespace(name="korvex_mic", index=7, volume=None, mute=False)
    w.pulse.source_list = lambda: [mic]
    w.pulse.source_volume_set = lambda *a: None; w.pulse.source_mute = lambda *a: None
    got = []; w.action_feedback.connect(got.append)
    w.global_action("mic:up")
    assert w.config["mic"]["volume"] == 55 and got[-1]["percent"] == 55
    w.global_action("mic:down"); w.global_action("mic:down")
    assert w.config["mic"]["volume"] == 45


def test_osd_text_feedback():
    from korvex.ui.osd import feedback_text
    assert feedback_text({"kind": "text", "text": "Salida: Cascos", "icon": "audio-speakers"}) \
        == ("Salida: Cascos", None, "audio-speakers")
    assert feedback_text({"kind": "text", "text": "Micrófono", "percent": 40})[1] == 40


# ---------------- Analizador ----------------

def test_spectrum_finds_the_tone():
    np = pytest.importorskip("numpy")
    from korvex.audio.spectrum import FFT_SIZE, RATE, SpectrumReader, band_freqs
    r = SpectrumReader("x"); freqs = band_freqs()
    t = np.arange(FFT_SIZE) / RATE
    for f0, amp in ((1000, 1.0), (100, 0.1), (8000, 0.5)):
        db = r.analyze((amp * np.sin(2 * np.pi * f0 * t)).astype(np.float32))
        i = int(np.argmax(db))
        assert abs(math.log2(freqs[i] / f0)) < 0.1                  # en su sitio
        assert abs(float(db[i]) - 20 * math.log10(amp)) < 1.5       # y con su nivel
        assert float(db[0 if f0 > 500 else -1]) < -80                # el resto, en silencio


def test_meter_mode_eq_starts_the_analyzer(qapp, tmp_path, monkeypatch):
    import korvex.audio.worker_meters as wm
    w, _ = make(qapp, tmp_path)
    made = []

    class FakeReader:
        def __init__(self, dev): self.device = dev; self.started_at = 0.0; made.append(self)
        def start(self): pass
        def is_alive(self): return True
        def stop(self): self.stopped = True
        def bands(self): return [-50.0] * 96

    monkeypatch.setattr(wm, "SpectrumReader", FakeReader)
    monkeypatch.setattr(wm, "spectrum_available", lambda: True)
    w.set_meter_mode(f"eq:{SN}")
    assert made and made[-1].device == f"{SN}.monitor"
    got = []; w.spectrum_updated.connect(got.append)
    w._emit_peaks()
    assert got and len(got[-1]) == 96
    w.set_meter_mode("off")
    assert w._spectrum is None and getattr(made[0], "stopped", False)


# ---------------- Interfaz ----------------

def ui_state():
    from korvex.audio.models import AppState, ChannelInfo
    st = AppState(fx_supported=True, dynamics_supported=True)
    st.channels = {"korvex_ch_system": ChannelInfo("korvex_ch_system", "System", 0, is_system=True),
                   SN: ChannelInfo(SN, "Juegos", 1, eq=[6.0, 0.0, 0.0], night=True)}
    st.channel_order = ["korvex_ch_system", SN]
    st.mic = {"enabled": True, "comp": False}
    st.limiter = {"enabled": False}
    return st


def test_equalizer_compare_copy_and_night(qapp):
    from korvex.ui.pages.equalizer import MIC, EqualizerPage
    page = EqualizerPage()
    bypass, sent, mic = [], [], []
    page.eq_bypass_requested.connect(lambda k, on: bypass.append((k, on)))
    page.channel_eq_requested.connect(lambda sn, ch: sent.append((sn, ch)))
    page.mic_changed.connect(mic.append)
    page.on_state_updated(ui_state())
    page.select_track(SN)
    assert page.btn_compare.isEnabled() and page.chk_dyn.isChecked()
    assert "noche" in page.chk_dyn.text().lower() or "night" in page.chk_dyn.text().lower()
    page.btn_compare.setChecked(True)
    assert bypass[-1] == (SN, True)
    page.simple[1].slider.setValue(2)            # tocar el EQ termina la comparación
    assert bypass[-1] == (SN, False) and not page.btn_compare.isChecked()
    page.chk_dyn.setChecked(False)
    assert sent[-1] == (SN, {"night": False})
    page._copy_to(MIC)                           # copiar al micro
    assert mic[-1]["eq"][0] == 6.0 and mic[-1]["eq_mode"] == "simple"
    page.select_track("korvex_ch_system")        # sin EQ: comparar no hace falta
    assert not page.btn_compare.isEnabled()
    page.select_track(MIC)
    page.chk_dyn.setChecked(True)
    assert mic[-1] == {"comp": True}


def test_equalizer_analyzer_draws(qapp):
    from korvex.ui.pages.equalizer import EqualizerPage
    page = EqualizerPage(); page.resize(900, 700)
    page.on_state_updated(ui_state()); page.select_track(SN)
    keys = []
    page.analyzer_changed.connect(lambda: keys.append(page.spectrum_key()))
    page.chk_analyzer.setChecked(True)
    if page.chk_analyzer.isVisible() or page.chk_analyzer.isChecked():
        assert keys and keys[-1] == SN
    page.curve.set_spectrum([-40.0] * 96)
    page.curve.grab()                             # pinta sin errores
    page.chk_analyzer.setChecked(False)
    assert page.spectrum_key() == ""


def test_output_page_limiter(qapp):
    from korvex.ui.pages.output import OutputPage
    page = OutputPage(None)
    got = []; page.limiter_requested.connect(got.append)
    st = ui_state()
    page.on_state_updated(st)
    assert page.chk_limiter.isEnabled() and not page.chk_limiter.isChecked()
    page.chk_limiter.setChecked(True)
    assert got == [True]
    st.limiter = {"enabled": True, "failed": True}
    page.on_state_updated(st)
    assert page.lbl_limiter_warn.text()
