"""Controles reutilizables: vúmetro, deslizadores y protección de la rueda."""

import time
from typing import Optional

from PyQt6.QtCore import QObject, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QLinearGradient, QPainter
from PyQt6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QSizePolicy, QSlider, QVBoxLayout, QWidget,
)

from korvex.ui.style import DANGER, SUCCESS, TRANSPARENT


class _WheelGuard(QObject):
    """Evita que la rueda del ratón cambie un desplegable (o una barra de
    volumen de la tabla de apps) al pasar por encima: al hacer scroll en la
    tabla se movían apps de canal, y en Salida Maestra se cambiaba el
    dispositivo sin querer. El evento se pasa al contenedor para que el
    scroll siga funcionando."""
    def eventFilter(self, obj, event):
        if event.type() == event.Type.Wheel and (
                (isinstance(obj, QComboBox) and not obj.view().isVisible())
                or isinstance(obj, QSlider)):
            event.ignore()
            return True
        return False

_wheel_guard: Optional[_WheelGuard] = None

class _MarginFitter(QObject):
    def __init__(self, layout, parent):
        super().__init__(parent); self._layout = layout

    def eventFilter(self, obj, ev):
        if ev.type() == ev.Type.Resize:
            m = 40 if obj.width() >= 760 else 20
            try:
                if self._layout.contentsMargins().left() != m:
                    self._layout.setContentsMargins(m, 40, m, 40)
            except RuntimeError:            # la página se está destruyendo
                pass
        return False


def fit_margins(scroll, layout):
    """Márgenes laterales de una página: 40 px y, en una ventana estrecha
    (media pantalla, portátil pequeño), 20 px para que quepa sin cortarse."""
    scroll.viewport().installEventFilter(_MarginFitter(layout, scroll))


def no_wheel(widget):
    global _wheel_guard
    if _wheel_guard is None: _wheel_guard = _WheelGuard()
    widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    widget.installEventFilter(_wheel_guard)
    return widget

class PeakMeter(QWidget):
    def __init__(self, parent=None, width=6, horizontal=False):
        super().__init__(parent)
        self._horizontal = horizontal
        if horizontal:
            self.setFixedHeight(width)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        else:
            self.setFixedWidth(width)
            self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._level = 0.0

    def set_level(self, level: float):
        new = max(0.0, min(1.0, level))
        if abs(new - self._level) > 0.002:
            self._level = new
            self.update()

    def paintEvent(self, event):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.rect(); p.fillRect(r, QColor(0, 0, 0, 120))
        if self._horizontal:
            w = int(r.width() * self._level)
            if w > 0:
                g = QLinearGradient(r.left(), 0, r.right(), 0)
                g.setColorAt(0.0, QColor(SUCCESS)); g.setColorAt(0.7, QColor("#F5C451"))
                g.setColorAt(1.0, QColor(DANGER))
                p.setBrush(QBrush(g)); p.setPen(Qt.PenStyle.NoPen)
                p.drawRoundedRect(0, 0, w, r.height(), 2, 2)
            return
        h = int(r.height() * self._level)
        if h > 0:
            g = QLinearGradient(0, r.bottom(), 0, r.top())
            g.setColorAt(0.0, QColor(SUCCESS)); g.setColorAt(0.7, QColor("#F5C451"))
            g.setColorAt(1.0, QColor(DANGER))
            p.setBrush(QBrush(g)); p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(0, r.bottom() - h, r.width(), h, 3, 3)

