import json
import os

import pytest

from korvex import backup
from korvex.prefs import _ui_prefs_path, load_ui_prefs, save_ui_prefs


def write_config(data):
    os.makedirs(backup.config_dir(), exist_ok=True)
    with open(os.path.join(backup.config_dir(), "config.json"), "w") as f:
        json.dump(data, f)


def test_roundtrip(tmp_path):
    write_config({"channels": [{"name": "System"}, {"name": "Gaming"}],
                  "assignments": {"steam:1": "Gaming"}})
    p = load_ui_prefs(); p["tray_icon"] = True; p["last_update_check"] = 123.0; save_ui_prefs(p)
    out = str(tmp_path / "copia.json")
    backup.export_backup(out)
    data = backup.read_backup(out)
    assert "last_update_check" not in data["ui"]           # es de este equipo
    assert "Gaming" in backup.describe(data)
    # Se cambia todo y se importa la copia
    write_config({"channels": [{"name": "System"}], "assignments": {}})
    p["tray_icon"] = False; save_ui_prefs(p)
    backup.apply_backup(data)
    cfg = json.load(open(os.path.join(backup.config_dir(), "config.json")))
    assert cfg["assignments"] == {"steam:1": "Gaming"}
    assert load_ui_prefs()["tray_icon"] is True
    assert load_ui_prefs()["last_update_check"] == 123.0   # se conserva el de este equipo
    assert os.path.isfile(os.path.join(backup.config_dir(), "config.json.before-import"))
    assert os.path.isfile(_ui_prefs_path() + ".before-import")


@pytest.mark.parametrize("content,msg", [
    ("no es json", "no es JSON"),
    ('{"format": "otra-cosa"}', "no es una copia"),
    ('{"format": "korvex-backup", "format_version": 99, "config": {}, "ui": {}}', "más nueva"),
    ('{"format": "korvex-backup", "format_version": 1, "config": [], "ui": {}}', "incompleta"),
])
def test_invalid_files(tmp_path, content, msg):
    p = tmp_path / "x.json"; p.write_text(content)
    with pytest.raises(ValueError, match=msg):
        backup.read_backup(str(p))


def test_unknown_ui_keys_are_ignored(tmp_path):
    data = {"format": "korvex-backup", "format_version": 1,
            "config": {"channels": []}, "ui": {"tray_icon": True, "malicioso": 1}}
    backup.apply_backup(data)
    raw = json.load(open(_ui_prefs_path()))
    assert "malicioso" not in raw and raw["tray_icon"] is True


def test_read_backup_rejects_odd_values(tmp_path):
    """Copias editadas o dañadas: mensaje para el usuario, nunca una excepción rara."""
    import json
    import pytest
    from korvex import backup
    base = {"format": "korvex-backup", "config": {}, "ui": {}}
    for version in ([1], "x", {"a": 1}):
        p = tmp_path / "b.json"; p.write_text(json.dumps(dict(base, format_version=version)))
        with pytest.raises(ValueError):
            backup.read_backup(str(p))
    p = tmp_path / "c.json"
    p.write_text(json.dumps(dict(base, config={"channels": [{"name": 5}, "x", None, {"name": "Ok"}],
                                               "assignments": ["no", "es", "dict"]})))
    text = backup.describe(backup.read_backup(str(p)))
    assert "Ok" in text and "0" in text
