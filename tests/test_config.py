import json
import time


def make(qapp, tmp_path, data=None, raw=None):
    from korvex.audio.worker import AudioWorker
    cfg = tmp_path / "cfg"
    cfg.mkdir(exist_ok=True)
    if data is not None:
        (cfg / "config.json").write_text(json.dumps(data), encoding="utf-8")
    if raw is not None:
        (cfg / "config.json").write_text(raw, encoding="utf-8")
    return AudioWorker(str(cfg)), cfg


def test_defaults(qapp, tmp_path):
    w, _ = make(qapp, tmp_path)
    assert w.config["channels"][0]["name"] == "System"
    assert w.config["volume_model"] == 2


def test_corrupt_config_is_backed_up(qapp, tmp_path):
    w, cfg = make(qapp, tmp_path, raw="{esto no es json")
    assert any(p.name.startswith("config.json.corrupt-") for p in cfg.iterdir())
    assert w.config["channels"][0]["name"] == "System"


def test_volumes_are_sanitized(qapp, tmp_path):
    w, _ = make(qapp, tmp_path, {"volume_model": 2,
                                 "channel_volumes": {"a": 150, "b": -3, "c": "x", "d": 40},
                                 "channel_mutes": {"a": 1}, "channels": [{"nombre": "mal"}, 5]})
    assert w._channel_volumes == {"a": 100, "b": 0, "d": 40}
    assert w._channel_mutes == {"a": True}
    assert [c["name"] for c in w.config["channels"]] == ["System"]


def test_app_volume_restore_expiry(qapp, tmp_path):
    old = int(time.time()) - 61 * 86400
    full = {"set": 20, "orig": 100, "set_mute": False, "orig_mute": False}
    w, _ = make(qapp, tmp_path, {"volume_model": 2, "app_volume_restore": {
        "viejo": dict(full, at=old), "sin_fecha": dict(full), "roto": {"set": 1}, "basura": 3}})
    pend = w.config["app_volume_restore"]
    assert set(pend) == {"sin_fecha"} and pend["sin_fecha"]["at"] > old


def test_legacy_volume_model(qapp, tmp_path):
    w, _ = make(qapp, tmp_path, {"channel_volumes": {"korvex_ch_a": 30}})
    assert w.config["legacy_channel_volumes"] == {"korvex_ch_a": {"vol": 30, "mute": False}}


def test_flush_is_atomic(qapp, tmp_path):
    w, cfg = make(qapp, tmp_path)
    w._channel_volumes["korvex_ch_x"] = 55
    w._save_config()
    w._flush_config()
    data = json.loads((cfg / "config.json").read_text(encoding="utf-8"))
    assert data["channel_volumes"]["korvex_ch_x"] == 55
    assert not (cfg / "config.json.tmp").exists()


def test_volume_cap(worker):
    worker.config["volume_cap"] = 5          # fuera de rango -> sin tope
    assert worker._volume_cap() == 0
    worker.config["volume_cap"] = 80
    assert worker._volume_cap() == 80


def test_channel_eq_settings(qapp, tmp_path):
    w, _ = make(qapp, tmp_path, {"volume_model": 2, "channels": [
        {"name": "Música", "sink_name": "korvex_ch_musica", "eq": [3, 0, 0],
         "eq_pro": [99, -99], "eq_mode": "raro"}]})
    sn = "korvex_ch_musica"
    # valores raros del JSON: saneados, y el modo desconocido = simple
    assert w._channel_eq_cfg(sn) == {"eq": [3.0, 0.0, 0.0],
                                     "eq_pro": [12.0, -12.0] + [0.0] * 8,
                                     "eq_mode": "simple"}
    assert w._channel_eq(sn) == [3.0, 0.0, 0.0]
    w._running = True                       # sin servidor: solo guarda la config
    w.set_channel_eq_settings(sn, {"eq_mode": "pro", "eq_pro": [1] * 10})
    assert w._channel_eq(sn) == [1.0] * 10
    w.set_channel_eq_settings(sn, {"eq_mode": "nada", "eq": [0, 2, 0]})
    c = w._channel_eq_cfg(sn)
    assert c["eq_mode"] == "pro" and c["eq"] == [0.0, 2.0, 0.0]   # cada modo guarda lo suyo
    w.set_channel_eq_settings(sn, {"eq_mode": "simple"})
    assert w._channel_eq(sn) == [0.0, 2.0, 0.0]
    w._running = False


def test_mic_eq_mode(qapp, tmp_path):
    w, _ = make(qapp, tmp_path, {"volume_model": 2, "mic": {
        "eq": [1, 2, 3], "eq_pro": [4] * 10, "eq_mode": "pro"}})
    m = w._mic_cfg()
    assert m["eq_mode"] == "pro" and m["eq_pro"] == [4.0] * 10 and m["eq"] == [1.0, 2.0, 3.0]
    w.config["mic"]["eq_mode"] = 5
    assert w._mic_cfg()["eq_mode"] == "simple"


def test_app_volume_restore_bad_date_does_not_crash(qapp, tmp_path):
    full = {"set": 20, "orig": 100, "set_mute": False, "orig_mute": False}
    w, _ = make(qapp, tmp_path, {"volume_model": 2, "app_volume_restore": {
        "a": dict(full, at="ayer"), "b": dict(full, at=[1])}})
    pend = w.config["app_volume_restore"]
    assert set(pend) == {"a", "b"} and all(isinstance(e["at"], int) for e in pend.values())


def test_config_with_wrong_types_still_starts(tmp_path, qapp):
    """config.json editado a mano con tipos raros: la app arranca igual
    (antes «"channel_volumes": 5» la dejaba sin arrancar)."""
    import json
    from korvex.audio.worker import AudioWorker
    bad_values = [None, 5, "x", [1, "a"], True, {"korvex_ch_system": "abc"},
                  {"korvex_ch_system": 1e308}]
    keys = ["channel_volumes", "channel_mutes", "channels", "assignments", "mic", "ducking",
            "second_output", "auto_assign", "volume_cap", "main_delay_ms", "app_volume_restore"]
    for i, (key, bad) in enumerate((k, b) for k in keys for b in bad_values):
        d = tmp_path / f"c{i}"; d.mkdir()
        (d / "config.json").write_text(json.dumps({key: bad}))
        w = AudioWorker(str(d))
        sn = "korvex_ch_system"
        w._mic_cfg(); w._duck_cfg(); w._second_cfg(); w._auto_assign_cfg()
        w._volume_cap(); w._main_delay(); w._channel_eq_cfg(sn); w._channel_order([sn])
        assert all(isinstance(v, int) for v in w._channel_volumes.values())
        w._save_config(); w._flush_config()
        json.loads((d / "config.json").read_text())
