"""Punto de entrada: instancia única, señales, espera al servidor de audio
y arranque de la ventana."""

import os, signal, sys, time
from typing import Optional

import pulsectl
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QApplication, QMessageBox

from korvex.autostart import migrate_legacy_install
from korvex.backup import apply_backup
from korvex.i18n import language, resolve, set_language, tr
from korvex.log import log, setup_file_log
from korvex.meta import APP_NAME, APP_VERSION
from korvex.prefs import load_ui_prefs
from korvex.ui.branding import app_icon
from korvex.ui.main_window import MainWindow
from korvex.ui.splash import SplashScreen
from korvex.ui.style import STYLESHEET, combo_arrow_stylesheet
from korvex.updater import is_installed_package


def _instance_socket_path() -> str:
    base = os.environ.get("XDG_RUNTIME_DIR")
    if not base or not os.path.isdir(base):
        # Sin XDG_RUNTIME_DIR: carpeta propia (antes no se creaba y la
        # instancia única no funcionaba)
        base = f"/tmp/korvex-{os.getuid()}"
        try: os.makedirs(base, mode=0o700, exist_ok=True)
        except OSError: pass
    return os.path.join(base, "korvex-audio-console.sock")

def _notify_running_instance(action: str = "") -> bool:
    """Si ya hay una KORVEX abierta, le pide que se muestre (o que haga
    `action`, p. ej. "mute:Gaming") y devuelve True. Dos instancias a la vez
    se borrarían los canales la una a la otra (cada una limpia al arrancar
    los módulos korvex_* que encuentra)."""
    sock = QLocalSocket()
    sock.connectToServer(_instance_socket_path())
    if not sock.waitForConnected(500): return False
    if action:
        sock.write(f"action {action}\n".encode())
        sock.waitForBytesWritten(500)
        sock.disconnectFromServer()
        if sock.state() != QLocalSocket.LocalSocketState.UnconnectedState:
            sock.waitForDisconnected(500)
    else:
        sock.abort()   # basta con conectar: la otra instancia se muestra al recibirla
    return True

def _arg_value(name: str) -> Optional[str]:
    args = sys.argv[1:]
    for i, a in enumerate(args):
        if a == name: return args[i + 1] if i + 1 < len(args) else ""
        if a.startswith(name + "="): return a.split("=", 1)[1]
    return None

def _other_korvex_process() -> Optional[int]:
    """PID de otra KORVEX (también versiones anteriores, que no tienen el
    socket de instancia única) en esta misma sesión, o None."""
    me = os.getpid(); uid = os.getuid()
    my_rt = (os.environ.get("XDG_RUNTIME_DIR") or "").encode()
    scripts = (b"korvexaudioconsole.py", b"korvexstreamdeck.py")
    for d in os.listdir("/proc"):
        if not d.isdigit() or int(d) == me: continue
        try:
            if os.stat(f"/proc/{d}").st_uid != uid: continue
            with open(f"/proc/{d}/cmdline", "rb") as f:
                args = f.read().split(b"\0")
            if not any(a.endswith(sc) for a in args[:3] for sc in scripts): continue
            if not os.path.basename(args[0]).startswith(b"python"): continue
            with open(f"/proc/{d}/environ", "rb") as f:
                env = f.read().split(b"\0")
            if b"XDG_RUNTIME_DIR=" + my_rt in env:   # misma sesión de audio
                return int(d)
        except (OSError, ValueError):
            continue
    return None

def _wait_for_audio_server(timeout: float = 20.0) -> Optional[Exception]:
    """Al iniciar sesión con autostart, la app puede arrancar antes que
    PipeWire: se espera un poco antes de dar error. Mientras, se siguen
    atendiendo los eventos de Qt (la pantalla de carga se sigue pintando)."""
    deadline = time.time() + timeout
    while True:
        try:
            with pulsectl.Pulse('korvex-check') as p: p.server_info()
            return None
        except Exception as e:
            if time.time() >= deadline: return e
            until = time.time() + 1.0
            while time.time() < until:
                QApplication.processEvents()
                time.sleep(0.05)

