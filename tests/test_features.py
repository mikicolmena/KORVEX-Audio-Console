"""Asignación automática de juegos, aviso en pantalla y bandeja."""
from korvex.apps.identity import AppIdentity
from korvex.ui.osd import feedback_text


RAW = {"korvex_ch_system": {"description": "System"},
       "korvex_ch_gaming": {"description": "Gaming"}}


def test_auto_assign_off_by_default(worker):
    assert worker._auto_assign(AppIdentity("steam:1", "Juego", "x"), RAW) is None


def test_auto_assign_games_only(worker):
    worker.config["auto_assign"] = {"enabled": True, "channel": "Gaming"}
    assert worker._auto_assign(AppIdentity("steam:1", "Juego", "x"), RAW) == "Gaming"
    assert worker.config["assignments"]["steam:1"] == "Gaming"      # queda recordado
    assert worker._auto_assign(AppIdentity("lutris:abc", "J", "x"), RAW) == "Gaming"
    assert worker._auto_assign(AppIdentity("firefox", "Firefox", "firefox"), RAW) is None
    assert worker._auto_assign(AppIdentity("app:Algo", "Algo", "wine"), RAW) is None
    worker.config["auto_assign"]["channel"] = "Borrado"
    assert worker._auto_assign(AppIdentity("epic:z", "J", "x"), RAW) is None


def test_feedback_text():
    assert feedback_text({"kind": "channel", "name": "Gaming", "volume": 45, "mute": False}) \
        == ("Gaming", 45, "audio-volume-medium")
    assert feedback_text({"kind": "channel", "name": "Gaming", "volume": 45, "mute": True})[:2] \
        == ("Gaming: silenciado", None)
    assert feedback_text({"kind": "mic", "mute": True})[0] == "Micrófono silenciado"
    assert feedback_text({"kind": "all", "mute": False})[0] == "Sonido activado"


def test_own_osd(qapp):
    from korvex.ui.osd import _OwnOsd
    o = _OwnOsd()
    o.show_info("Gaming", 40)
    assert o.isVisible() and "40" in o.label.text()
    o.hide()


def test_tray_menu(qapp):
    from tests.test_ui import sample_state
    from korvex.ui.branding import app_icon
    from korvex.ui.tray import TrayController
    t = TrayController(app_icon())
    st = sample_state()
    t.update_state(st)                 # sin icono visible: solo se guarda
    if not TrayController.available():
        return                         # (entorno sin bandeja: no hay más que probar)
    t.set_enabled(True)
    texts = [a.text() for a in t._menu.actions() if a.text()]
    assert "System" in texts and "Música" in texts and "Salir" in texts
    musica = next(a for a in t._menu.actions() if a.text() == "Música")
    assert musica.isCheckable() and not musica.isChecked()        # muteado
    got = []
    t.action_requested.connect(got.append)
    musica.trigger()
    assert got == ["mute:korvex_ch_musica"]
    t.set_enabled(False)


def test_noise_reduction_off_by_default(worker):
    cfg = worker._mic_cfg()
    assert cfg["noise_enabled"] is False and cfg["noise_level"] == 5
    worker.config["mic"] = {"noise_enabled": True, "noise_level": 50}
    assert worker._mic_cfg()["noise_level"] == 10


def test_mic_page_noise_controls(qapp):
    from tests.test_ui import sample_state
    from korvex.ui.pages.mic import MicPage
    st = sample_state()
    page = MicPage()
    st.noise_supported = False
    page.on_state_updated(st)
    assert not page.chk_noise.isEnabled() and not page.lbl_noise.isHidden()
    st.noise_supported = True
    st.mic["noise_enabled"] = True; st.mic["noise_level"] = 7
    page.on_state_updated(st)
    assert page.chk_noise.isChecked() and page.noise_level.value() == 7
    assert page.lbl_noise.isHidden()