class LabeledSlider(QWidget):
    """Fila «Etiqueta ━━━●━━ 80 %» que avisa al soltar (no en cada píxel)."""
    committed = pyqtSignal(int)

    def __init__(self, label: str, lo: int, hi: int, step: int, unit: str,
                 live: bool = False, signed: bool = False, stretch: bool = True):
        super().__init__()
        self._step, self._unit, self._signed = step, unit, signed
        self._last_user = 0.0
        # live: también avisa mientras arrastras (como mucho cada 120 ms)
        self._live_timer: Optional[QTimer] = None
        if live:
            self._live_timer = QTimer(self); self._live_timer.setSingleShot(True)
            self._live_timer.setInterval(120); self._live_timer.timeout.connect(self._commit)
        self.setStyleSheet(TRANSPARENT)
        row = QHBoxLayout(self); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(12)
        lbl = QLabel(label); lbl.setObjectName("SettingHint"); lbl.setFixedWidth(70)
        self.slider = no_wheel(QSlider(Qt.Orientation.Horizontal))
        self.slider.setObjectName("AppFader")
        self.slider.setAccessibleName(label)          # lectores de pantalla
        self.slider.setRange(lo // step, hi // step); self.slider.setMaximumWidth(340)
        self.value_lbl = QLabel(""); self.value_lbl.setObjectName("AppVolValue")
        self.value_lbl.setFixedWidth(60)
        row.addWidget(lbl); row.addWidget(self.slider, 1); row.addWidget(self.value_lbl)
        if stretch: row.addStretch()
        else: self.slider.setMinimumWidth(160)     # 340 si cabe (sizeHint), menos si no
        self._wide = not stretch
        self.slider.valueChanged.connect(self._on_changed)
        self.slider.sliderReleased.connect(self._commit)

    def sizeHint(self):
        hint = super().sizeHint()
        if self._wide:      # como el antiguo ancho fijo de 340 px, si hay sitio
            hint.setWidth(hint.width() + 340 - max(self.slider.sizeHint().width(),
                                                     self.slider.minimumWidth()))
        return hint

    def _fmt(self, v: int) -> str:
        n = v * self._step
        return f"{n:+d} {self._unit}" if self._signed and n else f"{n} {self._unit}"

    def _on_changed(self, v):
        self._last_user = time.time()
        self.value_lbl.setText(self._fmt(v))
        if not self.slider.isSliderDown(): self._commit()
        elif self._live_timer is not None and not self._live_timer.isActive():
            self._live_timer.start()

    def _commit(self):
        self._last_user = time.time()
        self.committed.emit(self.slider.value() * self._step)

    def set_value(self, value, force: bool = False):
        if not force and (self.slider.isSliderDown() or time.time() - self._last_user < 1.5):
            return
        v = int(round(value / self._step))
        if v != self.slider.value():
            self.slider.blockSignals(True); self.slider.setValue(v); self.slider.blockSignals(False)
        self.value_lbl.setText(self._fmt(v))

    def value(self) -> int:
        return self.slider.value() * self._step


class AppVolumeWidget(QWidget):
    """Barra de volumen de una app con su vúmetro debajo y el porcentaje."""
    volume_changed = pyqtSignal(str, int)

    def __init__(self, app_key: str, volume: int):
        super().__init__()
        self.app_key = app_key
        self._dragging = False
        self._last_user_change = 0.0
        self._muted = False
        self._to_emit: Optional[int] = None
        self._emit_timer = QTimer(self); self._emit_timer.setSingleShot(True)
        self._emit_timer.setInterval(30); self._emit_timer.timeout.connect(self._flush)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(TRANSPARENT)
        row = QHBoxLayout(self); row.setContentsMargins(8, 0, 4, 0); row.setSpacing(10)
        col = QVBoxLayout(); col.setContentsMargins(0, 0, 0, 0); col.setSpacing(4)
        col.addStretch(1)
        self.slider = no_wheel(QSlider(Qt.Orientation.Horizontal))
        self.slider.setObjectName("AppFader")
        self.slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.slider.setRange(0, 100); self.slider.setValue(volume)
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider.sliderPressed.connect(lambda: setattr(self, "_dragging", True))
        self.slider.sliderReleased.connect(self._on_released)
        self.slider.valueChanged.connect(self._on_moved)
        self.meter = PeakMeter(width=4, horizontal=True)
        col.addWidget(self.slider); col.addWidget(self.meter)
        col.addStretch(1)
        row.addLayout(col, 1)
        self.lbl = QLabel(f"{volume}%"); self.lbl.setObjectName("AppVolValue")
        self.lbl.setFixedWidth(38)
        self.lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.lbl)

    def _on_moved(self, v):
        self._last_user_change = time.time()
        self.lbl.setText(f"{v}%")
        self._to_emit = v
        if not self._emit_timer.isActive(): self._emit_timer.start()

    def _on_released(self):
        self._dragging = False; self._last_user_change = time.time()
        self._flush()

    def _flush(self):
        self._emit_timer.stop()
        if self._to_emit is not None:
            v, self._to_emit = self._to_emit, None
            self.volume_changed.emit(self.app_key, v)

    def update_volume(self, volume: int, muted: bool):
        self._muted = muted
        if muted: self.meter.set_level(0.0)
        # Mientras lo mueves (y un segundo después) manda tu mano, no el sondeo
        if self._dragging or time.time() - self._last_user_change < 1.0: return
        # La barra llega al 100 %; si la app está más alta (pavucontrol permite
        # hasta el 150 %) el número muestra el valor real
        if self.slider.value() != min(volume, 100):
            self.slider.blockSignals(True); self.slider.setValue(min(volume, 100))
            self.slider.blockSignals(False)
        if self.lbl.text() != f"{volume}%":
            self.lbl.setText(f"{volume}%")

    def set_peak(self, level: float):
        self.meter.set_level(0.0 if self._muted else level)