def main():
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    # En Wayland el icono de la barra de tareas sale del .desktop con este nombre
    app.setDesktopFileName("korvex-audio-console")

    # Idioma: lo primero, antes de crear ningún texto
    set_language(resolve(load_ui_prefs()["language"]))
    _install_qt_translator(app)

    action = _arg_value("--action")
    if action is None:
        # (las llamadas --action duran un instante: no ensucian el registro)
        setup_file_log()
        log("START", f"{APP_NAME} {APP_VERSION}")
    if action is not None:
        # korvex-audio-console --action mute:Gaming (para atajos de cualquier escritorio)
        if _notify_running_instance(action.strip() or "show"):
            sys.exit(0)
        print(tr("KORVEX Audio Console no está abierto."), file=sys.stderr)
        sys.exit(1)
    if _notify_running_instance():
        log("START", "Ya hay una ventana abierta: se muestra esa")
        sys.exit(0)
    other = _other_korvex_process()
    if other is not None:
        # Típico al actualizar: sigue abierta la versión anterior. Dos a la vez se
        # borran los canales la una a la otra.
        log("START", f"Ya hay otra KORVEX abierta (PID {other})")
        app.setStyleSheet(STYLESHEET)
        QMessageBox.warning(None, APP_NAME,
            tr("KORVEX Audio Console ya se está ejecutando (probablemente una versión "
            "anterior).\n\nCiérrala antes de abrir esta para no perder el enrutado "
            "de tus apps."))
        sys.exit(0)

    icon = app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)

    app.setStyleSheet(STYLESHEET + combo_arrow_stylesheet())
    minimized = "--minimized" in sys.argv[1:]
    # Pantalla de carga (no al arrancar minimizado con el sistema)
    splash = None if minimized else SplashScreen()
    if splash is not None: splash.show_now()
    migrate_legacy_install()
    err = _wait_for_audio_server()
    if err is not None:
        if splash is not None: splash.close()
        QMessageBox.critical(None, tr("Error"),
            tr("No se pudo conectar con el servidor de audio (PipeWire/PulseAudio):") + f"\n{err}")
        sys.exit(1)
    w = MainWindow()

    # Instancia única: las siguientes ejecuciones solo traen esta ventana al frente
    server = QLocalServer(app)
    QLocalServer.removeServer(_instance_socket_path())   # socket huérfano de un cierre brusco
    if server.listen(_instance_socket_path()):
        def _on_conn():
            c = server.nextPendingConnection()
            if c is None: return
            buf = bytearray(); handled = []
            def _read(): buf.extend(bytes(c.readAll()))
            def _done():
                if handled: return
                handled.append(True)
                _read()
                msg = buf.decode(errors="replace").strip()
                if msg.startswith("action "): w.handle_action(msg[7:].strip())
                else: w.show_from_tray()     # abrir la app otra vez = mostrar esta
                c.deleteLater()
            c.readyRead.connect(_read)
            c.disconnected.connect(_done)
            if c.state() != QLocalSocket.LocalSocketState.ConnectedState: _done()
        server.newConnection.connect(_on_conn)
    else:
        log("START", f"instancia única no disponible: {server.errorString()}")

    # Ctrl+C en la terminal o SIGTERM (apagado, kill): cerrar limpio para
    # devolver el audio del sistema a su salida original.
    def _on_signal(signum, _frame):
        log("STOP", f"Señal {signum} recibida")
        QTimer.singleShot(0, w.quit_app)
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        try: signal.signal(sig, _on_signal)
        except Exception: pass
    # Python solo atiende señales cuando el intérprete corre algo: un timer
    # vacío le da paso aunque Qt esté esperando eventos.
    sig_timer = QTimer(app); sig_timer.timeout.connect(lambda: None); sig_timer.start(300)

    # Al cerrar sesión hay que salir de verdad aunque esté activo "seguir en
    # la bandeja"; si no, la ventana bloquearía el cierre de sesión.
    app.commitDataRequest.connect(lambda _sm: setattr(w, "_quitting", True))
    # Con la ventana oculta en la bandeja, cerrar cualquier diálogo haría que Qt
    # saliera "por última ventana cerrada" sin pasar por closeEvent (sin
    # devolver el audio). La salida se controla a mano: closeEvent o Salir.
    app.setQuitOnLastWindowClosed(False)
    app.aboutToQuit.connect(w.shutdown_audio)

    if minimized and w.tray_active():
        log("START", "Iniciado minimizado en la bandeja")
        w._sync_meters()   # ventana nunca mostrada: vúmetros en pausa
    elif minimized:
        w.showMinimized()
    else:
        # La ventana aparece cuando el audio está listo (primer estado del
        # motor) o si falla; hasta entonces, la pantalla de carga
        splash.when_done(w.show)
        w.worker.state_updated.connect(splash.finish)
        w.worker.error_occurred.connect(splash.finish)
    code = app.exec()
    server.close()
    if w.thread.isRunning():
        # El hilo de audio sigue bloqueado (p. ej. PipeWire colgado): salir con
        # sys.exit haría que Qt abortara el proceso al destruir el QThread.
        log("STOP", "el hilo de audio no respondió; salida forzada")
        sys.stdout.flush(); sys.stderr.flush()
        os._exit(code)
    if w.pending_import is not None:
        # Ajustes importados: se escriben ahora, con el audio ya parado
        try:
            apply_backup(w.pending_import)
            log("BACKUP", "ajustes importados aplicados")
        except Exception as e:
            log("ERROR", f"importar ajustes: {e}")
    if w._restart_after_quit:
        log("START", "Reiniciando")
        sys.stdout.flush(); sys.stderr.flush()
        os.execv(*_restart_command())
    sys.exit(code)


def _install_qt_translator(app):
    """Traducción de los textos propios de Qt (botones Aceptar/Cancelar, Sí/No
    de los diálogos estándar) al idioma de la app."""
    from PyQt6.QtCore import QLibraryInfo, QTranslator
    lang = language()
    if lang == "en":
        return                                   # Qt viene en inglés
    tr_ = QTranslator(app)
    for d in (QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath),
              "/usr/share/qt6/translations"):
        if tr_.load(f"qtbase_{lang}", d):
            app.installTranslator(tr_)
            return


def _restart_command() -> tuple:
    """(ejecutable, argv) para volver a arrancar la app: la versión instalada
    (tras actualizar, la nueva) o, desde el código fuente, el mismo script."""
    args = [a for a in sys.argv[1:] if a != "--minimized"]
    if is_installed_package():
        return "/usr/bin/korvex-audio-console", ["korvex-audio-console"] + args
    script = os.path.abspath(sys.argv[0])
    if os.path.basename(script) == "__main__.py":           # python3 -m korvex
        return sys.executable, [sys.executable, "-m", "korvex"] + args
    return sys.executable, [sys.executable, script] + args
