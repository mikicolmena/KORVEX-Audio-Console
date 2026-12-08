from types import SimpleNamespace

from korvex.apps.icons import DesktopIconIndex
from korvex.apps.identity import (is_generic_binary, pick_principal_stream, pretty_app_name,
                                  windows_to_unix_path)


def test_pretty_app_name():
    assert pretty_app_name("org.videolan.vlc") == "Vlc"
    assert pretty_app_name("google-chrome") == "Google Chrome"
    assert pretty_app_name("", "") == "Desconocido"


def test_generic_binaries():
    assert is_generic_binary("wine64-preloader")
    assert is_generic_binary("python3.12")
    assert not is_generic_binary("firefox")


def test_windows_to_unix_path():
    assert windows_to_unix_path("Z:\\home\\u\\Game\\game.exe") == "/home/u/Game/game.exe"
    assert windows_to_unix_path("C:\\Games\\x.exe", "/pfx") == "/pfx/drive_c/Games/x.exe"
    assert windows_to_unix_path("C:\\Games\\x.exe") == ""
    assert windows_to_unix_path("relativo") == ""


def test_pick_principal_stream():
    s = lambda i, corked: SimpleNamespace(index=i, corked=corked)
    # el que suena gana al pausado; a igualdad, el de índice más bajo
    assert pick_principal_stream([(s(1, True), "a"), (s(5, False), "a")])[0].index == 5
    assert pick_principal_stream([(s(7, False), "a"), (s(3, False), "a")])[0].index == 3
    # dentro de un canal antes que fuera del mezclador
    assert pick_principal_stream([(s(1, False), "unknown"), (s(9, False), "a")])[0].index == 9


def test_exec_names():
    names = DesktopIconIndex._exec_names("flatpak run --command=discord com.discordapp.Discord %U")
    assert "com.discordapp.Discord" in names and "discord" in names
    assert DesktopIconIndex._exec_names("env FOO=1 /usr/bin/spotify %U") == ["spotify"]
    wine = DesktopIconIndex._exec_names('env WINEPREFIX="/p" wine C:\\\\x\\\\Battle.net.exe')
    assert "Battle.net.exe" in wine and "Battle.net" in wine


def test_icon_norm():
    assert DesktopIconIndex.norm("Battle.net Launcher") == "battlenetlauncher"


def test_icon_index_rebuilds_in_background(monkeypatch):
    import threading, time
    idx = DesktopIconIndex()
    calls = []
    gate = threading.Event()
    def scan():
        calls.append(threading.current_thread().name)
        if len(calls) > 1: gate.wait(2)
        return {"foo": "foo-icon"}, {}, []
    monkeypatch.setattr(idx, "_scan", scan)
    assert idx.icon_value_for("foo") == "foo-icon"      # primera vez: al momento
    idx._file_cache["perdido"] = ""
    idx._built_at -= 301
    assert idx.icon_value_for("foo") == "foo-icon"      # no espera a la relectura
    assert idx._rebuilding
    gate.set()
    for _ in range(100):
        if not idx._rebuilding: break
        time.sleep(0.01)
    assert calls[1] == "DesktopIconIndex" and idx._file_cache == {}
