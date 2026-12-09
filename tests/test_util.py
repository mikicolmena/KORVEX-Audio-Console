from korvex.audio.util import (generate_sink_name, is_index_error, parse_module_args,
                               sanitize_channel_name, slugify)
from korvex.updater import version_tuple


def test_slugify_ascii():
    assert slugify("Música Épica") == "musica_epica"
    assert slugify("  Gaming!! ") == "gaming"
    assert slugify("ñandú-2") == "nandu_2"
    assert slugify("日本") == "canal"          # nada utilizable -> nombre por defecto
    assert len(slugify("x" * 100)) == 40


def test_sink_name():
    assert generate_sink_name("Música") == "korvex_ch_musica"


def test_sanitize_channel_name():
    assert sanitize_channel_name("Miki's  \"canal\"") == "Miki\u2019s \u201dcanal\u201d"
    assert sanitize_channel_name("a\\b") == "a/b"
    assert len(sanitize_channel_name("y" * 100)) == 60


def test_parse_module_args():
    args = parse_module_args('sink_name=korvex_ch_a sink_properties="device.description=\'A B\'" x=1')
    assert args["sink_name"] == "korvex_ch_a"
    assert args["x"] == "1"
    assert "A B" in args["sink_properties"]


def test_is_index_error():
    assert is_index_error(Exception("42"))
    assert is_index_error(Exception("No such entity"))
    assert not is_index_error(Exception("Connection refused"))


def test_version_tuple():
    assert version_tuple("1.5.10") > version_tuple("1.5.9")
    assert version_tuple("v2.0.0") > version_tuple("1.99.99")
    assert version_tuple("1.6.0-beta") == (1, 6, 0)
    assert version_tuple("") == (0,)


def test_log_once_forgets_oldest(monkeypatch):
    from korvex import log as klog
    printed = []
    monkeypatch.setattr(klog, "log", lambda tag, msg: printed.append(msg))
    monkeypatch.setattr(klog, "_logged_once", type(klog._logged_once)())
    monkeypatch.setattr(klog, "LOG_ONCE_MAX", 3)
    for m in ("a", "b", "a", "c", "a", "d"):      # «a» se repite: se recuerda
        klog.log_once("T", m)
    assert printed == ["a", "b", "c", "d"]        # sin repetir «a»
    klog.log_once("T", "a")                       # sigue recordado (era reciente)
    klog.log_once("T", "b")                       # el más antiguo: se olvidó
    assert printed == ["a", "b", "c", "d", "b"]
