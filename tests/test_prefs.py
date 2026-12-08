import json
import os

from korvex.prefs import UI_DEFAULTS, _ui_prefs_path, load_ui_prefs, save_ui_prefs


def test_defaults_when_missing():
    assert load_ui_prefs() == UI_DEFAULTS


def test_roundtrip_and_types():
    p = load_ui_prefs()
    p["tray_on_close"] = True
    save_ui_prefs(p)
    assert load_ui_prefs()["tray_on_close"] is True
    with open(_ui_prefs_path(), "w") as f:
        json.dump({"last_update_check": "12", "check_updates": 0, "desconocida": 1}, f)
    p = load_ui_prefs()
    assert p["last_update_check"] == 12.0 and p["check_updates"] is False
    assert "desconocida" not in p


def test_all_optional_features_off_by_default():
    """Lo opcional viene desactivado de fábrica (atajos, bandeja…)."""
    assert UI_DEFAULTS["shortcuts_enabled"] is False
    assert UI_DEFAULTS["tray_on_close"] is False
    assert UI_DEFAULTS["start_minimized"] is False
    assert UI_DEFAULTS["tray_icon"] is False
    assert UI_DEFAULTS["osd_enabled"] is False


def test_prefs_path_in_home(isolated_home):
    assert _ui_prefs_path().startswith(str(isolated_home))
    assert os.path.basename(_ui_prefs_path()) == "ui.json"
