"""Escenario de tests/test_nowplaying.py: se lanza con dbus-run-session.

Reproductores MPRIS falsos con metadatos y portada (un archivo y otra por
http desde un servidor local) y korvex.media como lo usa la app, con la
tecla «Sonando» pedida. Escribe el resultado en JSON."""

import base64, http.server, json, os, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QObject, pyqtClassInfo, pyqtProperty, pyqtSlot
from PyQt6.QtDBus import QDBusAbstractAdaptor, QDBusConnection, QDBusMessage
from PyQt6.QtGui import QColor, QGuiApplication, QImage

PATH = "/org/mpris/MediaPlayer2"
IFACE = "org.mpris.MediaPlayer2.Player"


def jpeg(color: str) -> bytes:
    img = QImage(300, 300, QImage.Format.Format_RGB32); img.fill(QColor(color))
    ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "JPEG"); return bytes(ba)


class Player(QObject):
    def __init__(self, name: str, status: str, meta: dict):
        super().__init__()
        self.name, self.status, self.meta = name, status, meta
        self.conn = QDBusConnection.connectToBus(QDBusConnection.BusType.SessionBus, name)
        self.adaptor = _Adaptor(self)
        assert self.conn.registerObject(PATH, self, QDBusConnection.RegisterOption.ExportAdaptors)
        assert self.conn.registerService("org.mpris.MediaPlayer2." + name)

    def changed(self, **props):
        for k, v in props.items(): setattr(self, {"PlaybackStatus": "status", "Metadata": "meta"}[k], v)
        sig = QDBusMessage.createSignal(PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged")
        sig.setArguments([IFACE, props, []])
        self.conn.send(sig)

    def leave(self):
        self.conn.unregisterService("org.mpris.MediaPlayer2." + self.name)


@pyqtClassInfo("D-Bus Interface", IFACE)
class _Adaptor(QDBusAbstractAdaptor):
    def __init__(self, parent):
        super().__init__(parent)

    @pyqtProperty(str)
    def PlaybackStatus(self): return self.parent().status

    @pyqtProperty("QVariantMap")
    def Metadata(self): return self.parent().meta

    @pyqtSlot()
    def PlayPause(self): pass


def serve(data: bytes):
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = data if self.path == "/art.jpg" else b""
            self.send_response(200 if body else 404)
            self.send_header("Content-Length", str(len(body))); self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a): pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def main():
    app = QGuiApplication(sys.argv)
    from korvex import media
    tmp = sys.argv[1]
    red = os.path.join(tmp, "roja.jpg")
    with open(red, "wb") as f: f.write(jpeg("#E00000"))
    srv = serve(jpeg("#0000E0"))
    http_url = f"http://127.0.0.1:{srv.server_address[1]}/art.jpg"
    out, steps = [], {}

    def wait(cond, timeout=4.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            app.processEvents()
            if cond(): return True
            time.sleep(0.005)
        return False

    def color():
        img = QImage(); img.loadFromData(base64.b64decode(out[-1]["image"].split(",", 1)[1]))
        c = img.pixelColor(20, 20); return "red" if c.red() > 150 else "blue" if c.blue() > 150 else "?"

    def last(): return out[-1] if out else "nada"

    a = Player("aaa", "Paused", {"xesam:title": "Uno", "mpris:artUrl": "file://" + red})
    mc = media.MediaControl()
    mc.nowplaying.connect(out.append)
    mc.set_nowplaying(True)
    steps["file_art"] = wait(lambda: isinstance(last(), dict) and last()["title"] == "Uno"
                             and last()["image"]) and color() == "red"
    b = Player("bbb", "Paused", {"xesam:title": "Dos", "xesam:artist": ["Banda"],
                                 "mpris:artUrl": http_url})
    b.changed(PlaybackStatus="Playing")
    steps["http_art"] = wait(lambda: isinstance(last(), dict) and last()["title"] == "Dos"
                             and last()["image"] != "") and color() == "blue" \
        and last()["artist"] == "Banda"
    n = len(out)
    b.changed(PlaybackStatus="Paused")                       # pausar no cambia la portada
    wait(lambda: False, 0.5)
    steps["pause_no_resend"] = len(out) == n
    b.changed(Metadata={"xesam:title": "Tres", "mpris:artUrl": "file:///no/existe.jpg"})
    steps["new_track_no_art"] = wait(lambda: isinstance(last(), dict) and last()["title"] == "Tres") \
        and last()["image"] == ""                            # sin icono de app en un bus de prueba
    mc.set_nowplaying(False)
    n = len(out)
    b.changed(Metadata={"xesam:title": "Cuatro"})
    wait(lambda: False, 0.5)
    steps["off_stops"] = len(out) == n
    mc.set_nowplaying(True)
    steps["on_again"] = wait(lambda: isinstance(last(), dict) and last()["title"] == "Cuatro")
    b.leave(); a.leave()
    steps["gone"] = wait(lambda: last() is None)
    mc.stop(); srv.shutdown()
    print("RESULT " + json.dumps({"steps": steps, "titles": [o and o["title"] for o in out]}), flush=True)


if __name__ == "__main__":
    main()
