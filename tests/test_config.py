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
