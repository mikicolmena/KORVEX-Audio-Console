"""Página Ecualizador: elige una pista (un canal o el micro) y ajústala con el
ecualizador simple (graves / medios / agudos) o el profesional (10 bandas)."""

import time
from typing import Dict, List, Optional

from PyQt6.QtCore import QPointF, QRectF, QTimer, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QButtonGroup, QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QSizePolicy, QSlider, QStackedWidget, QVBoxLayout, QWidget,
)

from korvex.audio.eqmath import log_freqs, response_db, simple_to_pro
from korvex.audio.filters import (
    EQ_MAX_DB, PRO_FREQS, clean_eq, clean_eq_mode, clean_eq_pro, eq_is_flat,
)
from korvex.i18n import N_, tr
from korvex.ui.style import ACCENT, BORDER, TEXT_MUTED
from korvex.ui.widgets import LabeledSlider, no_wheel

MIC = "__mic__"          # clave de la pista del micrófono en el selector

SIMPLE_BANDS = (N_("Graves"), N_("Medios"), N_("Agudos"))
SIMPLE_HINTS = (N_("Hasta ~250 Hz: bombo, bajo, explosiones, cuerpo de la voz."),
                N_("Alrededor de 1 kHz: voces e instrumentos."),
                N_("Desde ~5 kHz: brillo, platillos, detalle."))

# Qué se oye en cada banda (para quien no sabe de ecualizadores)
PRO_HINTS = (
    N_("Subgraves: retumbe, explosiones. Se siente más que se oye."),
    N_("Graves: bombo y bajo. Da pegada."),
    N_("Graves altos: cuerpo. Demasiado suena a retumbe."),
    N_("Medios graves: calidez. Demasiado suena «a caja» o embarrado."),
    N_("Medios: cuerpo de las voces. Demasiado suena nasal."),
    N_("Medios: presencia de voces e instrumentos."),
    N_("Medios altos: se entienden mejor las voces. Demasiado cansa."),
    N_("Presencia: claridad, pasos en los juegos."),
    N_("Agudos: brillo y las «eses». Demasiado pita."),
    N_("Aire: brillo muy fino, sensación de espacio."),
)

# Estilos: (nombre, ganancias). Para canales y para el micro, en cada modo.
CHANNEL_SIMPLE = ((N_("Plano"), [0, 0, 0]), (N_("Más graves"), [6, 0, -1]),
                  (N_("Más agudos"), [0, 0, 5]), (N_("Voces más claras"), [-3, 3, 2]),
                  (N_("Modo noche (menos graves)"), [-6, 1, 0]))
CHANNEL_PRO = (
    (N_("Plano"), [0, 0, 0, 0, 0, 0, 0, 0, 0, 0]),
    (N_("Más graves"), [6, 5, 4, 2, 0, 0, 0, 0, 0, 0]),
    (N_("Más agudos"), [0, 0, 0, 0, 0, 0, 1, 3, 5, 6]),
    (N_("Música (graves y agudos)"), [4, 3, 1, 0, -1, -1, 0, 2, 3, 4]),
    (N_("Voces más claras"), [-2, -2, -1, 0, 1, 2, 4, 4, 2, 0]),
    (N_("Juegos (pasos y detalles)"), [-1, 0, 0, -1, -1, 0, 2, 4, 3, 1]),
    (N_("Modo noche (menos graves)"), [-6, -5, -3, -1, 0, 1, 1, 0, 0, 0]),
)
MIC_SIMPLE = ((N_("Plano"), [0, 0, 0]), (N_("Voz de radio"), [5, -2, 3]),
              (N_("Más clara"), [-3, 2, 5]), (N_("Más grave"), [6, 0, -3]))
MIC_PRO = (
    (N_("Plano"), [0, 0, 0, 0, 0, 0, 0, 0, 0, 0]),
    (N_("Voz de radio"), [-6, 1, 3, 1, -1, 0, 1, 3, 2, 1]),
    (N_("Podcast (clara y limpia)"), [-6, -3, 0, -1, -2, 0, 2, 3, 2, 1]),
    (N_("Quitar retumbe"), [-8, -6, -3, -1, 0, 0, 0, 0, 0, 0]),
    (N_("Más presencia"), [0, 0, 0, -1, -1, 1, 3, 4, 2, 0]),
)


