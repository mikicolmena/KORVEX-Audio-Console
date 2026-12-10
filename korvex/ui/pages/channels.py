"""Página Mezclador: una tira por canal (fader, vúmetro, mute, EQ)."""

import time
from typing import Dict, List, Optional

from PyQt6.QtCore import QObject, QTimer, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QInputDialog, QLabel, QPushButton,
    QScrollArea, QSizePolicy, QSlider, QVBoxLayout, QWidget,
)

from korvex.audio.filters import PRO_FREQS, eq_is_flat
from korvex.audio.models import ChannelInfo
from korvex.i18n import tr
from korvex.ui.dialogs import AddChannelDialog, DeleteConfirmDialog
from korvex.ui.style import BORDER, STRIP_HEADER_H, STRIP_MAX_W, STRIP_MIN_H, STRIP_MIN_W
from korvex.ui.widgets import PeakMeter


class ChannelStrip(QFrame):
    volume_changed = pyqtSignal(str, int)
    mute_toggled = pyqtSignal(str)
    eq_requested = pyqtSignal(str)
    rename_requested = pyqtSignal(str, str)
    delete_requested = pyqtSignal(str)
    move_requested = pyqtSignal(str, int)      # -1 izquierda, +1 derecha (teclado)

    def __init__(self, info: ChannelInfo):
        super().__init__()
        self.setObjectName("ChannelStrip")
        self.sink_name = info.sink_name
        self.is_system = info.is_system
        self._current_name = info.name
        self._last_volume = info.volume
        self._dragging = False
        self._last_user_change = 0.0
        self._pending_volume: Optional[int] = None
        # Agrupa los cambios del fader: como mucho un envío al worker cada 30 ms
        self._emit_timer = QTimer(self)
        self._emit_timer.setSingleShot(True)
        self._emit_timer.setInterval(30)
        self._emit_timer.timeout.connect(self._flush_volume)
        self._volume_to_emit: Optional[int] = None
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(STRIP_MIN_H)
        self._build_ui(info)
        self._apply_dynamic_width(info.name)

    def _compute_width(self, name: str) -> int:
        fm = self.lbl_name.fontMetrics()
        text_w = fm.horizontalAdvance(name)
        buttons_w = 0 if self.is_system else 50
        # Con el botón EQ al lado, MUTE necesita sitio para «MUTED»
        min_w = STRIP_MIN_W + 24 if getattr(self, "_eq_visible", False) else STRIP_MIN_W
        return max(min_w, min(STRIP_MAX_W, text_w + 24 + buttons_w + 12))

    def _apply_dynamic_width(self, name: str):
        w = self._compute_width(name)
        self.setFixedWidth(w)
        fm = self.lbl_name.fontMetrics()
        buttons_w = 0 if self.is_system else 50
        avail = w - 24 - buttons_w - 4
        self.lbl_name.setText(fm.elidedText(name, Qt.TextElideMode.ElideRight, avail))

    def _build_ui(self, info):
        root = QVBoxLayout(self); root.setContentsMargins(12, 14, 12, 14); root.setSpacing(8)
        header_wrap = QWidget()
        header_wrap.setFixedHeight(STRIP_HEADER_H)
        header_wrap.setStyleSheet("background: transparent;")
        header = QHBoxLayout(header_wrap)
        header.setContentsMargins(0, 0, 0, 0); header.setSpacing(4)

        self.lbl_name = QLabel(info.name)
        self.lbl_name.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_name.setProperty("system", info.is_system)
        self.lbl_name.setToolTip(self._tooltip(info.name))
        self.lbl_name.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.drag_handle = header_wrap   # se arrastra por la cabecera (ver ChannelsPage)
        if not self.is_system:
            header.addStretch(1)
            header.addWidget(self.lbl_name)
            header.addStretch(1)
            b1 = QPushButton("✎"); b1.setObjectName("IconBtn"); b1.setFixedSize(22, 22)
            b1.setCursor(Qt.CursorShape.PointingHandCursor)
            b1.clicked.connect(self._ask_rename); header.addWidget(b1)
            b2 = QPushButton("×"); b2.setObjectName("IconBtnDanger"); b2.setFixedSize(22, 22)
            b2.setCursor(Qt.CursorShape.PointingHandCursor)
            b2.clicked.connect(self._ask_delete); header.addWidget(b2)
            header_wrap.setCursor(Qt.CursorShape.OpenHandCursor)
            # Sin ratón: Alt+← / Alt+→ con el canal seleccionado (su fader)
            for keys, step in (("Alt+Left", -1), ("Alt+Right", 1)):
                sc = QShortcut(QKeySequence(keys), self)
                sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
                sc.activated.connect(lambda step=step: self.move_requested.emit(self.sink_name, step))
        else:
            header.addWidget(self.lbl_name, 1)
        root.addWidget(header_wrap)

        # Sin forma HLine: esa la pinta el estilo con el color del texto (salía
        # blanca); así se ve el gris de los bordes
        line = QFrame(); line.setFrameShape(QFrame.Shape.NoFrame)
        line.setStyleSheet(f"background-color: {BORDER}; border: none;"); line.setFixedHeight(1)
        root.addWidget(line)

        fader_area = QWidget(); fader_area.setObjectName("FaderContainer")
        fader_area.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        fl = QHBoxLayout(fader_area); fl.setContentsMargins(0, 5, 0, 5); fl.setSpacing(10)
        fl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.fader = QSlider(Qt.Orientation.Vertical)
        self.fader.setObjectName("Fader")
        self.fader.setAccessibleName(tr("Volumen de {name}", name=info.name))
        if not self.is_system:
            self.fader.setAccessibleDescription(tr("Alt+← / Alt+→: cambiar el canal de sitio"))
        self.fader.setRange(0, 100)
        self.fader.setValue(info.volume)
        self.fader.setInvertedAppearance(False)
        self.fader.setFixedWidth(24)
        self.fader.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.fader.sliderPressed.connect(lambda: setattr(self, '_dragging', True))
        self.fader.sliderReleased.connect(self._on_slider_released)
        self.fader.valueChanged.connect(self._on_slider_moved)

        self.peak_meter = PeakMeter()
        fl.addWidget(self.fader); fl.addWidget(self.peak_meter)
        root.addWidget(fader_area, 1)

        self.lbl_vol = QLabel(f"{info.volume}%")
        self.lbl_vol.setObjectName("VolumeValue")
        self.lbl_vol.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.lbl_vol)

        self.btn_mute = QPushButton("MUTE"); self.btn_mute.setObjectName("MuteBtn")
        self.btn_mute.setCheckable(True); self.btn_mute.setChecked(info.mute)
        self.btn_mute.setFixedHeight(32)
        self.btn_mute.clicked.connect(lambda: self.mute_toggled.emit(self.sink_name))
        self.btn_eq = QPushButton("EQ"); self.btn_eq.setObjectName("EqBtn")
        self.btn_eq.setFixedSize(36, 32)
        self.btn_eq.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_eq.setToolTip(tr("Ecualizador del canal"))
        self.btn_eq.clicked.connect(lambda: self.eq_requested.emit(self.sink_name))
        self.btn_eq.hide()                     # se muestra si hay filtros (PipeWire)
        self._eq: list = [0.0, 0.0, 0.0]
        mrow = QHBoxLayout(); mrow.setContentsMargins(0, 0, 0, 0); mrow.setSpacing(6)
        mrow.addWidget(self.btn_mute, 1); mrow.addWidget(self.btn_eq)
        root.addLayout(mrow)

        self.update_state(info)

    def set_peak(self, level: float):
        self.peak_meter.set_level(level)

    def _on_slider_released(self):
        self._dragging = False; self._last_user_change = time.time()
        self._flush_volume()

    def _on_slider_moved(self, value):
        if value != self._last_volume:
            self._last_volume = value
            self._last_user_change = time.time()
            self._pending_volume = value
            self.lbl_vol.setText(f"{value}%")
            self._volume_to_emit = value
            if not self._emit_timer.isActive():
                self._emit_timer.start()

    def _flush_volume(self):
        self._emit_timer.stop()
        if self._volume_to_emit is not None:
            v, self._volume_to_emit = self._volume_to_emit, None
            self.volume_changed.emit(self.sink_name, v)

    def _tooltip(self, name: str) -> str:
        hint = tr("Arrastra para cambiarlo de sitio (o Alt+← / Alt+→)")
        return name if self.is_system else name + "\n" + hint

    def set_eq_state(self, eq: list, supported: bool):
        self._eq = list(eq)
        if supported != getattr(self, "_eq_visible", False):
            self._eq_visible = supported
            self.btn_eq.setVisible(supported)
            self._apply_dynamic_width(self._current_name)
        active = not eq_is_flat(eq)
        if self.btn_eq.property("active") != active:
            self.btn_eq.setProperty("active", active)
            self.btn_eq.style().unpolish(self.btn_eq); self.btn_eq.style().polish(self.btn_eq)
        if len(eq) == len(PRO_FREQS):       # ecualizador profesional
            names = [f"{f / 1000:g} kHz" if f >= 1000 else f"{int(f)} Hz" for f in PRO_FREQS]
        else:
            names = [tr("graves"), tr("medios"), tr("agudos")]
        tip = tr("Ecualizador del canal") + ("" if not active else
              tr(" (activo: {bands})", bands=", ".join(
                  f"{n} {g:+g} dB" for n, g in zip(names, eq) if g)))
        if self.btn_eq.toolTip() != tip: self.btn_eq.setToolTip(tip)

    def set_dragging(self, on: bool):
        self.setProperty("dragging", on)
        self.style().unpolish(self); self.style().polish(self)

    def _ask_rename(self):
        name, ok = QInputDialog.getText(self, tr("Renombrar"), tr("Nuevo nombre:"),
                                        text=self._current_name)
        if ok and name.strip():
            self.rename_requested.emit(self.sink_name, name.strip())

    def _ask_delete(self):
        dlg = DeleteConfirmDialog(self._current_name, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.delete_requested.emit(self.sink_name)

    def update_state(self, info: ChannelInfo):
        if self._current_name != info.name:
            self._current_name = info.name
            self.fader.setAccessibleName(tr("Volumen de {name}", name=info.name))
            self._apply_dynamic_width(info.name)
            self.lbl_name.setToolTip(self._tooltip(info.name))
        if self._pending_volume is not None:
            # Si el worker no confirma en 3 s (p. ej. estaba reconectando y el
            # cambio se perdió), se deja de esperar y el fader vuelve a mostrar
            # el volumen real en vez de quedarse congelado.
            if abs(info.volume - self._pending_volume) <= 1 or \
                    (not self._dragging and time.time() - self._last_user_change > 3.0):
                self._pending_volume = None
            else:
                self.btn_mute.blockSignals(True)
                self.btn_mute.setChecked(info.mute)
                self.btn_mute.setText("MUTED" if info.mute else "MUTE")
                self.btn_mute.blockSignals(False)
                return
        now = time.time()
        if not self._dragging and (now - self._last_user_change) > 1.0:
            if self.fader.value() != info.volume:
                self.fader.blockSignals(True)
                self.fader.setValue(info.volume)
                self.fader.blockSignals(False)
                self.lbl_vol.setText(f"{info.volume}%")
                self._last_volume = info.volume
        self.btn_mute.blockSignals(True)
        self.btn_mute.setChecked(info.mute)
        self.btn_mute.setText("MUTED" if info.mute else "MUTE")
        self.btn_mute.blockSignals(False)

class ChannelsPage(QWidget):
    add_channel_requested = pyqtSignal(str)
    reorder_requested = pyqtSignal(list)
    open_equalizer = pyqtSignal(str)        # botón EQ de una tira: ir al Ecualizador

    def __init__(self, worker):
        super().__init__()
        self.worker = worker
        self.strips: Dict[str, ChannelStrip] = {}
        self._handles: Dict[QObject, str] = {}     # cabecera -> sink del canal
        self._drag: Optional[dict] = None
        self._pending_order: Optional[List[str]] = None
        self._pending_until = 0.0
        self._build_ui()

    def _build_ui(self):
        l = QVBoxLayout(self); l.setContentsMargins(30, 30, 30, 30); l.setSpacing(20)
        header = QHBoxLayout()
        t = QLabel(tr("Mezclador de Canales")); t.setObjectName("PageTitle")
        header.addWidget(t); header.addStretch()
        b = QPushButton(tr("+ Añadir Canal")); b.setObjectName("PrimaryBtn")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(self._on_add); header.addWidget(b)
        l.addLayout(header)
        self.scroll = scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.container = container = QWidget()
        container.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.grid = QHBoxLayout(container)
        self.grid.setSpacing(16); self.grid.setContentsMargins(0, 0, 0, 0)
        self.btn_add_strip = QPushButton("+")
        self.btn_add_strip.setObjectName("AddStripBtn")
        self.btn_add_strip.setFixedWidth(STRIP_MIN_W)
        self.btn_add_strip.setMinimumHeight(STRIP_MIN_H)
        self.btn_add_strip.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.btn_add_strip.clicked.connect(self._on_add)
        self.grid.addWidget(self.btn_add_strip)
        self.grid.addStretch(1)
        scroll.setWidget(container)
        l.addWidget(scroll, 1)

    def _on_add(self):
        d = AddChannelDialog(self)
        if d.exec() == QDialog.DialogCode.Accepted:
            n = d.get_name()
            if n: self.add_channel_requested.emit(n)

    # ---------------- Orden ----------------
    def _layout_order(self) -> List[str]:
        res = []
        for i in range(self.grid.count()):
            it = self.grid.itemAt(i)
            w = it.widget() if it is not None else None
            if isinstance(w, ChannelStrip): res.append(w.sink_name)
        return res

    def _apply_order(self, ordered: List[str]):
        """Coloca las tiras en ese orden (sin destruirlas)."""
        for pos, sn in enumerate(ordered):
            w = self.strips[sn]
            if self.grid.indexOf(w) != pos:
                self.grid.removeWidget(w)
                self.grid.insertWidget(pos, w)

    def _move(self, sn: str, step: int):
        """Mueve un canal un puesto con el teclado (System sigue el primero)."""
        if self._drag and self._drag["active"]: return
        order = self._layout_order()
        movable = [o for o in order if not self.strips[o].is_system]
        if sn not in movable: return
        i = movable.index(sn); j = i + step
        if not 0 <= j < len(movable): return
        movable[i], movable[j] = movable[j], movable[i]
        new_order = [o for o in order if self.strips[o].is_system] + movable
        self._apply_order(new_order)
        self._pending_order = new_order
        self._pending_until = time.time() + 3.0
        self.reorder_requested.emit(new_order)
        self.scroll.ensureWidgetVisible(self.strips[sn])

    # ---------------- Arrastrar para reordenar ----------------
    def eventFilter(self, obj, ev):
        sn = self._handles.get(obj)
        if sn is None: return False
        t = ev.type()
        if t == ev.Type.MouseButtonPress and ev.button() == Qt.MouseButton.LeftButton:
            self._drag = {"sn": sn, "x0": ev.globalPosition().x(), "active": False}
            return True
        if t == ev.Type.MouseMove and self._drag and self._drag["sn"] == sn:
            gx = ev.globalPosition().x()
            if not self._drag["active"]:
                if abs(gx - self._drag["x0"]) < QApplication.startDragDistance():
                    return False
                self._drag["active"] = True
                self.strips[sn].set_dragging(True)
                obj.setCursor(Qt.CursorShape.ClosedHandCursor)
            self._drag_to(sn, ev.globalPosition().toPoint())
            return True
        if t == ev.Type.MouseButtonRelease and self._drag and self._drag["sn"] == sn:
            active = self._drag["active"]; self._drag = None
            if active:
                obj.setCursor(Qt.CursorShape.OpenHandCursor)
                self.strips[sn].set_dragging(False)
                order = self._layout_order()
                self._pending_order = order
                self._pending_until = time.time() + 3.0
                self.reorder_requested.emit(order)
                return True
        return False

    def _drag_to(self, sn: str, global_pos):
        x = self.container.mapFromGlobal(global_pos).x()
        order = self._layout_order()
        others = [o for o in order if o != sn]
        # System siempre el primero: se cuenta cuántos canales (no System)
        # quedan a la izquierda del cursor
        fixed = [o for o in others if self.strips[o].is_system]
        movable = [o for o in others if not self.strips[o].is_system]
        before = sum(1 for o in movable if self.strips[o].geometry().center().x() < x)
        new_order = fixed + movable[:before] + [sn] + movable[before:]
        if new_order != order:
            self._apply_order(new_order)
        # Arrastrar cerca del borde desplaza la vista (muchos canales)
        vp = self.scroll.viewport()
        vx = vp.mapFromGlobal(global_pos).x()
        bar = self.scroll.horizontalScrollBar()
        if vx < 40: bar.setValue(bar.value() - 20)
        elif vx > vp.width() - 40: bar.setValue(bar.value() + 20)

    # ---------------- Estado ----------------
    @pyqtSlot(object)
    def on_state_updated(self, state):
        current = set(state.channels.keys())
        for sn in set(self.strips) - current:
            w = self.strips.pop(sn)
            self._handles.pop(w.drag_handle, None)
            if self._drag and self._drag["sn"] == sn: self._drag = None
            w.setParent(None); w.deleteLater()
        ordered = [sn for sn in state.channel_order if sn in current]
        ordered += sorted(sn for sn in current if sn not in ordered)
        if self._pending_order is not None:
            # Recién soltado: hasta que el worker lo confirme manda el orden local
            if ordered == self._pending_order or time.time() > self._pending_until:
                self._pending_order = None
            elif set(self._pending_order) == current:
                ordered = list(self._pending_order)
        for sn in ordered:
            if sn not in self.strips:
                strip = ChannelStrip(state.channels[sn])
                strip.volume_changed.connect(self.worker.set_volume)
                strip.mute_toggled.connect(self.worker.toggle_mute)
                strip.rename_requested.connect(self.worker.rename_channel)
                strip.delete_requested.connect(self.worker.remove_channel)
                strip.eq_requested.connect(self.open_equalizer)
                if not strip.is_system:
                    strip.move_requested.connect(self._move)
                    strip.drag_handle.installEventFilter(self)
                    self._handles[strip.drag_handle] = sn
                self.strips[sn] = strip
                self.grid.insertWidget(len(self._layout_order()), strip)
        if not (self._drag and self._drag["active"]) and self._layout_order() != ordered:
            self._apply_order(ordered)
        for sn in ordered:
            self.strips[sn].update_state(state.channels[sn])
            self.strips[sn].set_eq_state(state.channels[sn].active_eq(), state.fx_supported)

    @pyqtSlot(dict)
    def on_peaks_updated(self, peaks: dict):
        for sn, level in peaks.items():
            strip = self.strips.get(sn)
            if strip: strip.set_peak(level)
