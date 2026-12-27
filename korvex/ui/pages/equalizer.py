"""Página Ecualizador: elige una pista (un canal o el micro) y ajústala con el
ecualizador simple (graves / medios / agudos) o el profesional (10 bandas)."""

import time
from typing import Dict, List, Optional

from PyQt6.QtCore import QPointF, QRectF, QTimer, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton,
    QScrollArea, QSizePolicy, QSlider, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

from korvex.audio.eqmath import log_freqs, response_db, simple_to_pro
from korvex.audio.filters import (
    EQ_MAX_DB, PRO_FREQS, clean_eq, clean_eq_mode, clean_eq_pro, eq_is_flat,
)
from korvex.audio import spectrum
from korvex.i18n import N_, tr
from korvex.prefs import load_ui_prefs, save_ui_prefs
from korvex.ui.style import ACCENT, BORDER, TEXT_MUTED, TRANSPARENT
from korvex.ui.widgets import LabeledSlider, no_wheel, fit_margins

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
                  (N_("Menos graves"), [-6, 1, 0]))
CHANNEL_PRO = (
    (N_("Plano"), [0, 0, 0, 0, 0, 0, 0, 0, 0, 0]),
    (N_("Más graves"), [6, 5, 4, 2, 0, 0, 0, 0, 0, 0]),
    (N_("Más agudos"), [0, 0, 0, 0, 0, 0, 1, 3, 5, 6]),
    (N_("Música (graves y agudos)"), [4, 3, 1, 0, -1, -1, 0, 2, 3, 4]),
    (N_("Voces más claras"), [-2, -2, -1, 0, 1, 2, 4, 4, 2, 0]),
    (N_("Juegos (pasos y detalles)"), [-1, 0, 0, -1, -1, 0, 2, 4, 3, 1]),
    (N_("Menos graves"), [-6, -5, -3, -1, 0, 1, 1, 0, 0, 0]),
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
        self._bypass = False                 # «Comparar»: la curva no se aplica
        # Analizador: lo que entra (dBFS por zona) y cómo queda con el EQ
        self._spec_freqs = spectrum.band_freqs()
        self._spec: Optional[List[float]] = None
        self._spec_resp = [0.0] * len(self._spec_freqs)

    def set_eq(self, eq: list, bypass: bool = False):
        eq = list(eq)
        self._curve = response_db(eq, self._freqs)
        self._markers = list(zip(PRO_FREQS, eq)) if len(eq) == len(PRO_FREQS) else []
        self._bypass = bypass
        self._spec_resp = [0.0] * len(self._spec_freqs) if bypass or eq_is_flat(eq) \
            else response_db(eq, self._spec_freqs)
        self.update()

    def set_spectrum(self, bands: Optional[List[float]]):
        """Nivel de cada zona (dBFS) o None para quitar el analizador."""
        if bands is not None and len(bands) != len(self._spec_freqs): return
        self._spec = bands
        self.update()

    SPEC_LO, SPEC_HI = -90.0, -6.0           # escala del analizador (dBFS)

    def _ys(self, r: QRectF, dbfs: float) -> float:
        t = (max(self.SPEC_LO, min(self.SPEC_HI, dbfs)) - self.SPEC_LO) / (self.SPEC_HI - self.SPEC_LO)
        return r.bottom() - t * r.height()

    def _draw_spectrum(self, p: QPainter, r: QRectF):
        xs = [self._x(r, f) for f in self._spec_freqs]
        pre = QPainterPath(); pre.moveTo(xs[0], r.bottom())
        for x, v in zip(xs, self._spec): pre.lineTo(x, self._ys(r, v))
        pre.lineTo(xs[-1], r.bottom()); pre.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(255, 255, 255, 26)); p.drawPath(pre)
        if any(abs(v) > 0.05 for v in self._spec_resp):
            post = QPainterPath()
            for i, (x, v, g) in enumerate(zip(xs, self._spec, self._spec_resp)):
                pt = QPointF(x, self._ys(r, v + g))
                if i == 0: post.moveTo(pt)
                else: post.lineTo(pt)
            pen = QPen(QColor(255, 255, 255, 110)); pen.setWidthF(1.3)
            p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush); p.drawPath(post)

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
        if self._spec is not None:
            p.save(); p.setClipRect(r); self._draw_spectrum(p, r); p.restore()
        path = QPainterPath()
        pts = [QPointF(self._x(r, f), self._y(r, db)) for f, db in zip(self._freqs, self._curve)]
        path.moveTo(pts[0])
        for pt in pts[1:]: path.lineTo(pt)
        fill = QPainterPath(path)
        y0 = self._y(r, 0)
        fill.lineTo(pts[-1].x(), y0); fill.lineTo(pts[0].x(), y0); fill.closeSubpath()
        accent = QColor(ACCENT)
        if self._bypass: accent.setAlpha(110)          # comparando: no se aplica
        dim = QColor(accent); dim.setAlpha(18 if self._bypass else 45)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(dim); p.drawPath(fill)
        pen = QPen(accent); pen.setWidthF(2.2)
        if self._bypass: pen.setStyle(Qt.PenStyle.DashLine)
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
        self.setStyleSheet(TRANSPARENT)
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
    channel_eq_requested = pyqtSignal(str, dict)   # (canal, {"eq"/"eq_pro"/"eq_mode"/"night": …})
    mic_changed = pyqtSignal(dict)
    eq_bypass_requested = pyqtSignal(str, bool)    # «Comparar»: (canal o "mic", quitar EQ)
    analyzer_changed = pyqtSignal()                # cambió qué pista analizar (o si se analiza)

    def __init__(self):
        super().__init__()
        self._tracks: Dict[str, dict] = {}     # clave -> {"name", "eq", "eq_pro", "eq_mode"}
        self._current: str = ""
        self._wanted: Optional[str] = None     # pista pedida desde otra página
        self._supported = True
        self._last_user = 0.0
        self._copied_at = 0.0
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        # Si la ventana es más estrecha que el contenido, barra en vez de cortarlo
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        body = QWidget(); scroll.setWidget(body); outer.addWidget(scroll)
        l = QVBoxLayout(body); l.setContentsMargins(40, 40, 40, 40); l.setSpacing(18)
        fit_margins(scroll, l)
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
        self.track.setMinimumWidth(140)
        self.track.activated.connect(self._on_track)
        row.addWidget(lt); row.addWidget(self.track); row.addSpacing(8)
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
        # Comparar: quita el EQ mientras esté pulsado, para oír la diferencia
        self.btn_compare = QPushButton(tr("🎧  Comparar")); self.btn_compare.setObjectName("ModeBtn")
        self.btn_compare.setCheckable(True); self.btn_compare.setFixedHeight(34)
        self.btn_compare.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_compare.setToolTip(tr("Quita el ecualizador mientras esté pulsado, para oír la "
                                       "diferencia. No se pierde ningún ajuste."))
        self.btn_compare.toggled.connect(self._on_compare)
        row.addWidget(self.btn_compare)
        cl.addLayout(row)
        self.lbl_mode = QLabel(""); self.lbl_mode.setObjectName("SettingHint")
        self.lbl_mode.setWordWrap(True); cl.addWidget(self.lbl_mode)

        # ---- Curva ----
        self.curve = EqCurve(); cl.addWidget(self.curve)

        # ---- Estilo + restablecer ----
        prow = QHBoxLayout(); prow.setSpacing(12)
        lp = QLabel(tr("Estilo")); lp.setObjectName("SettingHint")
        self.presets = no_wheel(QComboBox()); self.presets.setMinimumWidth(170)
        self.presets.activated.connect(self._on_preset)
        # Analizador (desactivado de fábrica, como todo lo opcional)
        self.chk_analyzer = QCheckBox(tr("Ver el sonido en vivo"))
        self.chk_analyzer.setToolTip(tr("Dibuja detrás de la curva lo que está sonando: la "
                                        "zona gris es lo que entra y la línea, cómo queda "
                                        "con el ecualizador."))
        self.chk_analyzer.setChecked(load_ui_prefs()["eq_analyzer"] and spectrum.available())
        self.chk_analyzer.setVisible(spectrum.available())
        self.chk_analyzer.toggled.connect(self._on_analyzer)
        # Más opciones en un menú, para no llenar la página de botones
        self.btn_more = QToolButton(); self.btn_more.setObjectName("MoreBtn")
        self.btn_more.setText("⋯"); self.btn_more.setToolTip(tr("Más opciones"))
        self.btn_more.setAccessibleName(tr("Más opciones"))
        self.btn_more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.more_menu = QMenu(self.btn_more)
        self.act_reset = self.more_menu.addAction(tr("Restablecer (todo a 0)"))
        self.act_reset.triggered.connect(lambda: self._apply_gains(None))
        self.copy_menu = self.more_menu.addMenu(tr("Copiar este ajuste a"))
        self.more_menu.aboutToShow.connect(self._fill_copy_menu)
        self.btn_more.setMenu(self.more_menu)
        prow.addWidget(lp); prow.addWidget(self.presets); prow.addStretch()
        prow.addWidget(self.chk_analyzer); prow.addSpacing(8); prow.addWidget(self.btn_more)
        cl.addLayout(prow)

        # ---- Mandos ----
        self.stack = QStackedWidget(); self.stack.setStyleSheet(TRANSPARENT)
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
        # ---- Modo noche (canales) / compresor de voz (micro): desactivados de fábrica ----
        self.chk_dyn = QCheckBox(""); self.chk_dyn.toggled.connect(self._on_dyn)
        self.lbl_dyn = QLabel(""); self.lbl_dyn.setObjectName("SettingHint")
        self.lbl_dyn.setWordWrap(True); self.lbl_dyn.setContentsMargins(32, 0, 0, 0)
        cl.addWidget(self.chk_dyn); cl.addWidget(self.lbl_dyn)
        self._dyn_supported = True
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
        if key != self._current: self._end_compare()
        self._current = key; self._wanted = None
        self._update_status()
        self.analyzer_changed.emit()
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
    @staticmethod
    def _worker_key(key: str) -> str:
        return "mic" if key == MIC else key

    def _end_compare(self):
        """Al tocar el EQ, cambiar de pista o salir de la página, la
        comparación se termina (si no, se olvidaría con el EQ quitado)."""
        if self.btn_compare.isChecked() and self._current:
            self.btn_compare.blockSignals(True); self.btn_compare.setChecked(False)
            self.btn_compare.blockSignals(False)
            self.eq_bypass_requested.emit(self._worker_key(self._current), False)
            c = self._cur()
            if c is not None: c["bypass"] = False
            self._last_user = time.time()

    def _on_compare(self, on: bool):
        c = self._cur()
        if c is None: return
        c["bypass"] = on; self._last_user = time.time()
        self.eq_bypass_requested.emit(self._worker_key(self._current), on)
        self.curve.set_eq(self._gains_from_controls(), on)

    def hideEvent(self, event):
        super().hideEvent(event)
        # (puede llegar mientras Qt destruye la página, ya sin sus botones)
        if getattr(self, "btn_compare", None) is not None: self._end_compare()

    def _on_dyn(self, on: bool):
        if self._cur() is None: return
        self._send({"comp": on} if self._current == MIC else {"night": on})

    def _on_analyzer(self, on: bool):
        prefs = load_ui_prefs(); prefs["eq_analyzer"] = bool(on); save_ui_prefs(prefs)
        if not on: self.curve.set_spectrum(None)
        self.analyzer_changed.emit()

    def spectrum_key(self) -> str:
        """Pista que debe analizar el motor ("" = ninguna)."""
        if not (self.chk_analyzer.isChecked() and self._supported and self._cur()): return ""
        return self._worker_key(self._current)

    @pyqtSlot(list)
    def on_spectrum(self, bands: list):
        if self.chk_analyzer.isChecked() and self.isVisible(): self.curve.set_spectrum(bands)

    def _fill_copy_menu(self):
        self.copy_menu.clear()
        others = [(k, t["name"]) for k, t in self._tracks.items() if k != self._current]
        for k, name in others:
            act = self.copy_menu.addAction(name)
            act.triggered.connect(lambda _c=False, key=k: self._copy_to(key))
        self.copy_menu.setEnabled(bool(others) and self._cur() is not None)

    def _copy_to(self, key: str):
        """Copia los dos ecualizadores (y el modo que suena) a otra pista."""
        c, dst = self._cur(), self._tracks.get(key)
        if c is None or dst is None: return
        changes = {"eq": list(c["eq"]), "eq_pro": list(c["eq_pro"]), "eq_mode": c["eq_mode"]}
        dst.update(changes)
        if key == MIC: self.mic_changed.emit(dict(changes))
        else: self.channel_eq_requested.emit(key, dict(changes))
        self.lbl_status.setText(tr("✓  Copiado a «{name}».", name=dst["name"]))
        self.lbl_status.setVisible(True)
        self._copied_at = time.time()

    def _send(self, changes: dict):
        if {"eq", "eq_pro", "eq_mode"} & set(changes): self._end_compare()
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
        self.curve.set_eq(self._gains_from_controls(), self.btn_compare.isChecked())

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
        c = self._cur()
        enabled = c is not None and self._supported
        for w in (self.btn_simple, self.btn_pro, self.presets, self.btn_more, self.stack):
            if w.isEnabled() != enabled: w.setEnabled(enabled)
        # Comparar solo tiene sentido si hay algo ecualizado
        has_eq = enabled and not eq_is_flat(c["eq_pro"] if c["eq_mode"] == "pro" else c["eq"])
        can = has_eq or self.btn_compare.isChecked()
        if self.btn_compare.isEnabled() != can: self.btn_compare.setEnabled(can)
        dyn = enabled and self._dyn_supported
        if self.chk_dyn.isEnabled() != dyn: self.chk_dyn.setEnabled(dyn)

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
        mic = self._current == MIC
        self.chk_dyn.setText(tr("🗜️  Compresor de voz") if mic else tr("🌙  Modo noche"))
        self.lbl_dyn.setText(
            (tr("Tu voz llega siempre al mismo nivel, hables flojo o fuerte.") if mic else
             tr("Iguala el volumen: baja las explosiones y los gritos y sube los diálogos. "
                "Ideal de noche o con el volumen bajo."))
            if self._dyn_supported else tr("Necesita el paquete swh-plugins."))
        dyn_on = bool(c.get("comp" if mic else "night"))
        if self.chk_dyn.isChecked() != dyn_on:
            self.chk_dyn.blockSignals(True); self.chk_dyn.setChecked(dyn_on)
            self.chk_dyn.blockSignals(False)
        bypass = bool(c.get("bypass"))
        if self.btn_compare.isChecked() != bypass:
            self.btn_compare.blockSignals(True); self.btn_compare.setChecked(bypass)
            self.btn_compare.blockSignals(False)
        if force or not self._busy():
            self.curve.set_eq(gains, bypass)
            self._select_preset(gains)

    def _update_status(self):
        if time.time() - self._copied_at < 3.0: return   # «✓ Copiado a …» se ve un momento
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
                          "failed": bool(getattr(ci, "eq_failed", False)),
                          "bypass": bool(getattr(ci, "eq_bypass", False)),
                          "night": bool(getattr(ci, "night", False))}
        # El micro siempre aparece: se puede dejar ajustado antes de activar KORVEX Mic
        m = state.mic or {}
        tracks[MIC] = {"name": tr("🎙️  Micrófono (KORVEX Mic)"), "eq": clean_eq(m.get("eq")),
                       "eq_pro": clean_eq_pro(m.get("eq_pro")),
                       "eq_mode": clean_eq_mode(m.get("eq_mode")),
                       "mic_off": not m.get("enabled"),
                       "bypass": bool(m.get("eq_bypass")), "comp": bool(m.get("comp"))}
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
        new = self._current
        if self._wanted in tracks: new = self._wanted; self._wanted = None
        if new not in tracks: new = next(iter(tracks), "")
        if new != self._current:
            self._end_compare()
            self._current = new
            self.analyzer_changed.emit()
        i = self.track.findData(self._current)
        if i >= 0 and i != self.track.currentIndex() and not self.track.view().isVisible():
            self.track.blockSignals(True); self.track.setCurrentIndex(i)
            self.track.blockSignals(False)
        self._supported = bool(state.fx_supported)
        self._dyn_supported = bool(getattr(state, "dynamics_supported", False))
        self._update_status()
        if not busy: self._refresh_controls()
        else: self._apply_enabled()
