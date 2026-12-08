"""Atajos de teclado globales a través de kglobalaccel (KDE)."""

import shutil, subprocess
from typing import Dict

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot

from korvex.log import log, log_once
from korvex.meta import APP_NAME


class GlobalShortcuts(QObject):
    """Atajos globales a través de kglobalaccel, el servicio de atajos de KDE
    (funciona también en Wayland). Las acciones se registran SIN teclas: cada
    uno elige las suyas en Preferencias del sistema → Atajos → KORVEX Audio
    Console, que además avisa si chocan con otro atajo."""
    triggered = pyqtSignal(str)          # id de la acción ("mute:korvex_ch_gaming"…)

    SERVICE = "org.kde.kglobalaccel"
    COMPONENT = "korvex-audio-console"
    # Flags de KGlobalAccel::setShortcut
    SET_PRESENT, IS_DEFAULT = 2, 8

    def __init__(self, parent=None):
        super().__init__(parent)
        self._actions: Dict[str, str] = {}
        self._path = ""
        try:
            from PyQt6 import QtDBus
            self._dbus = QtDBus
            self._bus = QtDBus.QDBusConnection.sessionBus()
        except Exception as e:
            log("SHORTCUTS", f"QtDBus no disponible: {e}")
            self._dbus = None; self._bus = None

    def available(self) -> bool:
        try:
            return bool(self._bus is not None and self._bus.isConnected() and
                        self._bus.interface().isServiceRegistered(self.SERVICE).value())
        except Exception:
            return False

    def _call(self, method: str, *args):
        msg = self._dbus.QDBusMessage.createMethodCall(
            self.SERVICE, "/kglobalaccel", "org.kde.KGlobalAccel", method)
        msg.setArguments(list(args))
        reply = self._bus.call(msg, self._dbus.QDBus.CallMode.Block, 2000)
        if reply.type() == self._dbus.QDBusMessage.MessageType.ErrorMessage:
            raise RuntimeError(reply.errorMessage())
        return reply.arguments()

    # Una lista de Python viajaría como "av"; kglobalaccel exige "as" / "ai"
    def _int_array(self):
        from PyQt6.QtCore import QMetaType
        a = self._dbus.QDBusArgument()
        a.beginArray(QMetaType.Type.Int.value); a.endArray()   # sin teclas por defecto
        return a

    @staticmethod
    def _uint(n: int):
        from PyQt6.QtCore import QVariant, QMetaType
        v = QVariant(n); v.convert(QMetaType(QMetaType.Type.UInt.value))
        return v

    def _ids(self, aid: str, friendly: str):
        from PyQt6.QtCore import QMetaType
        a = self._dbus.QDBusArgument()
        a.beginArray(QMetaType.Type.QString.value)
        for x in (self.COMPONENT, aid, APP_NAME, friendly):
            a.add(x, QMetaType.Type.QString.value)
        a.endArray()
        return a

    def sync(self, actions: Dict[str, str]):
        """Deja registradas exactamente estas acciones (id -> nombre visible)."""
        if not self.available(): return False
        try:
            for aid, friendly in actions.items():
                if self._actions.get(aid) == friendly: continue
                ids = self._ids(aid, friendly)
                self._call("doRegister", ids)
                # Sin tecla por defecto; con SET_PRESENT se cargan (y activan) las
                # que el usuario haya elegido en Preferencias del sistema.
                self._call("setShortcut", ids, self._int_array(), self._uint(self.IS_DEFAULT))
                self._call("setShortcut", ids, self._int_array(), self._uint(self.SET_PRESENT))
                self._actions[aid] = friendly
            for aid in [a for a in self._actions if a not in actions]:
                # Canal borrado: su atajo desaparece también de Preferencias
                self._call("unregister", self.COMPONENT, aid)
                self._actions.pop(aid, None)
            if not self._path:
                res = self._call("getComponent", self.COMPONENT)
                p = res[0] if res else ""
                self._path = p.path() if hasattr(p, "path") else str(p or "")
                if self._path:
                    self._bus.connect(self.SERVICE, self._path, "org.kde.kglobalaccel.Component",
                                      "globalShortcutPressed", self._on_pressed)
            return True
        except Exception as e:
            log_once("SHORTCUTS", f"kglobalaccel: {e}")
            return False

    def deactivate(self):
        """Suelta las teclas (al desactivar los atajos o al salir); lo que
        el usuario eligió se queda guardado en KDE para la próxima vez."""
        if not self._actions or not self.available():
            self._actions.clear(); return
        try:
            for aid, friendly in self._actions.items():
                self._call("setInactive", self._ids(aid, friendly))
            if self._path:
                self._bus.disconnect(self.SERVICE, self._path, "org.kde.kglobalaccel.Component",
                                     "globalShortcutPressed", self._on_pressed)
        except Exception as e:
            log_once("SHORTCUTS", f"setInactive: {e}")
        self._actions.clear(); self._path = ""

    @pyqtSlot(str, str, "qlonglong")
    def _on_pressed(self, component, action, _timestamp):
        if component == self.COMPONENT and action in self._actions:
            self.triggered.emit(action)

    @staticmethod
    def open_settings():
        """Abre la página de atajos de KDE (Plasma 6 y 5)."""
        for cmd in (["systemsettings", "kcm_keys"], ["kcmshell6", "kcm_keys"],
                    ["kcmshell5", "kcm_keys"]):
            if shutil.which(cmd[0]):
                try:
                    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     start_new_session=True)
                    return True
                except OSError:
                    continue
        return False
