"""Contramedidas si un filtro (EQ de canal, micro) se cae una y otra vez."""

import json
from types import SimpleNamespace

from korvex.audio.filters import FilterProcess

SN = "korvex_ch_juegos"


def make(qapp, tmp_path, data=None):
    from korvex.audio.worker import AudioWorker
    cfg = tmp_path / "cfg"; cfg.mkdir(exist_ok=True)
    base = {"volume_model": 2, "channels": [
        {"name": "System", "sink_name": "korvex_ch_system"},
        {"name": "Juegos", "sink_name": SN, "eq": [6, 0, 0]}]}
    base.update(data or {})
    (cfg / "config.json").write_text(json.dumps(base), encoding="utf-8")
    w = AudioWorker(str(cfg))
    notices = []
    w.notice.connect(notices.append)
    return w, notices


class DeadFx:
    """Un filtro que se cae nada más arrancar."""
    name = "juegos_master"

    def __init__(self, t): self.started_at = t; self.starts = 0
    def alive(self): return False
    def start(self): self.starts += 1; return True
    def stop(self): pass


def test_channel_eq_gives_up_after_three_quick_deaths(qapp, tmp_path):
    w, notices = make(qapp, tmp_path)
    synced = []
    w._sync_channel_links = lambda only=None: synced.append(only) or True
    key = f"lb:{SN}->master"
    fx = DeadFx(0.0); w._fx[key] = fx
    now = 10.0
    for _ in range(2):                      # 1.ª y 2.ª caída: se relanza
        w._watch_channel_fx(now)
        fx.started_at = now; now += 10.0
    assert fx.starts == 2 and SN not in w._fx_broken and not notices
    w._watch_channel_fx(now)                # 3.ª: el canal sigue sin EQ
    assert SN in w._fx_broken and key not in w._fx
    assert synced == [SN] and len(notices) == 1 and "Juegos" in notices[0]
    w._watch_channel_fx(now + 10)           # ya no se insiste ni se repite el aviso
    assert len(notices) == 1


def test_slow_death_does_not_count(qapp, tmp_path):
    w, _ = make(qapp, tmp_path)
    key = f"lb:{SN}->master"
    fx = DeadFx(0.0); w._fx[key] = fx
    for i in range(6):                       # se cae, pero tras funcionar un buen rato
        fx.started_at = i * 100.0
        w._watch_channel_fx(i * 100.0 + 60.0)
    assert SN not in w._fx_broken and fx.starts == 6


def test_touching_the_eq_retries_a_broken_channel(qapp, tmp_path):
    w, _ = make(qapp, tmp_path)
    w._running = True
    w.pulse = object()
    w._sync_channel_links = lambda only=None: True
    w._fx_broken.add(SN); w._fx_fails[f"lb:{SN}->master"] = 2
    w.set_channel_eq_settings(SN, {"eq": [3, 0, 0]})
    assert SN not in w._fx_broken and not w._fx_fails


class FakePulse:
    def __init__(self):
        self.sinks = [SimpleNamespace(name=n, index=i, description=d) for i, (n, d) in
                      enumerate([("korvex_master", "Master"), ("korvex_ch_system", "System"),
                                 (SN, "Juegos")])]
        self.loaded = []

    def sink_list(self): return self.sinks
    def module_load(self, name, args): self.loaded.append(args); return len(self.loaded)
    def module_unload(self, _mid): pass


def test_filter_that_cannot_start_falls_back_to_plain_link(qapp, tmp_path, monkeypatch):
    w, notices = make(qapp, tmp_path)
    w.pulse = FakePulse(); w._has_fx = True
    monkeypatch.setattr(FilterProcess, "start", lambda self: False)
    assert w._sync_channel_links(only=SN)
    assert SN in w._fx_broken and not w._fx
    assert any(a.startswith(f"source={SN}.monitor sink=korvex_master") for a in w.pulse.loaded)
    assert len(notices) == 1


def test_mic_drops_plugins_then_backs_off(qapp, tmp_path):
    w, notices = make(qapp, tmp_path)
    fx = DeadFx(0.0)
    w._mic_fx_died(fx, 1.0, True); w._mic_fx_died(fx, 2.0, True)
    assert not w._mic_safe and not notices
    w._mic_fx_died(fx, 3.0, True)                         # sin ruido, tono ni compresor
    assert w._mic_safe and len(notices) == 1 and w._mic_retry_at == 0.0
    for t in (4.0, 5.0, 6.0):                             # y aun así se cae
        w._mic_fx_died(fx, t, False)
    assert w._mic_retry_at == 66.0 and len(notices) == 2
    for t in (70.0, 71.0, 72.0):                          # sigue: sin más avisos
        w._mic_fx_died(fx, t, False)
    assert len(notices) == 2


def test_mic_without_plugins_backs_off_directly(qapp, tmp_path):
    w, notices = make(qapp, tmp_path)
    fx = DeadFx(0.0)
    for t in (1.0, 2.0, 3.0):
        w._mic_fx_died(fx, t, False)
    assert not w._mic_safe and w._mic_retry_at == 63.0 and len(notices) == 1


def test_changing_mic_effects_retries(qapp, tmp_path):
    w, _ = make(qapp, tmp_path)
    w._mic_safe = True; w._mic_retry_at = 99.0
    w._running = True
    w.pulse = SimpleNamespace(source_list=lambda: [])
    w._sync_mic = lambda *a: None
    w.set_mic({"noise_level": 4})
    assert not w._mic_safe and w._mic_retry_at == 0.0


def test_stale_filter_confs_are_removed(qapp, tmp_path):
    from korvex.audio.worker import AudioWorker
    d = tmp_path / "confs"; d.mkdir()
    (d / "borrado_master.conf").write_text("x"); (d / "otro.txt").write_text("x")
    orig = FilterProcess.conf_dir
    try:
        FilterProcess.conf_dir = staticmethod(lambda: str(d))
        AudioWorker._clean_filter_confs()
    finally:
        FilterProcess.conf_dir = orig
    assert [p.name for p in d.iterdir()] == ["otro.txt"]
