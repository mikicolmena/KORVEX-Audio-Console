"""La interfaz se construye y digiere estados sin errores (sin mostrarse)."""
from korvex.audio.models import AppState, ChannelInfo, ProcessInfo


def sample_state():
    st = AppState()
    st.channels = {
        "korvex_ch_system": ChannelInfo("korvex_ch_system", "System", 1, 80, is_system=True),
        "korvex_ch_musica": ChannelInfo("korvex_ch_musica", "Música", 2, 50, mute=True,
                                        eq=[3.0, 0.0, 0.0]),
    }
    st.channel_order = ["korvex_ch_system", "korvex_ch_musica"]
    st.system_channel_sink_name = "korvex_ch_system"
    st.processes = [ProcessInfo(7, "Firefox", "firefox", "firefox", "korvex_ch_musica",
                                app_key="firefox", stream_count=2),
                    ProcessInfo(9, "Raro", "raro", "", "fake_speakers", app_key="raro")]
    st.physical_sinks = [{"name": "fake_speakers", "description": "Altavoces", "rank": (1, 0)},
                         {"name": "fake_bt", "description": "Auriculares", "rank": (1, 0)}]
    st.current_output_sink = st.preferred_output_sink = "fake_speakers"
    st.second_output = {"enabled": True, "sink": "fake_bt", "desc": "Auriculares",
                        "volume": 70, "delay_ms": 200, "active": True}
    st.delay_supported = st.fx_supported = True
    st.sources = [{"name": "mic1", "description": "Micro"}]
    st.mic = {"enabled": True, "source": "mic1", "volume": 90, "mute": False,
              "eq": [5, -2, 3], "pitch": 0, "monitor": False, "active": True}
    st.ducking = {"enabled": True, "trigger": "korvex_ch_musica",
                  "targets": ["korvex_ch_system"], "level": 30}
    return st


def test_pages_accept_state(worker):
    from korvex.ui.pages.apps import AppsPage
    from korvex.ui.pages.channels import ChannelsPage
    from korvex.ui.pages.mic import MicPage
    from korvex.ui.pages.output import OutputPage
    from korvex.ui.pages.settings import SettingsPage
    st = sample_state()
    ch, apps, out = ChannelsPage(worker), AppsPage(worker), OutputPage(worker)
    mic, settings = MicPage(), SettingsPage(False, 0, False)
    for _ in range(2):                       # dos veces: alta y actualización
        for page in (ch, apps, out, mic, settings):
            page.on_state_updated(st)
    assert list(ch.strips) == st.channel_order
    assert ch.strips["korvex_ch_musica"].btn_mute.isChecked()
    assert apps.table.rowCount() == 2
    combo = apps.table.combos["firefox"]
    assert [combo.itemData(i) for i in range(combo.count())] == st.channel_order
    # app fuera del mezclador: primera opción informativa
    assert apps.table.combos["raro"].itemData(0) == ""
    ch.on_peaks_updated({"korvex_ch_system": 0.5})
    # canal borrado: su tira desaparece
    del st.channels["korvex_ch_musica"]; st.channel_order = ["korvex_ch_system"]
    ch.on_state_updated(st)
    assert list(ch.strips) == ["korvex_ch_system"]


def test_splash_and_logo(qapp):
    from korvex.ui.branding import app_icon, outlined_logo
    from korvex.ui.splash import SplashScreen
    assert not app_icon().isNull()
    pm = outlined_logo(100)
    img = pm.toImage()
    assert img.width() == 100
    # el borde es blanco y el centro de la K, negro
    colors = {img.pixelColor(x, y).name() for x in range(100) for y in range(100)
              if img.pixelColor(x, y).alpha() == 255}
    assert "#ffffff" in colors and "#000000" in colors
    done = []
    s = SplashScreen(400, 300)
    s.when_done(lambda: done.append(1))
    s.finish()                    # sin mostrar: se cierra al momento
    assert done == [1]
