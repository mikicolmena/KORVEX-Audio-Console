"""Página Salida Maestra: salida principal, segunda salida y ruta por canal."""

from typing import Dict

from PyQt6.QtCore import Qt, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout,
    QWidget,
)

from korvex.i18n import N_, tr
from korvex.ui.style import PANEL_BG, TEXT_MUTED, TRANSPARENT
from korvex.ui.widgets import LabeledSlider, no_wheel, fit_margins


class OutputPage(QWidget):
    set_output_requested = pyqtSignal(str)
    second_output_requested = pyqtSignal(bool, str)
    second_volume_requested = pyqtSignal(int)
    delay_requested = pyqtSignal(str, int)          # ("main"|"second", ms)
    route_requested = pyqtSignal(str, str)          # (sink del canal, ruta)
    limiter_requested = pyqtSignal(bool)
    ROUTE_LABELS = (("both", N_("Las dos salidas")), ("main", N_("Solo la principal")),
                    ("second", N_("Solo la segunda")))

    def __init__(self, worker):
        super().__init__()
        self.worker = worker
        self._route_combos: Dict[str, QComboBox] = {}
        self._route_rows: Dict[str, QWidget] = {}
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        # Si la ventana es más estrecha que el contenido, barra en vez de cortarlo
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        body = QWidget(); scroll.setWidget(body); outer.addWidget(scroll)
        l = QVBoxLayout(body); l.setContentsMargins(40, 40, 40, 40); l.setSpacing(20)
        fit_margins(scroll, l)
        l.setAlignment(Qt.AlignmentFlag.AlignTop)
        t = QLabel(tr("Salida Maestra (Hardware)")); t.setObjectName("PageTitle"); l.addWidget(t)
        s = QLabel(tr("Selecciona el dispositivo físico. Solo hay que configurarlo una vez."))
        s.setObjectName("SubTitle"); s.setWordWrap(True); l.addWidget(s)

        # ---- Salida principal ----
        self.combo = no_wheel(QComboBox()); self.combo.setFixedHeight(46)
        # Con selector: sin él, la lista que se abre también saldría en negrita
        self.combo.setStyleSheet(
            f"QComboBox {{ font-size: 11pt; font-weight: bold; background-color: {PANEL_BG}; }}")
        # activated (y no currentIndexChanged): también salta al elegir el
        # elemento que ya se ve seleccionado, p. ej. para fijar el respaldo.
        self.combo.activated.connect(self._on_change)
        l.addWidget(self.combo)
        self.lbl_fallback = QLabel()
        self.lbl_fallback.setObjectName("DangerWarn"); self.lbl_fallback.setWordWrap(True)
        self.lbl_fallback.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_fallback.hide(); l.addWidget(self.lbl_fallback)
        self.main_delay = LabeledSlider(tr("Retardo"), 0, 500, 10, "ms")
        self.main_delay.committed.connect(lambda ms: self.delay_requested.emit("main", ms))
        l.addWidget(self.main_delay)

        # ---- Limitador de protección (desactivado de fábrica) ----
        lim = QFrame(); lim.setObjectName("ChannelStrip")
        ll = QVBoxLayout(lim); ll.setContentsMargins(24, 20, 24, 20); ll.setSpacing(8)
        self.chk_limiter = QCheckBox(tr("🛡️  Limitador de protección"))
        self.chk_limiter.toggled.connect(self.limiter_requested)
        ll.addWidget(self.chk_limiter)
        self.lbl_limiter = QLabel(tr("Ningún pico pasa del máximo: evita los golpes de volumen y "
                                     "que el sonido se rompa (por ejemplo, con el ecualizador muy "
                                     "subido). No cambia nada mientras el sonido es normal. Vale "
                                     "para las dos salidas."))
        self.lbl_limiter.setObjectName("SettingHint"); self.lbl_limiter.setWordWrap(True)
        self.lbl_limiter.setContentsMargins(32, 0, 0, 0)
        ll.addWidget(self.lbl_limiter)
        self.lbl_limiter_warn = QLabel(); self.lbl_limiter_warn.setObjectName("DangerWarn")
        self.lbl_limiter_warn.setWordWrap(True); self.lbl_limiter_warn.hide()
        ll.addWidget(self.lbl_limiter_warn)
        l.addWidget(lim)

        # ---- Segunda salida ----
        card = QFrame(); card.setObjectName("ChannelStrip")
        cl = QVBoxLayout(card); cl.setContentsMargins(24, 20, 24, 20); cl.setSpacing(10)
        lbl = QLabel(tr("Segunda salida")); lbl.setObjectName("SettingLabel"); cl.addWidget(lbl)
        hint = QLabel(tr("Saca el sonido por dos dispositivos a la vez (p. ej. dos auriculares, o "
                      "auriculares y altavoces). Abajo eliges qué canales van a cada uno."))
        hint.setObjectName("SettingHint"); hint.setWordWrap(True); cl.addWidget(hint)
        self.chk_second = QCheckBox(tr("Activar la segunda salida"))
        self.chk_second.toggled.connect(self._on_second_toggled)
        cl.addWidget(self.chk_second)
        self.second_box = QWidget(); self.second_box.setStyleSheet(TRANSPARENT)
        sb = QVBoxLayout(self.second_box); sb.setContentsMargins(0, 4, 0, 0); sb.setSpacing(10)
        self.combo2 = no_wheel(QComboBox()); self.combo2.setFixedHeight(40)
        self.combo2.activated.connect(self._on_second_device)
        sb.addWidget(self.combo2)
        self.second_volume = LabeledSlider(tr("Volumen"), 0, 100, 1, "%")
        self.second_volume.committed.connect(self.second_volume_requested)
        sb.addWidget(self.second_volume)
        self.second_delay = LabeledSlider(tr("Retardo"), 0, 500, 10, "ms")
        self.second_delay.committed.connect(lambda ms: self.delay_requested.emit("second", ms))
        sb.addWidget(self.second_delay)
        self.lbl_delay_hint = QLabel(
            tr("Si una salida suena por detrás de la otra (los Bluetooth suelen ir unos 200 ms "
            "tarde), dale retardo a la que va adelantada hasta que suenen a la vez."))
        self.lbl_delay_hint.setObjectName("SettingHint"); self.lbl_delay_hint.setWordWrap(True)
        sb.addWidget(self.lbl_delay_hint)
        self.lbl_second_warn = QLabel(); self.lbl_second_warn.setObjectName("DangerWarn")
        self.lbl_second_warn.setWordWrap(True); self.lbl_second_warn.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_second_warn.hide(); sb.addWidget(self.lbl_second_warn)
        cl.addWidget(self.second_box)
        l.addWidget(card)

        # ---- Salida por canal ----
        self.routes_card = QFrame(); self.routes_card.setObjectName("ChannelStrip")
        rl = QVBoxLayout(self.routes_card); rl.setContentsMargins(24, 20, 24, 20); rl.setSpacing(10)
        lbl = QLabel(tr("Salida por canal")); lbl.setObjectName("SettingLabel"); rl.addWidget(lbl)
        h = QLabel(tr("Por ejemplo: la música solo por los altavoces y el juego y Discord por "
                   "los auriculares. «KORVEX Master Mix» (lo que captura OBS) lleva lo que "
                   "va a la salida principal."))
        h.setObjectName("SettingHint"); h.setWordWrap(True); rl.addWidget(h)
        self.routes_layout = QVBoxLayout(); self.routes_layout.setSpacing(8)
        rl.addLayout(self.routes_layout)
        l.addWidget(self.routes_card)

        info = QFrame(); info.setObjectName("ChannelStrip")
        il = QVBoxLayout(info); il.setContentsMargins(24, 20, 24, 20)
        lab = QLabel(tr("ℹ️  Asigna cada app a un canal desde la pestaña Aplicaciones."))
        lab.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10pt; line-height: 1.4;")
        lab.setWordWrap(True); il.addWidget(lab)
        l.addWidget(info)
        self._second_ui(False, False)

    def _second_ui(self, enabled: bool, delay_supported: bool):
        self._delay_supported = delay_supported
        self.second_box.setVisible(enabled)
        self.routes_card.setVisible(enabled)
        self.main_delay.setVisible(enabled and delay_supported)
        self.second_delay.setVisible(delay_supported)
        self.lbl_delay_hint.setVisible(delay_supported)

    @staticmethod
    def _fill(combo: QComboBox, items: list):
        current = [(combo.itemText(i), combo.itemData(i)) for i in range(combo.count())]
        if items != current:
            combo.clear()
            for desc, name in items: combo.addItem(desc, name)

    @pyqtSlot(object)
    def on_state_updated(self, state):
        # Solo se reconstruye si cambia la lista de dispositivos: rehacerla cada
        # 250 ms cerraba/reiniciaba el desplegable mientras lo tenías abierto.
        items = [(s["description"], s["name"]) for s in state.physical_sinks]
        if not self.combo.view().isVisible():
            self.combo.blockSignals(True)
            cd = self.combo.currentData()
            self._fill(self.combo, items)
            idx = self.combo.findData(state.current_output_sink)
            if idx < 0 and cd: idx = self.combo.findData(cd)
            if idx < 0 and self.combo.count() > 0: idx = 0
            if idx >= 0 and idx != self.combo.currentIndex():
                self.combo.setCurrentIndex(idx)
            self.combo.blockSignals(False)
        pref = state.preferred_output_sink
        if pref and state.current_output_sink and pref != state.current_output_sink:
            name = state.preferred_output_desc or (
                "Bluetooth" if pref.startswith("bluez_") else pref)
            self.lbl_fallback.setText(
                tr("⚠️  Tu salida guardada ({name}) no está conectada. Mientras tanto suena por "
                   "«{current}»; volverá sola al conectarla. "
                   "Si prefieres quedarte con esta, elígela en la lista.",
                   name=name, current=self.combo.currentText()))
            self.lbl_fallback.show()
        elif not state.current_output_sink:
            self.lbl_fallback.setText(tr("⚠️  No hay ningún dispositivo de salida conectado."))
            self.lbl_fallback.show()
        else:
            self.lbl_fallback.hide()

        lim = state.limiter or {}
        on = bool(lim.get("enabled"))
        if self.chk_limiter.isChecked() != on:
            self.chk_limiter.blockSignals(True); self.chk_limiter.setChecked(on)
            self.chk_limiter.blockSignals(False)
        ok = state.fx_supported and state.dynamics_supported
        self.chk_limiter.setEnabled(ok or on)
        warn = ""
        if not ok:
            warn = tr("Necesita PipeWire y el paquete swh-plugins.")
        elif on and lim.get("failed"):
            warn = tr("⚠️  El limitador ha fallado y la salida suena sin él. Desactívalo y vuelve "
                      "a activarlo para probar otra vez.")
        self.lbl_limiter_warn.setText(warn); self.lbl_limiter_warn.setVisible(bool(warn))

        sc = state.second_output or {}
        enabled = bool(sc.get("enabled"))
        if self.chk_second.isChecked() != enabled:
            self.chk_second.blockSignals(True); self.chk_second.setChecked(enabled)
            self.chk_second.blockSignals(False)
        self._second_ui(enabled, state.delay_supported)
        self.main_delay.set_value(state.main_delay_ms)
        if not enabled: return
        # Segunda salida: cualquier dispositivo menos el principal
        main = state.preferred_output_sink or state.current_output_sink
        items2 = [(d, n) for d, n in items if n != main]
        sink2 = sc.get("sink", "")
        if sink2 and sink2 not in [n for _, n in items2]:
            items2.append((tr("{name} (no conectada)", name=sc.get("desc") or sink2), sink2))
        if not self.combo2.view().isVisible():
            self.combo2.blockSignals(True)
            self._fill(self.combo2, items2)
            idx = self.combo2.findData(sink2)
            if idx >= 0 and idx != self.combo2.currentIndex(): self.combo2.setCurrentIndex(idx)
            self.combo2.blockSignals(False)
        self.second_volume.set_value(sc.get("volume", 100))
        self.second_delay.set_value(sc.get("delay_ms", 0))
        if not sink2:
            self.lbl_second_warn.setText(tr("Elige el dispositivo de la segunda salida."))
            self.lbl_second_warn.show()
        elif not sc.get("active"):
            self.lbl_second_warn.setText(
                tr("⚠️  La segunda salida no está conectada (o es la misma que la principal). "
                   "Sonará en cuanto lo esté.") if sink2 == state.current_output_sink else
                tr("⚠️  La segunda salida no está conectada. Sonará en cuanto lo esté."))
            self.lbl_second_warn.show()
        else:
            self.lbl_second_warn.hide()
        self._update_routes(state)

    def _update_routes(self, state):
        order = [sn for sn in state.channel_order if sn in state.channels]
        for sn in [sn for sn in self._route_rows if sn not in order]:
            w = self._route_rows.pop(sn); self._route_combos.pop(sn, None)
            w.setParent(None); w.deleteLater()
        for pos, sn in enumerate(order):
            ci = state.channels[sn]
            row = self._route_rows.get(sn)
            if row is None:
                row = QWidget(); row.setStyleSheet(TRANSPARENT)
                hl = QHBoxLayout(row); hl.setContentsMargins(0, 0, 0, 0); hl.setSpacing(12)
                name = QLabel(); name.setTextFormat(Qt.TextFormat.PlainText)
                name.setFixedWidth(160); name.setObjectName("RouteName")
                combo = no_wheel(QComboBox()); combo.setFixedWidth(240)
                for key, text in self.ROUTE_LABELS: combo.addItem(tr(text), key)
                combo.setProperty("sink", sn)
                combo.activated.connect(self._on_route)
                hl.addWidget(name); hl.addWidget(combo); hl.addStretch()
                self._route_rows[sn] = row; self._route_combos[sn] = combo
            if self.routes_layout.indexOf(row) != pos:
                self.routes_layout.removeWidget(row); self.routes_layout.insertWidget(pos, row)
            name = row.findChild(QLabel, "RouteName")
            if name.text() != ci.name: name.setText(ci.name)
            combo = self._route_combos[sn]
            if not combo.view().isVisible():
                idx = combo.findData(ci.route)
                if idx >= 0 and idx != combo.currentIndex():
                    combo.blockSignals(True); combo.setCurrentIndex(idx); combo.blockSignals(False)

    def _on_change(self, idx):
        if idx >= 0: self.set_output_requested.emit(self.combo.itemData(idx))

    def _on_second_toggled(self, on: bool):
        sink = self.combo2.currentData() or ""
        if on and not sink:
            # Primera vez: la primera salida que no sea la principal
            main = self.combo.currentData()
            sink = next((self.combo.itemData(i) for i in range(self.combo.count())
                         if self.combo.itemData(i) != main), "")
        # (no preguntar isVisible(): con la caja oculta siempre da False y los
        # retardos desaparecían un instante)
        self._second_ui(on, getattr(self, "_delay_supported", False))
        self.second_output_requested.emit(on, sink)

    def _on_second_device(self, idx):
        if idx >= 0: self.second_output_requested.emit(True, self.combo2.itemData(idx))

    def _on_route(self, idx):
        combo = self.sender()
        if combo is not None and idx >= 0:
            self.route_requested.emit(combo.property("sink"), combo.itemData(idx))
