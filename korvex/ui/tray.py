"""Icono de la bandeja del sistema con control rápido: mutear cada canal,
mutear todo y el micrófono, sin abrir la ventana.

El menú se rehace solo cuando cambian los canales o su estado de mute (el
estado llega 4 veces por segundo y KDE redibuja el menú cada vez que cambia)."""

from typing import Optional

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from korvex.i18n import tr
from korvex.meta import APP_NAME


class TrayController(QObject):
    action_requested = pyqtSignal(str)     # misma sintaxis que los atajos (korvex.actions)
    show_requested = pyqtSignal()
    quit_requested = pyqtSignal()
    toggle_requested = pyqtSignal()        # clic en el icono: mostrar/ocultar

    def __init__(self, icon: QIcon, parent=None):
        super().__init__(parent)
        self._icon = icon
        self.tray: Optional[QSystemTrayIcon] = None
        self._menu: Optional[QMenu] = None
        self._key = None                     # lo que se ve en el menú (para no rehacerlo)
        self._last_state = None

    @staticmethod
    def available() -> bool:
        return QSystemTrayIcon.isSystemTrayAvailable()

    def visible(self) -> bool:
        return self.tray is not None and self.tray.isVisible()

    def set_enabled(self, on: bool):
        if on and self.tray is None and self.available():
            self.tray = QSystemTrayIcon(self._icon, self)
            self.tray.setToolTip(APP_NAME)
            self._menu = QMenu()
            self.tray.setContextMenu(self._menu)
            self.tray.activated.connect(self._on_activated)
            self._key = None
            self._rebuild(self._last_state)
            self.tray.show()
        elif not on and self.tray is not None:
            self.tray.hide(); self.tray.deleteLater(); self.tray = None
            if self._menu is not None: self._menu.deleteLater(); self._menu = None

    def show_message(self, title: str, text: str, ms: int = 4000):
        if self.tray is not None:
            self.tray.showMessage(title, text, QSystemTrayIcon.MessageIcon.Information, ms)

    def _on_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_requested.emit()

    def update_state(self, state):
        self._last_state = state
        if self.tray is not None:
            self._rebuild(state)

    def _rebuild(self, state):
        chans = []
        if state is not None:
            for sn in state.channel_order:
                ci = state.channels.get(sn)
                if ci is not None: chans.append((sn, ci.name, bool(ci.mute), int(ci.volume)))
        mic = state.mic if state is not None else {}
        # KORVEX Mic si está activado; si no, el micro del sistema
        mic_muted = bool(mic.get("mute")) if mic.get("enabled") and mic.get("active") \
            else bool(mic.get("system_mute"))
        mic_key = (bool(mic.get("enabled")), mic_muted)
        key = (tuple((sn, n, m) for sn, n, m, _v in chans), mic_key)
        tip = APP_NAME + "".join(f"\n{n}: {tr('silenciado') if m else f'{v} %'}"
                                 for _s, n, m, v in chans)
        if self.tray.toolTip() != tip:
            self.tray.setToolTip(tip)
        if key == self._key:
            return
        self._key = key
        m = self._menu
        m.clear()
        m.addAction(tr("Mostrar KORVEX Audio Console"), self.show_requested.emit)
        if chans:
            m.addSection(tr("Canales"))
            for sn, name, muted, _v in chans:
                a = m.addAction(name)
                a.setCheckable(True); a.setChecked(not muted)     # marcado = suena
                a.setToolTip(tr("Marcado: suena. Sin marcar: silenciado"))
                a.triggered.connect(lambda _c=False, sn=sn: self.action_requested.emit(f"mute:{sn}"))
            all_muted = all(muted for _s, _n, muted, _v in chans)
            m.addAction(tr("Activar todo el sonido") if all_muted else tr("Silenciar todo"),
                        lambda: self.action_requested.emit("mute:*"))
        m.addSection(tr("Micrófono"))
        a = m.addAction(tr("Micrófono"))
        a.setCheckable(True); a.setChecked(not mic_muted)
        a.setToolTip(tr("KORVEX Mic si está activado; si no, el micrófono del sistema"))
        a.triggered.connect(lambda _c=False: self.action_requested.emit("mic:mute"))
        m.addSeparator()
        m.addAction(tr("Salir"), self.quit_requested.emit)
