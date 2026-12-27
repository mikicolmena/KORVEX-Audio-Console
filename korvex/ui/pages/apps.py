"""Página Aplicaciones: volumen, vúmetro y canal de cada app."""

import os, time
from typing import Dict

from PyQt6.QtCore import QSize, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QBrush, QColor, QIcon
from PyQt6.QtWidgets import (
    QAbstractItemView, QComboBox, QHBoxLayout, QHeaderView, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from korvex.apps.icons import DesktopIconIndex
from korvex.i18n import N_, tr
from korvex.ui.style import ROW_HEIGHT, TEXT_MUTED, TRANSPARENT
from korvex.ui.widgets import AppVolumeWidget, no_wheel


class ProcessTable(QTableWidget):
    move_requested = pyqtSignal(str, str)   # (app_key, sink del canal)
    volume_requested = pyqtSignal(str, int)  # (app_key, volumen)
    mute_requested = pyqtSignal(str)         # app_key
    COL_ICON, COL_NAME, COL_VOL, COL_CHANNEL, COL_MUTE = range(5)
    UNROUTED_LABEL = N_("— Fuera del mezclador —")
    ENGINE_ICONS = {"chromium", "chromium-browser", "google-chrome", "chrome",
                    "electron", "org.chromium.chromium"}
    ENGINE_BINARIES = {"chromium", "chromium-browser", "chrome", "google-chrome",
                       "google-chrome-stable", "electron"}

    def __init__(self):
        super().__init__()
        self._icon_cache: Dict[str, QIcon] = {}
        self._generic_at: Dict[str, float] = {}
        self._desktop_icons = DesktopIconIndex()

        self.setColumnCount(5)
        self.setHorizontalHeaderLabels(["", tr("APLICACIÓN"), tr("VOLUMEN"), tr("CANAL DE AUDIO"), ""])
        hh = self.horizontalHeader()
        for col, width in ((self.COL_ICON, 44), (self.COL_VOL, 230),
                           (self.COL_CHANNEL, 220), (self.COL_MUTE, 100)):
            hh.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
            self.setColumnWidth(col, width)
        hh.setSectionResizeMode(self.COL_NAME, QHeaderView.ResizeMode.Stretch)
        hh.setMinimumSectionSize(40)

        self.setIconSize(QSize(24, 24))
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setShowGrid(False)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        self.verticalHeader().setMinimumSectionSize(ROW_HEIGHT)
        self.horizontalHeader().setFixedHeight(44)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.rows_map: Dict[str, int] = {}
        self.combos: Dict[str, QComboBox] = {}
        self.vol_widgets: Dict[str, AppVolumeWidget] = {}
        self.mute_btns: Dict[str, QPushButton] = {}
        # Mensaje cuando no hay ninguna app sonando (si no, la tabla vacía
        # parece rota)
        self._empty_hint = QLabel(tr("Aún no hay ninguna app con audio.\n"
                                     "Reproduce algo y aparecerá aquí."), self.viewport())
        self._empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_hint.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 10.5pt;")
        self._empty_hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    # Ancho de Volumen y Canal: el normal y el mínimo. En una ventana
    # estrecha (p. ej. media pantalla) se encogen para que el nombre de la
    # app se siga viendo; antes se quedaba en 40 px, sin nombre.
    VOL_W, VOL_MIN, CH_W, CH_MIN, NAME_MIN = 230, 140, 220, 150, 180

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._empty_hint.setGeometry(self.viewport().rect())
        self._fit_columns()

    def _fit_columns(self):
        fixed = self.columnWidth(self.COL_ICON) + self.columnWidth(self.COL_MUTE)
        short = self.NAME_MIN - (self.viewport().width() - fixed - self.VOL_W - self.CH_W)
        cut_v = cut_c = 0
        if short > 0:
            room_v, room_c = self.VOL_W - self.VOL_MIN, self.CH_W - self.CH_MIN
            cut_v = min(room_v, short * room_v // (room_v + room_c))
            cut_c = min(room_c, short - cut_v)
        if self.columnWidth(self.COL_VOL) != self.VOL_W - cut_v:
            self.setColumnWidth(self.COL_VOL, self.VOL_W - cut_v)
        if self.columnWidth(self.COL_CHANNEL) != self.CH_W - cut_c:
            self.setColumnWidth(self.COL_CHANNEL, self.CH_W - cut_c)

    def _update_empty_hint(self):
        self._empty_hint.setVisible(self.rowCount() == 0)

    def _icon_from_name(self, name: str) -> QIcon:
        """Nombre de icono -> QIcon: tema actual (breeze, Adwaita…) y, si no
        lo tiene, el archivo en pixmaps / hicolor / otros temas."""
        if not name: return QIcon()
        if os.path.isabs(name):
            return QIcon(name) if os.path.isfile(name) else QIcon()
        for n in dict.fromkeys((name, name.lower())):
            ic = QIcon.fromTheme(n)
            if not ic.isNull(): return ic
        path = self._desktop_icons.find_icon_file(name) or \
               self._desktop_icons.find_icon_file(name.lower())
        return QIcon(path) if path else QIcon()

    def _get_icon_for(self, binary: str, icon_name: str, icon_path: str = "",
                      app_name: str = "", hints: tuple = ()) -> QIcon:
        key = icon_path or f"{binary}|{icon_name}|{app_name}|{'|'.join(hints)}"
        cached = self._icon_cache.get(key)
        if cached is not None:
            # Un icono genérico se vuelve a buscar a los 5 min (app recién instalada)
            if not (key in self._generic_at and time.time() - self._generic_at[key] > 300):
                return cached
        # Las apps Electron/Chromium (Sidra, Discord, Spotify web…) mandan el
        # icono del motor ("chromium-browser"), no el suyo: en ellas manda el
        # icono de su propio binario/.desktop y el del motor queda de último recurso.
        engine_icon = (icon_name or "").lower() in self.ENGINE_ICONS and \
            (binary or "").lower() not in self.ENGINE_BINARIES
        ic = QIcon(icon_path) if icon_path else QIcon()        # 1) Steam
        if ic.isNull() and not engine_icon:                    # 2) el que manda la app
            ic = self._icon_from_name(icon_name)
        names = (binary, *hints, app_name) + (() if engine_icon else (icon_name,))
        if ic.isNull():                                        # 3) su .desktop (lo que sale en el menú)
            ic = self._icon_from_name(self._desktop_icons.icon_value_for(*names))
        if ic.isNull() and binary:                             # 4) tu tema, por binario
            alias = DesktopIconIndex.ALIASES.get(binary.lower(), "")
            for n in dict.fromkeys(x for x in (binary, binary.lower(), alias) if x):
                ic = QIcon.fromTheme(n)
                if not ic.isNull(): break
        if ic.isNull():                                        # 5) .desktop parecido
            ic = self._icon_from_name(self._desktop_icons.icon_value_for(*names, fuzzy=True))
        if ic.isNull():                                        # 6) archivo por binario
            ic = self._icon_from_name(binary)
        if ic.isNull() and engine_icon:                        # 6b) el del motor
            ic = self._icon_from_name(icon_name)
        generic = ic.isNull()
        if generic:                                            # 7) genérico
            for c in ("application-x-executable", "application-default-icon"):
                ic = QIcon.fromTheme(c)
                if not ic.isNull(): break
            self._generic_at[key] = time.time()
        else:
            self._generic_at.pop(key, None)
        self._icon_cache[key] = ic
        return ic

    def update_state(self, state):
        current = {p.app_key for p in state.processes}
        gone = [k for k in self.rows_map if k not in current]
        # Borrar de abajo arriba: si no, cada removeRow desplaza las filas siguientes
        for row in sorted((self.rows_map[k] for k in gone), reverse=True):
            self.removeRow(row)
        for k in gone:
            self.combos.pop(k, None)
            self.vol_widgets.pop(k, None)
            self.mute_btns.pop(k, None)
        self.rows_map = {}
        for r in range(self.rowCount()):
            it = self.item(r, 0)
            if it is not None:
                key = it.data(Qt.ItemDataRole.UserRole)
                if key is not None: self.rows_map[key] = r
        # En el mismo orden que el Mezclador
        order = [sn for sn in state.channel_order if sn in state.channels]
        order += [sn for sn in state.channels if sn not in order]
        ch_map = {sn: state.channels[sn].name for sn in order}
        for proc in state.processes:
            row = self.rows_map.get(proc.app_key)
            if row is None:
                row = self.rowCount(); self.insertRow(row)
                self.rows_map[proc.app_key] = row
                self._setup_row(row, proc.app_key, ch_map)
            self._update_row(row, proc, ch_map)
        self._update_empty_hint()

    def _setup_row(self, row, app_key, ch_map):
        it0 = QTableWidgetItem()
        it0.setData(Qt.ItemDataRole.UserRole, app_key)
        it0.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        self.setItem(row, 0, it0)

        it1 = QTableWidgetItem()
        it1.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        f = it1.font(); f.setBold(True); it1.setFont(f)
        self.setItem(row, 1, it1)

        vw = AppVolumeWidget(app_key, 100)
        vw.volume_changed.connect(self.volume_requested)
        self.setCellWidget(row, self.COL_VOL, vw)
        self.vol_widgets[app_key] = vw

        combo = no_wheel(QComboBox())
        combo.setProperty("app_key", app_key)
        self._fill_combo(combo, ch_map, unrouted=False)
        combo.setMinimumHeight(32); combo.setMaximumHeight(34)
        combo.currentIndexChanged.connect(self._on_combo_changed)
        self.setCellWidget(row, self.COL_CHANNEL, self._centered(combo, 8, expand=True))
        self.combos[app_key] = combo

        btn = QPushButton("MUTE"); btn.setObjectName("AppMuteBtn")
        btn.setCheckable(True); btn.setFixedSize(64, 28)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setToolTip(tr("Silenciar solo esta app"))
        btn.clicked.connect(lambda _c=False, k=app_key: self.mute_requested.emit(k))
        self.setCellWidget(row, self.COL_MUTE, self._centered(btn, 0))
        self.mute_btns[app_key] = btn

    @staticmethod
    def _centered(w: QWidget, hmargin: int, expand: bool = False) -> QWidget:
        """Envoltorio para centrar un control en vertical dentro de la fila
        (y, con expand, que ocupe todo el ancho de la columna)."""
        box = QWidget(); box.setStyleSheet(TRANSPARENT)
        l = QHBoxLayout(box); l.setContentsMargins(hmargin, 0, hmargin, 0)
        if expand:
            l.addWidget(w, 1, Qt.AlignmentFlag.AlignVCenter)
        else:
            l.setAlignment(Qt.AlignmentFlag.AlignCenter); l.addWidget(w)
        return box

    def set_peaks(self, peaks: dict):
        for key, level in peaks.items():
            if key.startswith("app:"):
                w = self.vol_widgets.get(key[4:])
                if w is not None: w.set_peak(level)

    def _update_row(self, row, proc, ch_map):
        it0, it1 = self.item(row, 0), self.item(row, 1)
        # Icono y textos solo cuando cambian (esto corre 4 veces por segundo)
        icon_key = (proc.binary, proc.icon_name, proc.icon_path, proc.name, proc.icon_hints)
        if it0.data(Qt.ItemDataRole.UserRole + 1) != icon_key:
            it0.setIcon(self._get_icon_for(proc.binary, proc.icon_name,
                                           proc.icon_path, proc.name, proc.icon_hints))
            it0.setData(Qt.ItemDataRole.UserRole + 1, icon_key)
            it0.setToolTip(proc.name)
        if it1.text() != proc.name:
            it1.setText(proc.name)
            vw = self.vol_widgets.get(proc.app_key)
            if vw is not None:
                vw.slider.setAccessibleName(tr("Volumen de {name}", name=proc.name))
        tip = [proc.name]
        if proc.app_key.startswith("steam:"):
            tip.append(f"Steam · AppID {proc.app_key.split(':', 1)[1]}")
        if proc.binary and proc.binary.lower() != proc.name.lower():
            tip.append(tr("Proceso: {binary}", binary=proc.binary))
        if proc.stream_count > 1:
            tip.append(tr("{n} flujos de audio agrupados", n=proc.stream_count)
                       + (tr(" (en canales distintos)") if proc.mixed_channels else ""))
        tip = "\n".join(tip)
        if it1.toolTip() != tip:
            it1.setToolTip(tip)

        vw = self.vol_widgets.get(proc.app_key)
        if vw is not None: vw.update_volume(proc.volume, proc.mute)
        btn = self.mute_btns.get(proc.app_key)
        if btn is not None and btn.isChecked() != proc.mute:
            btn.blockSignals(True); btn.setChecked(proc.mute)
            btn.setText("MUTED" if proc.mute else "MUTE"); btn.blockSignals(False)

        combo = self.combos.get(proc.app_key)
        if combo is not None and not combo.view().isVisible():
            # Si la app suena directamente en un dispositivo físico (no en un canal
            # korvex_ch_*), se muestra así en vez de fingir un canal que no es.
            unrouted = proc.current_channel_sink_name not in ch_map
            current_keys = [combo.itemData(i) for i in range(combo.count())]
            new_keys = ([""] if unrouted else []) + list(ch_map.keys())
            if current_keys != new_keys:
                self._fill_combo(combo, ch_map, unrouted)
            target = "" if unrouted else proc.current_channel_sink_name
            t_idx = combo.findData(target)
            if t_idx >= 0 and t_idx != combo.currentIndex():
                combo.blockSignals(True); combo.setCurrentIndex(t_idx); combo.blockSignals(False)

    def _fill_combo(self, combo: QComboBox, ch_map, unrouted: bool):
        combo.blockSignals(True); combo.clear()
        if unrouted:
            combo.addItem(tr(self.UNROUTED_LABEL), "")
            item = combo.model().item(0)
            if item is not None:
                item.setEnabled(False)  # no se puede elegir, solo informa
                item.setForeground(QBrush(QColor(TEXT_MUTED)))
        for sn, name in ch_map.items(): combo.addItem(name, sn)
        combo.blockSignals(False)

    def _on_combo_changed(self, idx):
        combo = self.sender()
        if combo is None: return
        key = combo.property("app_key")
        sn = combo.itemData(idx)
        if key and sn: self.move_requested.emit(key, sn)

class AppsPage(QWidget):
    def __init__(self, worker):
        super().__init__()
        self.worker = worker
        l = QVBoxLayout(self); l.setContentsMargins(30, 30, 30, 30); l.setSpacing(20)
        h = QHBoxLayout()
        t = QLabel(tr("Aplicaciones")); t.setObjectName("PageTitle")
        h.addWidget(t); h.addStretch()
        hint = QLabel(tr("Volumen y canal de cada app"))
        hint.setObjectName("SubTitle"); h.addWidget(hint)
        l.addLayout(h)
        self.table = ProcessTable()
        self.table.move_requested.connect(self.worker.move_app)
        self.table.volume_requested.connect(self.worker.set_app_volume)
        self.table.mute_requested.connect(self.worker.toggle_app_mute)
        l.addWidget(self.table, 1)

    @pyqtSlot(object)
    def on_state_updated(self, state):
        self.table.update_state(state)

    @pyqtSlot(dict)
    def on_peaks_updated(self, peaks: dict):
        self.table.set_peaks(peaks)
