"""Aviso en pantalla (OSD) al usar un atajo: «Gaming 45 %», «Micrófono silenciado»…

En KDE Plasma se usa su propio aviso (el mismo que al cambiar el volumen del
sistema), que también se ve encima de los juegos. En otros escritorios, una
ventanita propia abajo en el centro de la pantalla."""

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from korvex.i18n import tr
from korvex.log import log_once
from korvex.ui.style import ACCENT, TEXT_MAIN
from korvex.ui.widgets import PeakMeter


def feedback_text(info: dict) -> tuple:
    """Respuesta del motor -> (texto, porcentaje o None, icono)."""
    kind = info.get("kind")
    if kind == "text":          # ya traducido en el motor (atajos de micro, salida…)
        pct = info.get("percent")
        return (str(info.get("text") or ""), None if pct is None else int(pct),
                str(info.get("icon") or "audio-volume-high"))
    if kind == "mic":
        muted = bool(info.get("mute"))
        return (tr("Micrófono silenciado") if muted else tr("Micrófono activo"), None,
                "microphone-sensitivity-muted" if muted else "audio-input-microphone")
    if kind == "all":
        muted = bool(info.get("mute"))
        return (tr("Todo silenciado") if muted else tr("Sonido activado"), None,
                "audio-volume-muted" if muted else "audio-volume-high")
    name = str(info.get("name") or "")
    if info.get("mute"):
        return (tr("{name}: silenciado", name=name), None, "audio-volume-muted")
    vol = int(info.get("volume") or 0)
    icon = "audio-volume-low" if vol < 34 else "audio-volume-medium" if vol < 67 else "audio-volume-high"
    return (name, vol, icon)


class _OwnOsd(QWidget):
    """Aviso propio para escritorios sin el de KDE."""

    def __init__(self):
        super().__init__(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(300, 84)
        lay = QVBoxLayout(self); lay.setContentsMargins(22, 16, 22, 18); lay.setSpacing(10)
        self.label = QLabel(); self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setStyleSheet(f"color: {TEXT_MAIN}; font-size: 12pt; font-weight: 700;")
        self.bar = PeakMeter(width=6, horizontal=True)
        lay.addWidget(self.label); lay.addWidget(self.bar)
        self._timer = QTimer(self); self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def paintEvent(self, _event):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor(20, 20, 28, 235)); p.setPen(QColor(ACCENT))
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 14, 14)

    def show_info(self, text: str, percent):
        self.label.setText(text if percent is None else f"{text}   {percent} %")
        self.bar.setVisible(percent is not None)
        self.bar.set_level((percent or 0) / 100.0)
        screen = QApplication.primaryScreen()
        if screen is not None:
            g = screen.availableGeometry()
            self.move(g.center().x() - self.width() // 2, g.bottom() - self.height() - 80)
        self.show(); self.raise_()
        self._timer.start(1500)


class Osd:
    SERVICE, PATH, IFACE = "org.kde.plasmashell", "/org/kde/osdService", "org.kde.osdService"

    def __init__(self):
        self._own = None
        try:
            from PyQt6 import QtDBus
            self._dbus = QtDBus
            self._bus = QtDBus.QDBusConnection.sessionBus()
        except Exception:
            self._dbus = self._bus = None

    def _kde_available(self) -> bool:
        try:
            return bool(self._bus is not None and self._bus.isConnected() and
                        self._bus.interface().isServiceRegistered(self.SERVICE).value())
        except Exception:
            return False

    def _kde(self, method: str, *args) -> bool:
        try:
            msg = self._dbus.QDBusMessage.createMethodCall(self.SERVICE, self.PATH, self.IFACE, method)
            msg.setArguments(list(args))
            return self._bus.send(msg)
        except Exception as e:
            log_once("OSD", f"KDE: {e}")
            return False

    def show(self, info: dict):
        text, percent, icon = feedback_text(info)
        if self._kde_available():
            ok = (self._kde("mediaPlayerVolumeChanged", int(percent), text, icon)
                  if percent is not None else self._kde("showText", icon, text))
            if ok: return
        if self._own is None:
            self._own = _OwnOsd()
        self._own.show_info(text, percent)
