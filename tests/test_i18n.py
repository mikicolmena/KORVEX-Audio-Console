import re
import string

import pytest

from korvex import i18n
from korvex.locale.en import EN
from tests.i18n_keys import translatable_strings

KEYS = translatable_strings()


def fields(text: str) -> set:
    return {f for _, f, _, _ in string.Formatter().parse(text) if f}


@pytest.fixture
def english():
    i18n.set_language("en")
    yield
    i18n.set_language("es")


def test_every_text_is_translated():
    missing = {k: v[0] for k, v in KEYS.items() if k not in EN}
    assert not missing, "Faltan en korvex/locale/en.py:\n" + "\n".join(
        f"  {where}: {text!r}" for text, where in missing.items())


def test_no_leftover_translations():
    extra = [k for k in EN if k not in KEYS]
    assert not extra, f"Sobran en korvex/locale/en.py (ya no se usan): {extra}"


@pytest.mark.parametrize("key", sorted(EN))
def test_same_placeholders(key):
    assert fields(key) == fields(EN[key]), key
    # Las etiquetas HTML también tienen que estar
    assert re.findall(r"</?\w+>", key) == re.findall(r"</?\w+>", EN[key]), key


def test_tr(english):
    assert i18n.tr("Canal borrado") == "Channel deleted"
    assert i18n.tr("{name}: silenciado", name="Gaming") == "Gaming: muted"
    assert i18n.tr("texto sin traducir") == "texto sin traducir"
    i18n.set_language("es")
    assert i18n.tr("{name}: silenciado", name="Gaming") == "Gaming: silenciado"


@pytest.mark.parametrize("env,lang", [
    ({"LANG": "es_ES.UTF-8"}, "es"), ({"LANG": "es_MX.UTF-8"}, "es"),
    ({"LANG": "en_US.UTF-8"}, "en"), ({"LANG": "de_DE.UTF-8"}, "en"),
    ({"LANGUAGE": "es:en", "LANG": "en_US.UTF-8"}, "es"), ({}, "en"),
])
def test_system_language(monkeypatch, env, lang):
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        monkeypatch.delenv(var, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    assert i18n.system_language() == lang
    assert i18n.resolve("auto") == lang
    assert i18n.resolve("es") == "es" and i18n.resolve("en") == "en"


SPANISH = re.compile(r"[áéíóúñ¿¡]|\b(el|los|las|del|para|canal|canales|ajustes|volumen|"
                     r"salida|micrófono|activar|silenciar)\b", re.I)


def visible_texts(widget):
    from PyQt6.QtWidgets import QAbstractButton, QComboBox, QLabel
    out = []
    for w in [widget] + widget.findChildren(object):
        if isinstance(w, (QLabel, QAbstractButton)) and w.text():
            out.append(re.sub(r"<[^>]+>", "", w.text()))
        if isinstance(w, QComboBox):
            out += [w.itemText(i) for i in range(w.count())]
    return out


def test_whole_ui_in_english(english, worker):
    """Construye todas las páginas en inglés: ningún texto visible en español
    (salvo nombres propios: canales, dispositivos y el selector de idioma)."""
    from tests.test_ui import sample_state
    from korvex.ui.pages.apps import AppsPage
    from korvex.ui.pages.channels import ChannelsPage
    from korvex.ui.pages.equalizer import EqualizerPage
    from korvex.ui.pages.mic import MicPage
    from korvex.ui.pages.output import OutputPage
    from korvex.ui.pages.settings import SettingsPage
    st = sample_state()
    pages = [ChannelsPage(worker), AppsPage(worker), OutputPage(worker), MicPage(),
             SettingsPage(True, 0, True), EqualizerPage()]
    allowed = {"Música", "Español", "Idioma · Language", "Micro", "Altavoces", "Auriculares"}
    bad = []
    for p in pages:
        p.on_state_updated(st)
        for text in visible_texts(p):
            if text in allowed or not SPANISH.search(text):
                continue
            bad.append(text)
    assert not bad, f"Textos en español con la app en inglés: {bad}"
