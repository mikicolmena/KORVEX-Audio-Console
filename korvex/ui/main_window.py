"""Ventana principal: barra lateral, páginas, bandeja y actualizaciones."""

import os, time
from typing import Dict, Optional

from PyQt6.QtCore import QThread, QTimer, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import (
    QApplication, QHBoxLayout, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
    QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from korvex.actions import VolumeBatch, global_spec, parse_action
from korvex.i18n import tr

from korvex.audio.worker import AudioWorker
from korvex.log import log, log_once, log_limited
from korvex.meta import APP_NAME
from korvex.prefs import load_ui_prefs, save_ui_prefs
from korvex.shortcuts import GlobalShortcuts
from korvex.ui.branding import app_icon
from korvex.ui.dialogs import UpdateDialog
from korvex.ui.osd import Osd
from korvex.ui.pages.apps import AppsPage
from korvex.ui.pages.channels import ChannelsPage
from korvex.ui.pages.equalizer import MIC, EqualizerPage
from korvex.ui.pages.mic import MicPage
from korvex.ui.pages.output import OutputPage
from korvex.ui.pages.settings import SettingsPage
from korvex.ui.tray import TrayController
from korvex.updater import UpdateChecker


class MainWindow(QMainWindow):
    shutdown_requested = pyqtSignal()
    meter_mode_changed = pyqtSignal(str)
    channel_action_requested = pyqtSignal(str, str, int)    # (acción, canal, valor o -1)
    mic_mute_requested = pyqtSignal()
    global_action_requested = pyqtSignal(str)               # "mic:up", "limiter"…
    action_ack_requested = pyqtSignal()                     # va detrás de cada orden

    def __init__(self):
        super().__init__()
        self.setWindowTitle("KORVEX Audio Console")
        self.resize(1400, 780); self.setMinimumSize(900, 560)   # cabe en portátiles 1366x768 al 125 %

        self._app_icon = app_icon()
        if not self._app_icon.isNull():
            self.setWindowIcon(self._app_icon)

        self.config_dir = os.path.expanduser("~/.config/korvex-audio-console")
        self.thread = QThread()
        self.worker = AudioWorker(self.config_dir)
        self.worker.moveToThread(self.thread)
        central = QWidget(); self.setCentralWidget(central)
        ml = QHBoxLayout(central); ml.setContentsMargins(0, 0, 0, 0); ml.setSpacing(0)
        self.sidebar = QListWidget(); self.sidebar.setObjectName("SideBar")
        # (el ancho lo fija el contenedor SideBarWrap)
        for label in (tr("🎚️  Mezclador"), tr("📊  Ecualizador"), tr("🎛️  Aplicaciones"),
                      tr("🎙️  Micrófono"), tr("🎧  Salida Maestra"), tr("⚙️  Ajustes")):
            self.sidebar.addItem(QListWidgetItem(label))
        self.sidebar.setCurrentRow(0)
        # Barra lateral + aviso de actualización (abajo, solo si hay versión nueva)
        side = QWidget(); side.setObjectName("SideBarWrap"); side.setFixedWidth(240)
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sl = QVBoxLayout(side); sl.setContentsMargins(0, 0, 1, 0); sl.setSpacing(0)   # 1 px: la línea del borde
        sl.addWidget(self.sidebar, 1)
        self.btn_update = QPushButton(""); self.btn_update.setObjectName("PrimaryBtn")
        self.btn_update.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_update.clicked.connect(self._show_update_dialog)
        self.btn_update.hide()
        bw = QHBoxLayout(); bw.setContentsMargins(12, 8, 12, 16); bw.addWidget(self.btn_update)
        sl.addLayout(bw)
        ml.addWidget(side)
        self.stack = QStackedWidget()
        self.channels_page = ChannelsPage(self.worker)
        self.apps_page = AppsPage(self.worker)
        self.output_page = OutputPage(self.worker)
        self._quitting = False          # True = cerrar de verdad (no a la bandeja)
        self._tray_hint_shown = False
        self.tray = TrayController(self._app_icon if not self._app_icon.isNull()
                                   else self.windowIcon(), self)
        self.tray.action_requested.connect(self.handle_action)
        self.tray.show_requested.connect(self.show_from_tray)
        self.tray.quit_requested.connect(self.quit_app)
        self.tray.toggle_requested.connect(self._toggle_from_tray)
        self.osd = Osd()
        from korvex.media import MediaControl
        self.media = MediaControl(self)
        # Importar una copia de seguridad: se aplica con el audio ya parado,
        # justo antes de reiniciar (ver korvex.app.main)
        self.pending_import: Optional[dict] = None
        self.shortcuts = GlobalShortcuts(self)
        self.shortcuts.triggered.connect(self.handle_action)
        self._shortcut_channels: Optional[Dict[str, str]] = None
        self._shortcuts_on = load_ui_prefs()["shortcuts_enabled"]
        self.updater = UpdateChecker(self)
        self.updater.checked.connect(self._on_update_checked)
        self.updater.install_finished.connect(self._on_install_finished)
        self._restart_after_quit = False
        self.settings_page = SettingsPage(TrayController.available(),
                                          self.worker._volume_cap(),
                                          self.shortcuts.available())
        self.settings_page.prefs_changed.connect(self._update_tray)
        self.settings_page.volume_cap_changed.connect(self.worker.set_volume_cap)
        self.settings_page.shortcuts_toggled.connect(self._on_shortcuts_toggled)
        self.settings_page.check_updates_requested.connect(self.updater.check)
        self.settings_page.ducking_changed.connect(self.worker.set_ducking)
        self.settings_page.auto_assign_changed.connect(self.worker.set_auto_assign)
        self.settings_page.import_requested.connect(self.import_config)
        self.settings_page.restart_requested.connect(self.restart_app)
        self.mic_page = MicPage()
        self.mic_page.mic_changed.connect(self.worker.set_mic)
        self.mic_page.open_equalizer.connect(lambda: self.open_equalizer(MIC))
        self.eq_page = EqualizerPage()
        self.eq_page.channel_eq_requested.connect(self.worker.set_channel_eq_settings)
        self.eq_page.mic_changed.connect(self.worker.set_mic)
        self.eq_page.eq_bypass_requested.connect(self.worker.set_eq_bypass)
        self.eq_page.analyzer_changed.connect(self._sync_meters)
        self.worker.spectrum_updated.connect(self.eq_page.on_spectrum)
        self.channels_page.open_equalizer.connect(self.open_equalizer)
        self.stack.addWidget(self.channels_page)
        self.stack.addWidget(self.eq_page)
        self.stack.addWidget(self.apps_page)
        self.stack.addWidget(self.mic_page)
        self.stack.addWidget(self.output_page)
        self.stack.addWidget(self.settings_page)
        ml.addWidget(self.stack)
        self.sidebar.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.sidebar.currentRowChanged.connect(lambda _r: self._sync_meters())

        # Las páginas solo se repintan con la ventana a la vista: oculta en la
        # bandeja o minimizada no gasta CPU en tablas que nadie ve. Al volver
        # a mostrarla reciben el último estado al momento.
        self._page_handlers = (self.channels_page.on_state_updated,
                               self.apps_page.on_state_updated,
                               self.output_page.on_state_updated,
                               self.mic_page.on_state_updated,
                               self.eq_page.on_state_updated,
                               self.settings_page.on_state_updated)
        self._latest_state = None
        self._pages_stale = False
        self.worker.state_updated.connect(self._on_state_for_pages)
        self.worker.peaks_updated.connect(self.mic_page.on_peaks_updated)
        self.worker.state_updated.connect(self._sync_shortcuts)
        self.channel_action_requested.connect(self.worker.channel_action)
        self.mic_mute_requested.connect(self.worker.toggle_mic_mute)
        self.global_action_requested.connect(self.worker.global_action)
        self.action_ack_requested.connect(self.worker.ack_action)
        self.worker.action_done.connect(self._on_action_done)
        self.worker.action_feedback.connect(self._on_action_feedback)
        self.worker.state_updated.connect(self.tray.update_state)
        self.worker.peaks_updated.connect(self.channels_page.on_peaks_updated)
        self.worker.peaks_updated.connect(self.apps_page.on_peaks_updated)

        self.worker.error_occurred.connect(self._on_fatal_error)
        self.worker.notice.connect(self._on_notice)
        self.worker.operation_finished.connect(self._on_op_finished)
        self.worker.finished.connect(lambda: log("WORKER", "finished"))
        self.worker.finished.connect(self.thread.quit, Qt.ConnectionType.DirectConnection)
        self.shutdown_requested.connect(self.worker.stop)
        self.meter_mode_changed.connect(self.worker.set_meter_mode)
        self._meter_mode = "channels"
        self.channels_page.add_channel_requested.connect(self.worker.add_channel)
        self.channels_page.reorder_requested.connect(self.worker.reorder_channels)
        self.output_page.set_output_requested.connect(self.worker.set_output_sink)
        self.output_page.second_output_requested.connect(self.worker.set_second_output)
        self.output_page.second_volume_requested.connect(self.worker.set_second_volume)
        self.output_page.delay_requested.connect(self.worker.set_output_delay)
        self.output_page.route_requested.connect(self.worker.set_channel_route)
        self.output_page.limiter_requested.connect(self.worker.set_limiter)
        # Órdenes de volumen seguidas (ruedas, teclas que se repiten): se
        # juntan y el motor recibe una por canal cada VOLUME_BATCH_MS
        self._volume_batch = VolumeBatch()
        self._batch_timer = QTimer(self); self._batch_timer.setSingleShot(True)
        self._batch_timer.setInterval(self.VOLUME_BATCH_MS)
        self._batch_timer.timeout.connect(self._flush_volume_batch)
        self.thread.started.connect(self.worker.start)
        self.thread.start()
        self._update_tray()
        # Actualizaciones: al arrancar y cada 6 h mientras siga abierta (si no,
        # con la app siempre en la bandeja una versión nueva no se veía hasta
        # el día siguiente)
        QTimer.singleShot(8000, self._auto_check_updates)
        QTimer.singleShot(3000, self._update_opendeck_plugin)
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(6 * 3600 * 1000)
        self._update_timer.timeout.connect(self._auto_check_updates)
        self._update_timer.start()

    def _update_opendeck_plugin(self):
        """Plugin de Stream Deck instalado de una versión anterior: se pone el
        de esta (OpenDeck lo carga la próxima vez que se abra)."""
        from korvex import opendeck
        try:
            for d in opendeck.auto_update():
                log("STREAMDECK", f"plugin de OpenDeck actualizado en {d} (reinicia OpenDeck)")
        except OSError as e:
            log("STREAMDECK", f"no se pudo actualizar el plugin de OpenDeck: {e}")

    # ---------------- Acciones (atajos globales, --action y bandeja) ----------------
    @pyqtSlot(str)
    def handle_action(self, spec: str):
        """Ver korvex.actions para la lista de órdenes."""
        act = parse_action(spec)
        if act is None:
            log_limited("ACTION", f"acción no válida: {spec!r}"); return
        # Volumen: se junta con los que lleguen enseguida
        if act.kind in ("up", "down", "set"):
            self._batch(("ch", act.channel), act.kind, act.value); return
        if act.kind == "global":
            base, _sep, op = act.channel.partition(":")
            if base in ("mic", "second") and op in ("up", "down", "set"):
                self._batch((base,), op, act.value); return
        # Cualquier otra orden va después de los volúmenes pendientes (orden real)
        self._flush_volume_batch()
        if act.kind == "show":
            if self.isVisible() and not self.isMinimized() and self.isActiveWindow():
                if self.tray_active(): self.hide()
                else: self.showMinimized()
            else:
                self.show_from_tray()
        elif act.kind == "media":
            self.media.command(act.channel)
        elif act.kind == "mic_mute":
            self._send(self.mic_mute_requested)
        elif act.kind == "global":
            self._send(self.global_action_requested, global_spec(act))
        elif act.kind == "output":
            self._send(self.global_action_requested, f"output:{act.channel}")
        else:
            self._send(self.channel_action_requested, act.kind, act.channel,
                       -1 if act.value is None else act.value)

    VOLUME_BATCH_MS = 30
    # Órdenes en la cola del motor de audio. Una ráfaga sin fin (un script
    # desbocado, mil conexiones) antes se encolaba entera: el motor tardaba
    # horas en digerirla, la memoria subía cientos de MB y al cerrar no
    # llegaba a recoger el audio. Ahora, con la cola llena, lo que no es
    # volumen se descarta y el volumen espera (se sigue juntando en el lote).
    MAX_INFLIGHT = 48
    _inflight = 0

    def _send(self, signal, *args) -> bool:
        if self._inflight >= self.MAX_INFLIGHT:
            log_once("ACTION", "el motor de audio va saturado: se descartan órdenes")
            return False
        self._inflight += 1
        signal.emit(*args)
        self.action_ack_requested.emit()
        return True

    def _on_action_done(self):
        self._inflight = max(0, self._inflight - 1)

    def _batch(self, target, op: str, value):
        self._volume_batch.add(target, op, value)
        if not self._batch_timer.isActive(): self._batch_timer.start()

    def _flush_volume_batch(self):
        self._batch_timer.stop()
        if self._inflight >= self.MAX_INFLIGHT:
            # Motor saturado: el lote espera (y sigue juntando) en vez de encolarse
            self._batch_timer.start(); return
        for target, op, value in self._volume_batch.take():
            if target[0] == "ch":
                self._inflight += 1
                self.channel_action_requested.emit(op, target[1], value)
            else:                                   # ("mic",) / ("second",)
                self._inflight += 1
                self.global_action_requested.emit(f"{target[0]}:{op}:{value}")
            self.action_ack_requested.emit()

    def _on_action_feedback(self, info: dict):
        """Aviso en pantalla tras un atajo (solo si está activado en Ajustes)."""
        if load_ui_prefs()["osd_enabled"]:
            self.osd.show(info)

    def _on_shortcuts_toggled(self, on: bool):
        self._shortcuts_on = on
        self._shortcut_channels = None
        if not on: self.shortcuts.deactivate()
        # al activarlos se registran en el siguiente sondeo, con la lista de canales

    @pyqtSlot(object)
    def _sync_shortcuts(self, state):
        """Registra en KDE las acciones de cada canal (solo con los atajos
        activados y cuando cambia la lista de canales)."""
        if not self._shortcuts_on: return
        chans = {sn: ci.name for sn, ci in state.channels.items()}
        if chans == self._shortcut_channels: return
        self._shortcut_channels = chans
        actions = {"show": tr("Mostrar u ocultar KORVEX"),
                   "mute:*": tr("Mutear / desmutear todos los canales"),
                   "mic:mute": tr("Micrófono: mutear / desmutear"),
                   "mic:up": tr("Micrófono: subir volumen"),
                   "mic:down": tr("Micrófono: bajar volumen"),
                   "mic:noise": tr("Micrófono: reducción de ruido sí / no"),
                   "mic:comp": tr("Micrófono: compresor de voz sí / no"),
                   "mic:eq": tr("Micrófono: ecualizador sí / no"),
                   "mic:monitor": tr("Micrófono: oírte sí / no"),
                   "limiter": tr("Limitador de la salida sí / no"),
                   "duck": tr("Ducking sí / no"),
                   "output:next": tr("Pasar a la siguiente salida de audio")}
        for sn in state.channel_order:
            name = chans.get(sn)
            if not name: continue
            actions[f"mute:{sn}"] = tr("{name}: mutear / desmutear", name=name)
            actions[f"up:{sn}"] = tr("{name}: subir volumen", name=name)
            actions[f"down:{sn}"] = tr("{name}: bajar volumen", name=name)
            actions[f"eq:{sn}"] = tr("{name}: ecualizador sí / no", name=name)
            actions[f"night:{sn}"] = tr("{name}: modo noche sí / no", name=name)
        self.shortcuts.sync(actions)   # si falla queda en el log; se reintenta al cambiar los canales

    # ---------------- Actualizaciones ----------------
    def _auto_check_updates(self):
        prefs = load_ui_prefs()
        if not prefs["check_updates"]: return
        # (como mucho una consulta por hora aunque se abra y cierre muchas veces)
        if time.time() - prefs["last_update_check"] < 3600: return
        prefs["last_update_check"] = time.time(); save_ui_prefs(prefs)
        self.updater.check()

    def _on_update_checked(self, info: dict):
        self.settings_page.show_update_result(info)
        if info.get("version"):
            log("UPDATE", f"Versión nueva disponible: {info['version']}")
            self.btn_update.setText(tr("⬆  Actualizar a {version}", version=info["version"]))
            self.btn_update.show()
        elif not info.get("error"):
            self.btn_update.hide()

    def _show_update_dialog(self):
        dlg = UpdateDialog(self.updater, self)
        dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dlg.exec()

    def _on_install_finished(self, ok: bool, _msg: str):
        # Aquí y no en el diálogo: así se reinicia pase lo que pase con él
        # Después de que el diálogo se cierre (a los 800 ms)
        if ok: QTimer.singleShot(1200, self.restart_app)

    def restart_app(self):
        """Cerrar limpio y volver a arrancar (tras actualizar o importar ajustes)."""
        self._restart_after_quit = True
        self.quit_app()

    # ---------------- Copia de seguridad ----------------
    def import_config(self, data: dict):
        """Ajustes importados: se aplican al reiniciar, con el audio ya parado
        (si se escribieran ahora, el hilo de audio los machacaría al guardar)."""
        self.pending_import = data
        log("BACKUP", "ajustes importados: reiniciando para aplicarlos")
        self.restart_app()

    # ---------------- Bandeja del sistema (opcional) ----------------
    def _update_tray(self):
        """El icono de la bandeja solo aparece si alguna opción que lo usa
        está activa (todas vienen desactivadas de fábrica)."""
        prefs = load_ui_prefs()
        want = prefs["tray_icon"] or prefs["tray_on_close"] or prefs["start_minimized"]
        was = self.tray_active()
        self.tray.set_enabled(want)
        if was and not want and not self.isVisible():
            self.show_from_tray()

    def _toggle_from_tray(self):
        if self.isVisible() and not self.isMinimized(): self.hide()
        else: self.show_from_tray()

    def _sync_meters(self):
        """Solo se leen los vúmetros que se ven: los de canales en el
        Mezclador, los de apps en Aplicaciones y ninguno con la ventana oculta."""
        mode = "off"
        if self.isVisible() and not self.isMinimized():
            page = self.stack.currentWidget()
            if page is self.channels_page: mode = "channels"
            elif page is self.apps_page: mode = "apps"
            elif page is self.mic_page: mode = "mic"
            elif page is self.eq_page:
                # Analizador de espectro de la pista elegida (si está activado)
                key = self.eq_page.spectrum_key()
                if key: mode = f"eq:{key}"
        if mode != self._meter_mode:
            self._meter_mode = mode
            self.meter_mode_changed.emit(mode)

    def open_equalizer(self, key: str):
        """Botón EQ de un canal o «Abrir el ecualizador» del micro: esa pista
        en la página Ecualizador."""
        self.eq_page.select_track(key)
        self.sidebar.setCurrentRow(self.stack.indexOf(self.eq_page))

    def showEvent(self, event):
        super().showEvent(event); self._sync_meters(); self._refresh_pages()

    def hideEvent(self, event):
        super().hideEvent(event); self._sync_meters()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == event.Type.WindowStateChange:
            self._sync_meters(); self._refresh_pages()

    def _pages_visible(self) -> bool:
        return self.isVisible() and not self.isMinimized()

    @pyqtSlot(object)
    def _on_state_for_pages(self, state):
        self._latest_state = state
        if self._pages_visible(): self._dispatch_to_pages(state)
        else: self._pages_stale = True

    def _refresh_pages(self):
        if self._pages_stale and self._latest_state is not None and self._pages_visible():
            self._dispatch_to_pages(self._latest_state)

    def _dispatch_to_pages(self, state):
        self._pages_stale = False
        for handler in self._page_handlers:
            try: handler(state)
            except Exception as e:          # una página con un fallo no deja sin pintar las demás
                log("ERROR", f"{getattr(handler, '__qualname__', handler)}: {e}")

    def tray_active(self) -> bool:
        return self.tray.visible()

    def show_from_tray(self):
        self.showNormal(); self.raise_(); self.activateWindow()

    def quit_app(self):
        self._quitting = True
        self.close()

    def _on_fatal_error(self, msg):
        log("SIGNAL", msg)
        QMessageBox.critical(self, tr("Error de audio"),
            msg + "\n\n" + tr("Cierra y vuelve a abrir KORVEX Audio Console."))

    def _on_notice(self, msg: str):
        """Aviso del motor que no responde a un clic (p. ej. un filtro que se
        desactiva solo): globo en la bandeja si la ventana está oculta y, si
        no, un mensaje que no bloquea."""
        log("NOTICE", msg)
        if not self.isVisible() and self.tray_active():
            self.tray.show_message(APP_NAME, msg); return
        box = QMessageBox(QMessageBox.Icon.Warning, APP_NAME, msg,
                          QMessageBox.StandardButton.Ok, self)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        box.setModal(False); box.show()

    def _on_op_finished(self, success, msg):
        if not success: QMessageBox.warning(self, tr("Error"), msg)

    def closeEvent(self, event):
        if not self._quitting and self.tray_active() and load_ui_prefs()["tray_on_close"]:
            # Cerrar la ventana no corta el audio: KORVEX sigue en la bandeja
            event.ignore(); self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self.tray.show_message(APP_NAME, tr("Sigue funcionando en la bandeja del sistema. "
                                                    "Para cerrarlo del todo: clic derecho → Salir."))
            return
        self.hide()
        self.tray.set_enabled(False)
        self.shutdown_audio()
        event.accept()
        # quitOnLastWindowClosed está desactivado (ver main): se sale aquí
        QTimer.singleShot(0, QApplication.quit)

    def shutdown_audio(self):
        """Para el worker y devuelve el audio a su sitio. Idempotente: se llama
        al cerrar y también desde aboutToQuit por si se sale por otro camino."""
        if getattr(self, "_shutdown_done", False): return
        self._shutdown_done = True
        try: self.shortcuts.deactivate()   # suelta las teclas globales
        except Exception: pass
        try: self.media.stop()
        except Exception: pass
        if self.thread.isRunning():
            # stop() corre en el hilo del worker y, al acabar, cierra ese hilo
            # (finished -> quit). Llamar a quit() aquí directamente podía cerrar
            # el hilo ANTES de que stop() llegara a ejecutarse si en ese momento
            # el worker estaba en mitad de un sondeo: el audio se quedaba en los
            # canales virtuales.
            self.worker.stop_pending = True    # lo que quede en cola se salta
            self.shutdown_requested.emit()
            # Margen amplio: con muchas apps abiertas devolverlas a la salida
            # real lleva su tiempo, y salir con el hilo vivo aborta el proceso.
            if not self.thread.wait(8000):
                log("STOP", "el worker no terminó a tiempo")
                self.thread.quit(); self.thread.wait(1000)