def freq_label(f: float) -> str:
    return f"{int(f // 1000)}k" if f >= 1000 else f"{int(f)}"


class EqCurve(QWidget):
    """La curva de cómo suena: frecuencia (20 Hz-20 kHz) contra ganancia."""
    DB_RANGE = 15.0
    GRID_FREQS = PRO_FREQS

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(170)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(190)
        self._freqs = log_freqs(200)
        self._curve = [0.0] * len(self._freqs)
        self._markers: List[tuple] = []      # (frecuencia, ganancia) de cada banda

    def set_eq(self, eq: list):
        eq = list(eq)
        self._curve = response_db(eq, self._freqs)
        self._markers = list(zip(PRO_FREQS, eq)) if len(eq) == len(PRO_FREQS) else []
        self.update()

    def _plot_rect(self) -> QRectF:
        return QRectF(36, 10, self.width() - 46, self.height() - 32)

    def _x(self, r: QRectF, f: float) -> float:
        import math
        return r.left() + r.width() * math.log(f / 20.0) / math.log(1000.0)

    def _y(self, r: QRectF, db: float) -> float:
        db = max(-self.DB_RANGE, min(self.DB_RANGE, db))
        return r.center().y() - db / self.DB_RANGE * r.height() / 2

    def paintEvent(self, _event):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self._plot_rect()
        p.fillRect(self.rect(), QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(0, 0, 0, 110))
        p.drawRoundedRect(r, 8, 8)
        small = QFont(self.font()); small.setPointSizeF(7.5); p.setFont(small)
        grid = QPen(QColor(BORDER)); grid.setWidthF(1.0)
        muted = QColor(TEXT_MUTED)
        for db in (-12, -6, 0, 6, 12):
            y = self._y(r, db)
            pen = QPen(QColor("#4A4A5E") if db == 0 else QColor(BORDER))
            p.setPen(pen); p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(muted)
            p.drawText(QRectF(0, y - 8, 32, 16),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       f"{db:+d}" if db else "0")
        for f in self.GRID_FREQS:
            x = self._x(r, f)
            p.setPen(grid); p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            p.setPen(muted)
            p.drawText(QRectF(x - 20, r.bottom() + 3, 40, 16), Qt.AlignmentFlag.AlignHCenter,
                       freq_label(f))
        path = QPainterPath()
        pts = [QPointF(self._x(r, f), self._y(r, db)) for f, db in zip(self._freqs, self._curve)]
        path.moveTo(pts[0])
        for pt in pts[1:]: path.lineTo(pt)
        fill = QPainterPath(path)
        y0 = self._y(r, 0)
        fill.lineTo(pts[-1].x(), y0); fill.lineTo(pts[0].x(), y0); fill.closeSubpath()
        accent = QColor(ACCENT)
        dim = QColor(accent); dim.setAlpha(45)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(dim); p.drawPath(fill)
        pen = QPen(accent); pen.setWidthF(2.2)
        p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(path)
        p.setBrush(QColor("#FFFFFF"))
        for f, g in self._markers:
            p.drawEllipse(QPointF(self._x(r, f), self._y(r, g)), 3.5, 3.5)


