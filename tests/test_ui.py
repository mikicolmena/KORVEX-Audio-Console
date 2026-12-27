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


def test_equalizer_page(qapp):
    from korvex.ui.pages.equalizer import MIC, EqualizerPage
    st = sample_state()
    st.channels["korvex_ch_musica"].eq_pro = [2.0] * 10
    page = EqualizerPage()
    sent, mic = [], []
    page.channel_eq_requested.connect(lambda sn, ch: sent.append((sn, ch)))
    page.mic_changed.connect(mic.append)
    page.on_state_updated(st)
    keys = [page.track.itemData(i) for i in range(page.track.count())]
    assert keys == ["korvex_ch_system", "korvex_ch_musica", MIC]
    page.select_track("korvex_ch_musica")
    assert page.stack.currentIndex() == 0 and page.simple[0].value() == 3
    # pasar a profesional: guarda el modo; las 10 bandas que ya tenía se respetan
    page.btn_pro.click()
    assert sent[-1] == ("korvex_ch_musica", {"eq_mode": "pro"})
    assert page.stack.currentIndex() == 1 and [b.value() for b in page.bands] == [2] * 10
    page.bands[0].slider.setValue(-4)
    assert sent[-1][1]["eq_pro"][0] == -4.0
    page._on_preset(0)                                   # «Plano»
    assert sent[-1][1] == {"eq_pro": [0.0] * 10}
    # el micro va por su propia señal; primera vez en profesional: parte del simple
    page.select_track(MIC)
    page.btn_pro.click()
    assert mic[-1]["eq_mode"] == "pro" and len(mic[-1]["eq_pro"]) == 10
    assert not all(g == 0 for g in mic[-1]["eq_pro"])
    # una pista que aún no existe se abre cuando llega
    page.select_track("korvex_ch_nuevo")
    st.channels["korvex_ch_nuevo"] = ChannelInfo("korvex_ch_nuevo", "Nuevo", 3)
    st.channel_order.append("korvex_ch_nuevo")
    page._last_user = 0
    page.on_state_updated(st)
    assert page._current == "korvex_ch_nuevo"
    # sin PipeWire: mandos desactivados
    st.fx_supported = False
    page.on_state_updated(st)
    assert not page.stack.isEnabled() and page.lbl_status.text()


def test_equalizer_status_messages(qapp):
    from korvex.ui.pages.equalizer import MIC, EqualizerPage
    st = sample_state()
    st.mic = dict(st.mic or {}, enabled=False)
    st.channels["korvex_ch_musica"].eq_failed = True
    page = EqualizerPage()
    page.on_state_updated(st)
    # el micro se puede ajustar aunque KORVEX Mic esté apagado
    assert MIC in [page.track.itemData(i) for i in range(page.track.count())]
    page.select_track(MIC)
    assert "KORVEX Mic" in page.lbl_status.text() and not page.lbl_status.isHidden()
    page.select_track("korvex_ch_musica")
    assert "⚠️" in page.lbl_status.text()
    page.select_track("korvex_ch_system")
    assert page.lbl_status.text() == "" and page.lbl_status.isHidden()


def test_channels_reorder_with_keyboard(worker):
    """Sin ratón: Alt+← / Alt+→ mueve el canal (System sigue el primero)."""
    from korvex.ui.pages.channels import ChannelsPage
    st = sample_state()
    st.channels["korvex_ch_juegos"] = ChannelInfo("korvex_ch_juegos", "Juegos", 3, 60)
    st.channel_order = ["korvex_ch_system", "korvex_ch_musica", "korvex_ch_juegos"]
    ch = ChannelsPage(worker); ch.on_state_updated(st)
    sent = []; ch.reorder_requested.connect(sent.append)
    ch.strips["korvex_ch_juegos"].move_requested.emit("korvex_ch_juegos", -1)
    assert sent == [["korvex_ch_system", "korvex_ch_juegos", "korvex_ch_musica"]]
    ch.on_state_updated(st)                   # el worker aún no lo ha confirmado
    assert ch._layout_order() == sent[0]
    ch.strips["korvex_ch_juegos"].move_requested.emit("korvex_ch_juegos", -1)
    assert len(sent) == 1                     # no pasa por delante de System
    assert ch.strips["korvex_ch_system"].fader.accessibleDescription() == ""
    assert "Alt" in ch.strips["korvex_ch_juegos"].fader.accessibleDescription()


def test_no_bare_transparent_stylesheets():
    """Una hoja «background: transparent;» sin selector se hereda a la lista
    de los desplegables (una ventana aparte) y salía blanca e ilegible: los
    contenedores usan style.TRANSPARENT, que les devuelve su fondo."""
    import pathlib, re
    from korvex.ui.style import PANEL_LIGHT, TRANSPARENT
    assert "QComboBox QAbstractItemView" in TRANSPARENT and PANEL_LIGHT in TRANSPARENT
    root = pathlib.Path(__file__).resolve().parent.parent / "korvex" / "ui"
    bare = re.compile(r'setStyleSheet\(\s*f?"[^"{]*background[^"{]*"\s*\)')
    found = [f"{p.name}: {m.group(0)}" for p in root.rglob("*.py")
             for m in bare.finditer(p.read_text(encoding="utf-8"))
             if "{" not in m.group(0)]
    assert not found, found


def test_combo_popup_has_background(qapp):
    """La lista de un desplegable dentro de un contenedor transparente tiene fondo."""
    from PyQt6.QtWidgets import QComboBox, QVBoxLayout, QWidget
    from korvex.ui.style import PANEL_LIGHT, STYLESHEET, TRANSPARENT
    qapp.setStyleSheet(STYLESHEET)
    box = QWidget(); box.setStyleSheet(TRANSPARENT)
    combo = QComboBox(); combo.addItems(["Uno", "Dos"]); QVBoxLayout(box).addWidget(combo)
    box.show(); combo.showPopup(); qapp.processEvents()
    view = combo.view()
    img = view.viewport().grab().toImage()
    c = img.pixelColor(img.width() - 3, img.height() - 3)
    assert c.name().lower() == PANEL_LIGHT.lower(), c.name()
    combo.hidePopup(); box.close()


def test_pages_fit_minimum_window(worker):
    """A la ventana mínima (900 px) ninguna página se corta por la derecha y
    en Aplicaciones se sigue viendo el nombre de cada app."""
    from PyQt6.QtWidgets import QApplication, QScrollArea, QWidget, QHBoxLayout
    from korvex.ui.pages.apps import AppsPage
    from korvex.ui.pages.equalizer import EqualizerPage
    from korvex.ui.pages.mic import MicPage
    from korvex.ui.pages.output import OutputPage
    from korvex.ui.pages.settings import SettingsPage
    from korvex.ui.style import STYLESHEET
    app = QApplication.instance(); app.setStyleSheet(STYLESHEET)
    st = sample_state()
    keep = []                       # que nada se destruya a mitad de la prueba
    for page in (EqualizerPage(), MicPage(), OutputPage(worker), SettingsPage(True, 80, True),
                 AppsPage(worker)):
        host = QWidget(); keep.append(host); h = QHBoxLayout(host); h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(page); host.resize(660, 560); host.show()   # 900 - barra lateral
        page.on_state_updated(st)
        for _ in range(5): app.processEvents()
        for sa in page.findChildren(QScrollArea):
            if sa.widget() is not None and sa.isVisible():
                assert sa.widget().width() <= sa.viewport().width() + 1, type(page).__name__
        if isinstance(page, AppsPage):
            assert page.table.columnWidth(page.table.COL_NAME) >= 150
        host.close()
