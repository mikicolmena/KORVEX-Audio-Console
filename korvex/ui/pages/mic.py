"""Página Micrófono: KORVEX Mic con ecualizador, cambio de voz y monitor."""

from PyQt6.QtCore import Qt, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

from korvex.audio.filters import EQ_MAX_DB, NOISE_MAX
from korvex.i18n import N_, tr
from korvex.ui.dialogs import EqDialog
from korvex.ui.widgets import LabeledSlider, PeakMeter, no_wheel


class MicPage(QWidget):
    """Micrófono: KORVEX lo pasa por un ecualizador (y, si quieres, un cambio
    de tono) y lo ofrece como «KORVEX Mic» para Discord, OBS, etc."""
    mic_changed = pyqtSignal(dict)
    PRESETS = ((N_("Plano"), [0, 0, 0]), (N_("Voz de radio"), [5, -2, 3]),
               (N_("Más clara"), [-3, 2, 5]), (N_("Más grave"), [6, 0, -3]))

    def __init__(self):
        super().__init__()
        self._muted = False
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget(); scroll.setWidget(body); outer.addWidget(scroll)
        l = QVBoxLayout(body); l.setContentsMargins(40, 40, 40, 40); l.setSpacing(20)
        l.setAlignment(Qt.AlignmentFlag.AlignTop)
        t = QLabel(tr("Micrófono")); t.setObjectName("PageTitle"); l.addWidget(t)
        s = QLabel(tr("Tu micro con ecualizador y cambio de voz. En Discord, OBS o cualquier app "
                   "elige «KORVEX Mic» como micrófono."))
        s.setObjectName("SubTitle"); s.setWordWrap(True); l.addWidget(s)

        # ---- Micro ----
        card, cl = self._card(tr("KORVEX Mic"))
        self.chk_enable = QCheckBox(tr("Activar KORVEX Mic"))
        self.chk_enable.toggled.connect(lambda on: self.mic_changed.emit({"enabled": on}))
        cl.addWidget(self.chk_enable)
        self.box = QWidget(); self.box.setStyleSheet("background: transparent;")
        bl = QVBoxLayout(self.box); bl.setContentsMargins(0, 4, 0, 0); bl.setSpacing(10)
        self.combo = no_wheel(QComboBox()); self.combo.setFixedHeight(40)
        self.combo.activated.connect(
            lambda i: self.mic_changed.emit({"source": self.combo.itemData(i)}) if i >= 0 else None)
        bl.addWidget(self.combo)
        vrow = QHBoxLayout(); vrow.setSpacing(12)
        self.vol = LabeledSlider(tr("Volumen"), 0, 100, 1, "%", live=True, stretch=False)
        self.vol.committed.connect(lambda v: self.mic_changed.emit({"volume": v}))
        self.btn_mute = QPushButton("MUTE"); self.btn_mute.setObjectName("AppMuteBtn")
        self.btn_mute.setCheckable(True); self.btn_mute.setFixedSize(64, 28)
        self.btn_mute.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mute.clicked.connect(lambda c: self.mic_changed.emit({"mute": c}))
        vrow.addWidget(self.vol); vrow.addWidget(self.btn_mute); vrow.addStretch()
        bl.addLayout(vrow)
        self.meter = PeakMeter(width=6, horizontal=True); self.meter.setMaximumWidth(500)
        bl.addWidget(self.meter)
        cl.addWidget(self.box)
        self.lbl_status = QLabel(""); self.lbl_status.setObjectName("SettingHint")
        self.lbl_status.setWordWrap(True); self.lbl_status.setTextFormat(Qt.TextFormat.PlainText)
        cl.addWidget(self.lbl_status)
        l.addWidget(card)

        # ---- Reducción de ruido (va antes del ecualizador en el filtro) ----
        self.noise_card, nl = self._card(tr("Reducción de ruido"))
        h = QLabel(tr("Silencia el micro mientras no hablas (teclado, ventilador, ruido de la "
                   "calle) y quita los zumbidos graves. Si te corta el principio de las "
                   "frases, baja la intensidad; si aún se cuela ruido, súbela."))
        h.setObjectName("SettingHint"); h.setWordWrap(True); nl.addWidget(h)
        self.chk_noise = QCheckBox(tr("Reducir el ruido de fondo"))
        self.chk_noise.toggled.connect(lambda on: self.mic_changed.emit({"noise_enabled": on}))
        nl.addWidget(self.chk_noise)
        self.noise_level = LabeledSlider(tr("Intensidad"), 1, NOISE_MAX, 1, "", live=True)
        self.noise_level.committed.connect(lambda v: self.mic_changed.emit({"noise_level": v}))
        nl.addWidget(self.noise_level)
        self.lbl_noise = QLabel(tr("Para reducir el ruido hace falta el paquete swh-plugins, que se "
                                "instala junto con KORVEX. Si no lo tienes: "
                                "sudo apt install swh-plugins"))
        self.lbl_noise.setObjectName("SettingHint"); self.lbl_noise.setWordWrap(True)
        nl.addWidget(self.lbl_noise)
        l.addWidget(self.noise_card)

        # ---- Ecualizador de voz ----
        self.eq_card, el = self._card(tr("Ecualizador de voz"))
        prow = QHBoxLayout(); prow.setSpacing(12)
        lp = QLabel(tr("Estilo")); lp.setObjectName("SettingHint"); lp.setFixedWidth(70)
        self.presets = no_wheel(QComboBox()); self.presets.setFixedWidth(220)
        for name, _eq in self.PRESETS: self.presets.addItem(tr(name))
        self.presets.addItem(tr("Personalizado"))
        self.presets.activated.connect(self._on_preset)
        prow.addWidget(lp); prow.addWidget(self.presets); prow.addStretch()
        el.addLayout(prow)
        self.eq = []
        for name in EqDialog.BAND_NAMES:
            ls = LabeledSlider(tr(name), -EQ_MAX_DB, EQ_MAX_DB, 1, "dB", live=True, signed=True)
            ls.committed.connect(lambda _v: self._emit_eq())
            el.addWidget(ls); self.eq.append(ls)
        l.addWidget(self.eq_card)

        # ---- Cambio de voz ----
        self.pitch_card, pl = self._card(tr("Cambio de voz"))
        h = QLabel(tr("Sube o baja el tono de tu voz (en semitonos). En 0 no se aplica nada."))
        h.setObjectName("SettingHint"); h.setWordWrap(True); pl.addWidget(h)
        self.pitch = LabeledSlider(tr("Tono"), -12, 12, 1, "st", live=True, signed=True)
        self.pitch.committed.connect(lambda v: self.mic_changed.emit({"pitch": float(v)}))
        pl.addWidget(self.pitch)
        self.lbl_pitch = QLabel(tr("Para cambiar el tono instala el paquete rubberband-ladspa "
                                "(sudo apt install rubberband-ladspa)."))
        self.lbl_pitch.setObjectName("SettingHint"); self.lbl_pitch.setWordWrap(True)
        pl.addWidget(self.lbl_pitch)
        l.addWidget(self.pitch_card)

        # ---- Oírse ----
        self.mon_card, ml = self._card(tr("Oírme"))
        self.chk_monitor = QCheckBox(tr("Oírme por la salida principal"))
        self.chk_monitor.toggled.connect(lambda on: self.mic_changed.emit({"monitor": on}))
        ml.addWidget(self.chk_monitor)
        h = QLabel(tr("Para comprobar cómo suenas. Con altavoces puede acoplarse (pitido): "
                   "mejor con auriculares."))
        h.setObjectName("SettingHint"); h.setWordWrap(True); ml.addWidget(h)
        l.addWidget(self.mon_card)

    @staticmethod
    def _card(title: str):
        card = QFrame(); card.setObjectName("ChannelStrip")
        cl = QVBoxLayout(card); cl.setContentsMargins(24, 20, 24, 20); cl.setSpacing(10)
        lbl = QLabel(title); lbl.setObjectName("SettingLabel"); cl.addWidget(lbl)
        return card, cl

    def _emit_eq(self):
        vals = [float(s.value()) for s in self.eq]
        self._select_preset(vals)
        self.mic_changed.emit({"eq": vals})

    def _on_preset(self, idx):
        if 0 <= idx < len(self.PRESETS):
            vals = [float(g) for g in self.PRESETS[idx][1]]
            for s, g in zip(self.eq, vals): s.set_value(g, force=True)
            self.mic_changed.emit({"eq": vals})

    def _select_preset(self, vals):
        idx = next((i for i, (_n, eq) in enumerate(self.PRESETS)
                    if [float(g) for g in eq] == [float(v) for v in vals]), len(self.PRESETS))
        if idx != self.presets.currentIndex() and not self.presets.view().isVisible():
            self.presets.setCurrentIndex(idx)

    @staticmethod
    def _set_checked(chk: QCheckBox, on: bool):
        if chk.isChecked() != on:
            chk.blockSignals(True); chk.setChecked(on); chk.blockSignals(False)

    @pyqtSlot(object)
    def on_state_updated(self, state):
        m = state.mic or {}
        enabled = bool(m.get("enabled"))
        self._set_checked(self.chk_enable, enabled)
        self.chk_enable.setEnabled(state.fx_supported)
        for w in (self.box, self.noise_card, self.eq_card, self.pitch_card, self.mon_card):
            w.setVisible(enabled and state.fx_supported)
        if not state.fx_supported:
            self.lbl_status.setText(tr("Necesita PipeWire (con pw-cli) para procesar el micro."))
        elif enabled and not state.sources:
            self.lbl_status.setText(tr("⚠️  No hay ningún micrófono conectado."))
        elif enabled and not m.get("active"):
            self.lbl_status.setText(tr("Preparando KORVEX Mic…"))
        elif enabled:
            self.lbl_status.setText(tr("✓  «KORVEX Mic» está listo: elígelo como micrófono en tus apps."))
        else:
            self.lbl_status.setText("")
        if not enabled: return
        items = [(d["description"], d["name"]) for d in state.sources]
        if m.get("source") and m["source"] not in [n for _d, n in items]:
            items.append((tr("{name} (no conectado)", name=m.get("desc") or m["source"]),
                          m["source"]))
        if not self.combo.view().isVisible():
            cur = [(self.combo.itemText(i), self.combo.itemData(i)) for i in range(self.combo.count())]
            self.combo.blockSignals(True)
            if cur != items:
                self.combo.clear()
                for d, n in items: self.combo.addItem(d, n)
            i = self.combo.findData(m.get("source", ""))
            if i >= 0 and i != self.combo.currentIndex(): self.combo.setCurrentIndex(i)
            self.combo.blockSignals(False)
        self.vol.set_value(m.get("volume", 100))
        self._muted = bool(m.get("mute"))
        if self.btn_mute.isChecked() != self._muted:
            self.btn_mute.setChecked(self._muted)
        self.btn_mute.setText("MUTED" if self._muted else "MUTE")
        eq = m.get("eq") or [0, 0, 0]
        if not any(s.slider.isSliderDown() for s in self.eq):
            for s, g in zip(self.eq, eq): s.set_value(g)
            self._select_preset(eq)
        self.pitch.set_value(m.get("pitch", 0))
        noise_on = bool(m.get("noise_enabled"))
        self._set_checked(self.chk_noise, noise_on)
        self.chk_noise.setEnabled(state.noise_supported)
        self.noise_level.set_value(m.get("noise_level", 5))
        self.noise_level.setEnabled(state.noise_supported and noise_on)
        self.lbl_noise.setVisible(not state.noise_supported)
        self.pitch.setEnabled(state.pitch_supported)
        self.lbl_pitch.setVisible(not state.pitch_supported)
        self._set_checked(self.chk_monitor, bool(m.get("monitor")))

    @pyqtSlot(dict)
    def on_peaks_updated(self, peaks: dict):
        if "mic" in peaks:
            self.meter.set_level(0.0 if self._muted else peaks["mic"])