class BandSlider(QWidget):
    """Una banda del ecualizador profesional: valor arriba, barra vertical,
    frecuencia abajo. Avisa mientras arrastras (como mucho cada 120 ms)."""
    committed = pyqtSignal(int)
    moved = pyqtSignal(int)

    def __init__(self, freq: float, hint: str):
        super().__init__()
        self._last_user = 0.0
        self.setStyleSheet("background: transparent;")
        l = QVBoxLayout(self); l.setContentsMargins(0, 0, 0, 0); l.setSpacing(6)
        self.value_lbl = QLabel("0"); self.value_lbl.setObjectName("EqBandValue")
        self.value_lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.slider = no_wheel(QSlider(Qt.Orientation.Vertical))
        self.slider.setObjectName("EqBand")
        self.slider.setRange(-EQ_MAX_DB, EQ_MAX_DB)
        self.slider.setMinimumHeight(170)
        self.slider.setTickPosition(QSlider.TickPosition.NoTicks)
        self.slider.setToolTip(hint)
        self.slider.setAccessibleName(f"{freq / 1000:g} kHz" if freq >= 1000 else f"{int(freq)} Hz")
        self.slider.setAccessibleDescription(hint)
        self.freq_lbl = QLabel(f"{freq / 1000:g}" if freq >= 1000 else f"{int(freq)}")
        self.freq_lbl.setObjectName("EqBandFreq")
        self.freq_lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.freq_lbl.setToolTip(hint)
        unit = QLabel("kHz" if freq >= 1000 else "Hz"); unit.setObjectName("EqBandUnit")
        unit.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        l.addWidget(self.value_lbl)
        l.addWidget(self.slider, 1, Qt.AlignmentFlag.AlignHCenter)
        l.addWidget(self.freq_lbl); l.addWidget(unit)
        self._live = QTimer(self); self._live.setSingleShot(True); self._live.setInterval(120)
        self._live.timeout.connect(self._commit)
        self.slider.valueChanged.connect(self._on_changed)
        self.slider.sliderReleased.connect(self._commit)

    def _fmt(self, v: int) -> str:
        return f"{v:+d}" if v else "0"

    def _on_changed(self, v):
        self._last_user = time.time()
        self.value_lbl.setText(self._fmt(v))
        self.moved.emit(v)
        if not self.slider.isSliderDown(): self._commit()
        elif not self._live.isActive(): self._live.start()

    def _commit(self):
        self._last_user = time.time()
        self.committed.emit(self.slider.value())

    def busy(self) -> bool:
        return self.slider.isSliderDown() or time.time() - self._last_user < 1.5

    def set_value(self, value, force: bool = False):
        if not force and self.busy(): return
        v = int(round(value))
        if v != self.slider.value():
            self.slider.blockSignals(True); self.slider.setValue(v); self.slider.blockSignals(False)
        self.value_lbl.setText(self._fmt(v))

    def value(self) -> int:
        return self.slider.value()


