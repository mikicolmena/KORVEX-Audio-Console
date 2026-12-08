from korvex.actions import Action, parse_action


def test_parse_valid():
    assert parse_action("show") == Action("show")
    assert parse_action(" mic:mute ") == Action("mic_mute")
    assert parse_action("mute:Gaming") == Action("mute", "Gaming")
    assert parse_action("mute:*") == Action("mute", "*")
    assert parse_action("up:Mi Canal") == Action("up", "Mi Canal")
    assert parse_action("set:Gaming:50") == Action("set", "Gaming", 50)
    assert parse_action("set:Canal:raro:30") == Action("set", "Canal:raro", 30)
    assert parse_action("set:Gaming:150") == Action("set", "Gaming", 100)


def test_parse_invalid():
    for bad in ("", "mute", "mute:", "boom:x", "set:Gaming", "set:Gaming:alto", "set::5"):
        assert parse_action(bad) is None, bad



def test_channel_action_feedback(worker):
    worker._channel_volumes = {"korvex_ch_system": 80, "korvex_ch_gaming": 50}
    worker._channel_mutes = {"korvex_ch_system": False, "korvex_ch_gaming": False}
    worker.config["channels"].append({"name": "Gaming", "sink_name": "korvex_ch_gaming"})
    worker.set_volume = lambda sn, v: worker._channel_volumes.__setitem__(sn, max(0, min(100, v)))
    worker.toggle_mute = lambda sn: worker._channel_mutes.__setitem__(sn, not worker._channel_mutes[sn])
    got = []
    worker.action_feedback.connect(got.append)
    worker.channel_action("up", "gaming", -1)          # por nombre, sin mayúsculas
    assert got[-1] == {"kind": "channel", "name": "Gaming", "volume": 55, "mute": False}
    worker.channel_action("set", "Gaming", 20)
    assert got[-1]["volume"] == 20
    worker.channel_action("set", "Gaming", -1)         # set sin valor: no hace nada
    assert len(got) == 2
    worker.channel_action("mute", "*", -1)
    assert got[-1] == {"kind": "all", "mute": True}
    assert all(worker._channel_mutes.values())
    worker.channel_action("mute", "noexiste", -1)
    assert len(got) == 3


def test_restart_command(monkeypatch):
    import sys
    import korvex.app as app
    monkeypatch.setattr(app, "is_installed_package", lambda: False)
    monkeypatch.setattr(sys, "argv", ["/src/korvexaudioconsole.py", "--minimized", "-x"])
    exe, argv = app._restart_command()
    assert exe == sys.executable and argv == [sys.executable, "/src/korvexaudioconsole.py", "-x"]
    monkeypatch.setattr(sys, "argv", ["/src/korvex/__main__.py"])
    assert app._restart_command()[1] == [sys.executable, "-m", "korvex"]
    monkeypatch.setattr(app, "is_installed_package", lambda: True)
    assert app._restart_command() == ("/usr/bin/korvex-audio-console", ["korvex-audio-console"])
