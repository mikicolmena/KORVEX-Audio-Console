"""Escenario de tests/test_media.py: se lanza con dbus-run-session (un bus de
sesión propio, sin tocar los reproductores de verdad).

Crea reproductores MPRIS falsos, cada uno en su propia conexión (como apps
distintas), y otro en un proceso congelado que nunca contesta. Usa
korvex.media como lo usa la app y escribe el resultado en JSON."""

import json, os, signal, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtCore import QCoreApplication, QObject, pyqtClassInfo, pyqtProperty, pyqtSlot
from PyQt6.QtDBus import QDBusAbstractAdaptor, QDBusConnection, QDBusMessage

PATH = "/org/mpris/MediaPlayer2"
IFACE = "org.mpris.MediaPlayer2.Player"


class Player(QObject):
    def __init__(self, name: str, status: str = "Paused"):
        super().__init__()
        self.name, self.status, self.calls = name, status, []
        self.conn = QDBusConnection.connectToBus(QDBusConnection.BusType.SessionBus, name)
        self.adaptor = _Adaptor(self)
        assert self.conn.registerObject(PATH, self, QDBusConnection.RegisterOption.ExportAdaptors)
        assert self.conn.registerService("org.mpris.MediaPlayer2." + name)

    def set(self, status: str):
        self.status = status
        sig = QDBusMessage.createSignal(PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged")
        sig.setArguments([IFACE, {"PlaybackStatus": status}, []])
        self.conn.send(sig)

    def got(self, method: str):
        self.calls.append(method)
        if method == "Play": self.set("Playing")
        elif method == "Pause": self.set("Paused")
        elif method == "PlayPause": self.set("Paused" if self.status == "Playing" else "Playing")

    def leave(self):
        self.conn.unregisterService("org.mpris.MediaPlayer2." + self.name)


@pyqtClassInfo("D-Bus Interface", IFACE)
class _Adaptor(QDBusAbstractAdaptor):
    def __init__(self, parent):
        super().__init__(parent)

    @pyqtProperty(str)
    def PlaybackStatus(self): return self.parent().status

    @pyqtSlot()
    def Play(self): self.parent().got("Play")

    @pyqtSlot()
    def Pause(self): self.parent().got("Pause")

    @pyqtSlot()
    def PlayPause(self): self.parent().got("PlayPause")

    @pyqtSlot()
    def Next(self): self.parent().got("Next")

    @pyqtSlot()
    def Previous(self): self.parent().got("Previous")


HUNG = """
import os, signal
from PyQt6.QtCore import QCoreApplication, QObject
from PyQt6.QtDBus import QDBusConnection
app = QCoreApplication([])
c = QDBusConnection.sessionBus(); o = QObject()
c.registerObject("/org/mpris/MediaPlayer2", o)
assert c.registerService("org.mpris.MediaPlayer2.zz_colgado")
print("listo", flush=True)
os.kill(os.getpid(), signal.SIGSTOP)      # nunca contesta (un reproductor colgado)
"""


def main():
    app = QCoreApplication(sys.argv)
    from korvex import media
    out = {"changes": [], "steps": {}}
    a, b = Player("aaa"), Player("bbb")
    mc = media.MediaControl()
    mc.changed.connect(lambda d: out["changes"].append(d))

    def wait(cond, timeout=3.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            app.processEvents()
            if cond(): return True
            time.sleep(0.005)
        return False

    def last_change(): return out["changes"][-1] if out["changes"] else None

    mc.start()
    out["steps"]["start"] = wait(lambda: last_change() == {"playing": False, "players": 2})
    # Nada suena: reproducir va al primero en pausa
    mc.command("playpause")
    out["steps"]["play_first"] = wait(lambda: a.calls == ["Play"] and b.calls == []) and \
        wait(lambda: last_change() == {"playing": True, "players": 2})
    # Empieza a sonar otro: siguiente va a ese (el último que empezó)
    b.set("Playing"); time.sleep(0.05)
    wait(lambda: False, 0.3)
    mc.command("next")
    out["steps"]["next_to_latest"] = wait(lambda: b.calls == ["Next"]) and "Next" not in a.calls
    # Suenan los dos: pausar los pausa a los dos (sin PlayPause, que se pisaría)
    mc.command("playpause")
    out["steps"]["pause_all"] = wait(lambda: a.calls[-1:] == ["Pause"] and b.calls[-1:] == ["Pause"]) \
        and wait(lambda: last_change() == {"playing": False, "players": 2})
    # Volver a reproducir: solo el último que sonó (b), no los dos
    mc.command("playpause")
    out["steps"]["resume_last"] = wait(lambda: b.calls[-1:] == ["Play"]) and a.calls.count("Play") == 1
    mc.command("previous")
    out["steps"]["previous"] = wait(lambda: b.calls[-1:] == ["Previous"])
    # Un reproductor que se cierra
    b.leave()
    out["steps"]["player_gone"] = wait(lambda: last_change() == {"playing": False, "players": 1})
    # Orden rara: se ignora sin romper nada
    out["steps"]["bad_op"] = mc.command("rm -rf") is False

    # Burrada: un reproductor colgado (proceso congelado) y una ráfaga de órdenes.
    # La ventana (este hilo) no se puede quedar parada esperando.
    hung = subprocess.Popen([sys.executable, "-c", HUNG], stdout=subprocess.PIPE, text=True)
    hung.stdout.readline()
    wait(lambda: False, 0.4)
    worst, t_prev = 0.0, time.monotonic()
    accepted = 0
    t0 = time.monotonic()
    for _ in range(200):
        accepted += bool(mc.command("next"))
        app.processEvents()
        now = time.monotonic(); worst = max(worst, now - t_prev); t_prev = now
    end = time.monotonic() + 3
    while time.monotonic() < end:
        app.processEvents()
        now = time.monotonic(); worst = max(worst, now - t_prev); t_prev = now
        time.sleep(0.002)
    out["burst"] = {"accepted": accepted, "worst_gui_stall_ms": round(worst * 1000, 1),
                    "next_calls": a.calls.count("Next"), "burst_s": round(time.monotonic() - t0, 2)}
    # Ya apartado el colgado: pulsaciones de persona (cada 25 ms) llegan todas
    before, paced = a.calls.count("Next"), 0
    for _ in range(20):
        paced += bool(mc.command("next"))
        wait(lambda: False, 0.025)
    wait(lambda: a.calls.count("Next") - before >= 20, 2)
    out["paced"] = {"accepted": paced, "next_calls": a.calls.count("Next") - before}
    t_stop = time.monotonic()
    mc.stop()
    out["stop_ms"] = round((time.monotonic() - t_stop) * 1000)
    hung.send_signal(signal.SIGCONT); hung.kill(); hung.wait()
    out["calls"] = {"aaa": a.calls, "bbb": b.calls}
    print("RESULT " + json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