class EqualizerPage(QWidget):
    channel_eq_requested = pyqtSignal(str, dict)   # (canal, {"eq"/"eq_pro"/"eq_mode": …})
    mic_changed = pyqtSignal(dict)

    def __init__(self):
        super().__init__()
        self._tracks: Dict[str, dict] = {}     # clave -> {"name", "eq", "eq_pro", "eq_mode"}
        self._current: str = ""
        self._wanted: Optional[str] = None     # pista pedida desde otra página
        self._supported = True
        self._last_user = 0.0
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget(); scroll.setWidget(body); outer.addWidget(scroll)
        l = QVBoxLayout(body); l.setContentsMargins(40, 40, 40, 40); l.setSpacing(18)
        l.setAlignment(Qt.AlignmentFlag.AlignTop)
        t = QLabel(tr("Ecualizador")); t.setObjectName("PageTitle"); l.addWidget(t)
        s = QLabel(tr("Elige una pista y ajusta cómo suena. El modo simple tiene tres mandos; "
                      "el profesional, diez bandas desde los graves más profundos (31 Hz) "
                      "hasta los agudos más finos (16 kHz)."))
        s.setObjectName("SubTitle"); s.setWordWrap(True); l.addWidget(s)

        card = QFrame(); card.setObjectName("ChannelStrip")
        cl = QVBoxLayout(card); cl.setContentsMargins(24, 20, 24, 20); cl.setSpacing(14)

        # ---- Pista + modo ----
        row = QHBoxLayout(); row.setSpacing(12)
        lt = QLabel(tr("Pista")); lt.setObjectName("SettingLabel")
        self.track = no_wheel(QComboBox()); self.track.setFixedHeight(38)
        self.track.setMinimumWidth(240)
        self.track.activated.connect(self._on_track)
        row.addWidget(lt); row.addWidget(self.track); row.addSpacing(18)
        self.btn_simple = QPushButton(tr("Simple")); self.btn_pro = QPushButton(tr("Profesional"))
        self.modes = QButtonGroup(self); self.modes.setExclusive(True)
        for i, b in enumerate((self.btn_simple, self.btn_pro)):
            b.setObjectName("ModeBtn"); b.setCheckable(True); b.setFixedHeight(34)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setProperty("pos", "left" if i == 0 else "right")
            self.modes.addButton(b, i); row.addWidget(b)
        row.setSpacing(12)
        self.btn_simple.setChecked(True)
        self.modes.idClicked.connect(self._on_mode)
        row.addStretch()
        cl.addLayout(row)
        self.lbl_mode = QLabel(""); self.lbl_mode.setObjectName("SettingHint")
        self.lbl_mode.setWordWrap(True); cl.addWidget(self.lbl_mode)

        # ---- Curva ----
        self.curve = EqCurve(); cl.addWidget(self.curve)

        # ---- Estilo + restablecer ----
        prow = QHBoxLayout(); prow.setSpacing(12)
        lp = QLabel(tr("Estilo")); lp.setObjectName("SettingHint")
        self.presets = no_wheel(QComboBox()); self.presets.setMinimumWidth(240)
        self.presets.activated.connect(self._on_preset)
        self.btn_reset = QPushButton(tr("Restablecer"))
        self.btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reset.clicked.connect(lambda: self._apply_gains(None))
        prow.addWidget(lp); prow.addWidget(self.presets); prow.addStretch()
        prow.addWidget(self.btn_reset)
        cl.addLayout(prow)

        # ---- Mandos ----
        self.stack = QStackedWidget(); self.stack.setStyleSheet("background: transparent;")
        simple = QWidget(); sl = QVBoxLayout(simple); sl.setContentsMargins(0, 4, 0, 0)
        sl.setSpacing(4)
        self.simple: List[LabeledSlider] = []
        for name, hint in zip(SIMPLE_BANDS, SIMPLE_HINTS):
            ls = LabeledSlider(tr(name), -EQ_MAX_DB, EQ_MAX_DB, 1, "dB", live=True, signed=True)
            ls.committed.connect(lambda _v: self._emit_gains())
            ls.slider.valueChanged.connect(lambda _v: self._preview())
            h = QLabel(tr(hint)); h.setObjectName("SettingHint"); h.setWordWrap(True)
            h.setContentsMargins(82, 0, 0, 8)
            sl.addWidget(ls); sl.addWidget(h); self.simple.append(ls)
        sl.addStretch()
        pro = QWidget(); pl = QHBoxLayout(pro); pl.setContentsMargins(0, 4, 0, 0)
        pl.setSpacing(4)
        self.bands: List[BandSlider] = []
        for f, hint in zip(PRO_FREQS, PRO_HINTS):
            b = BandSlider(f, tr(hint))
            b.committed.connect(lambda _v: self._emit_gains())
            b.moved.connect(lambda _v: self._preview())
            pl.addWidget(b, 1); self.bands.append(b)
        self.stack.addWidget(simple); self.stack.addWidget(pro)
        cl.addWidget(self.stack)
        self.lbl_tip = QLabel(tr("Consejo: pasa el ratón por encima de cada banda para ver qué "
                                 "parte del sonido cambia. Mejor bajar lo que sobra que subirlo "
                                 "todo: subir mucho puede saturar."))
        self.lbl_tip.setObjectName("SettingHint"); self.lbl_tip.setWordWrap(True)
        cl.addWidget(self.lbl_tip)
        self.lbl_status = QLabel(""); self.lbl_status.setObjectName("SettingHint")
        self.lbl_status.setWordWrap(True); cl.addWidget(self.lbl_status)
        l.addWidget(card)
        self._refresh_controls(force=True)

    # ---------------- Pistas ----------------
    def select_track(self, key: str):
        """Abre esa pista (p. ej. desde el botón EQ de un canal o la página Micrófono)."""
        if key in self._tracks:
            self._set_current(key)
        else:
            self._wanted = key          # aún no llegó en el estado: al llegar

    def _set_current(self, key: str):
        self._current = key; self._wanted = None
        self._update_status()
        i = self.track.findData(key)
        if i >= 0 and i != self.track.currentIndex():
            self.track.blockSignals(True); self.track.setCurrentIndex(i)
            self.track.blockSignals(False)
        self._refresh_controls(force=True)

    def _on_track(self, i: int):
        key = self.track.itemData(i)
        if key: self._set_current(key)

    def _cur(self) -> Optional[dict]:
        return self._tracks.get(self._current)

    def _mode(self) -> str:
        c = self._cur()
        return c["eq_mode"] if c else "simple"

    # ---------------- Cambios del usuario ----------------
    def _send(self, changes: dict):
        self._last_user = time.time()
        c = self._cur()
        if c is None: return
        c.update(changes)
        if self._current == MIC: self.mic_changed.emit(dict(changes))
        else: self.channel_eq_requested.emit(self._current, dict(changes))

    def _on_mode(self, idx: int):
        c = self._cur()
        if c is None: return
        mode = "pro" if idx == 1 else "simple"
        if mode == c["eq_mode"]: return
        changes = {"eq_mode": mode}
        # Primera vez en profesional: parte de lo que ya sonaba en simple
        if mode == "pro" and eq_is_flat(c["eq_pro"]) and not eq_is_flat(c["eq"]):
            changes["eq_pro"] = simple_to_pro(c["eq"])
        self._send(changes)
        self._refresh_controls(force=True)

    def _gains_from_controls(self) -> list:
        if self._mode() == "pro": return [float(b.value()) for b in self.bands]
        return [float(s.value()) for s in self.simple]

    def _preview(self):
        """Mientras arrastras: la curva sigue al mando."""
        self.curve.set_eq(self._gains_from_controls())

    def _emit_gains(self):
        vals = self._gains_from_controls()
        self._send({"eq_pro": vals} if self._mode() == "pro" else {"eq": vals})
        self.curve.set_eq(vals)
        self._select_preset(vals)

    def _presets(self):
        mic = self._current == MIC
        if self._mode() == "pro": return MIC_PRO if mic else CHANNEL_PRO
        return MIC_SIMPLE if mic else CHANNEL_SIMPLE

    def _on_preset(self, idx: int):
        presets = self._presets()
        if 0 <= idx < len(presets): self._apply_gains(presets[idx][1])

    def _apply_gains(self, gains):
        """Un estilo o «Restablecer» (gains=None: todo a 0)."""
        if self._cur() is None: return
        pro = self._mode() == "pro"
        vals = [float(g) for g in (gains or [0] * (len(PRO_FREQS) if pro else 3))]
        for w, g in zip(self.bands if pro else self.simple, vals): w.set_value(g, force=True)
        self._send({"eq_pro": vals} if pro else {"eq": vals})
        self.curve.set_eq(vals)
        self._select_preset(vals)

    def _select_preset(self, vals):
        presets = self._presets()
        idx = next((i for i, (_n, eq) in enumerate(presets)
                    if [float(g) for g in eq] == [float(v) for v in vals]), len(presets))
        if idx != self.presets.currentIndex() and not self.presets.view().isVisible():
            self.presets.setCurrentIndex(idx)

    # ---------------- Pintar el estado ----------------
    def _apply_enabled(self):
        enabled = self._cur() is not None and self._supported
        for w in (self.btn_simple, self.btn_pro, self.presets, self.btn_reset, self.stack):
            if w.isEnabled() != enabled: w.setEnabled(enabled)

    def _refresh_controls(self, force: bool = False):
        c = self._cur()
        self._apply_enabled()
        if c is None:
            self.curve.set_eq([0, 0, 0]); return
        pro = c["eq_mode"] == "pro"
        (self.btn_pro if pro else self.btn_simple).setChecked(True)
        self.stack.setCurrentIndex(1 if pro else 0)
        self.lbl_mode.setText(
            tr("Profesional: diez bandas, de los graves (izquierda) a los agudos (derecha). "
               "Los ajustes del modo simple se guardan aparte.") if pro else
            tr("Simple: graves, medios y agudos. Si quieres afinar más, prueba el modo "
               "profesional."))
        self.lbl_tip.setVisible(pro)
        names = [tr(n) for n, _g in self._presets()] + [tr("Personalizado")]
        if [self.presets.itemText(i) for i in range(self.presets.count())] != names \
                and not self.presets.view().isVisible():
            self.presets.blockSignals(True)
            self.presets.clear(); self.presets.addItems(names)
            self.presets.blockSignals(False)
        gains = c["eq_pro"] if pro else c["eq"]
        for w, g in zip(self.bands if pro else self.simple, gains): w.set_value(g, force=force)
        if force or not self._busy():
            self.curve.set_eq(gains)
            self._select_preset(gains)

    def _update_status(self):
        c = self._cur() or {}
        if not self._supported:
            txt = tr("Necesita PipeWire (con pw-cli) para ecualizar.")
        elif c.get("failed"):
            txt = tr("⚠️  El filtro de este canal ha fallado y ahora suena sin ecualizar. "
                     "Mueve cualquier banda para volver a probar.")
        elif c.get("mic_off"):
            txt = tr("KORVEX Mic está desactivado: estos ajustes se aplicarán cuando lo "
                     "actives en la sección Micrófono.")
        else:
            txt = ""
        if self.lbl_status.text() != txt: self.lbl_status.setText(txt)
        self.lbl_status.setVisible(bool(txt))

    def _busy(self) -> bool:
        return time.time() - self._last_user < 1.5 or \
            any(b.busy() for b in self.bands) or \
            any(s.slider.isSliderDown() for s in self.simple)

    @pyqtSlot(object)
    def on_state_updated(self, state):
        tracks: Dict[str, dict] = {}
        for sn in state.channel_order:
            ci = state.channels.get(sn)
            if ci is None: continue
            tracks[sn] = {"name": ci.name, "eq": clean_eq(ci.eq),
                          "eq_pro": clean_eq_pro(getattr(ci, "eq_pro", None)),
                          "eq_mode": clean_eq_mode(getattr(ci, "eq_mode", "simple")),
                          "failed": bool(getattr(ci, "eq_failed", False))}
        # El micro siempre aparece: se puede dejar ajustado antes de activar KORVEX Mic
        m = state.mic or {}
        tracks[MIC] = {"name": tr("🎙️  Micrófono (KORVEX Mic)"), "eq": clean_eq(m.get("eq")),
                       "eq_pro": clean_eq_pro(m.get("eq_pro")),
                       "eq_mode": clean_eq_mode(m.get("eq_mode")),
                       "mic_off": not m.get("enabled")}
        busy = self._busy()
        if busy and self._current in tracks and self._current in self._tracks:
            tracks[self._current] = self._tracks[self._current]   # manda lo que tocas
        self._tracks = tracks
        if not self.track.view().isVisible():
            items = [(t["name"], k) for k, t in tracks.items()]
            cur = [(self.track.itemText(i), self.track.itemData(i))
                   for i in range(self.track.count())]
            if cur != items:
                self.track.blockSignals(True)
                self.track.clear()
                for name, k in items: self.track.addItem(name, k)
                self.track.blockSignals(False)
        if self._wanted in tracks: self._current = self._wanted; self._wanted = None
        if self._current not in tracks:
            self._current = next(iter(tracks), "")
        i = self.track.findData(self._current)
        if i >= 0 and i != self.track.currentIndex() and not self.track.view().isVisible():
            self.track.blockSignals(True); self.track.setCurrentIndex(i)
            self.track.blockSignals(False)
        self._supported = bool(state.fx_supported)
        self._update_status()
        if not busy: self._refresh_controls()
        else: self._apply_enabled()
