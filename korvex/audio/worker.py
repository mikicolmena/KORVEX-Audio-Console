"""Hilo de audio. AudioWorker reúne todo el motor; cada parte vive en
su mixin (ver korvex/audio/worker_*.py) y comparten estado a través de self."""

import shutil, threading, time
from typing import Dict, Optional

import pulsectl
from PyQt6.QtCore import QObject, QTimer, pyqtSignal, pyqtSlot
from pulsectl import PulseError

from korvex.apps.identity import pick_principal_stream
from korvex.apps.resolver import AppResolver
from korvex.audio.filters import (
    FilterProcess, dynamics_available, noise_gate_available, rubberband_available,
)
from korvex.audio.loopback import LoopbackProcess
from korvex.audio.models import AppState, ChannelInfo, ProcessInfo
from korvex.audio.peaks import PeakReader
from korvex.audio.tools import HAS_PACTL, HAS_PAREC, HAS_PW_DUMP, HAS_PW_METADATA
from korvex.audio.util import is_index_error
from korvex.audio.worker_actions import ActionsMixin
from korvex.audio.worker_apps import AppsMixin
from korvex.audio.worker_channels import ChannelsMixin
from korvex.audio.worker_config import ConfigMixin
from korvex.audio.worker_ducking import DuckingMixin
from korvex.audio.worker_graph import GraphMixin
from korvex.audio.worker_meters import MetersMixin
from korvex.audio.worker_mic import MicMixin
from korvex.audio.worker_routing import RoutingMixin
from korvex.i18n import tr
from korvex.log import log, log_once


class AudioWorker(MetersMixin, GraphMixin, RoutingMixin, ChannelsMixin, ActionsMixin,
                  AppsMixin, DuckingMixin, MicMixin, ConfigMixin, QObject):
    state_updated = pyqtSignal(object)
    peaks_updated = pyqtSignal(dict)
    deck_peaks = pyqtSignal(dict)       # {canal o "mic": 0-100} para la Stream Deck
    spectrum_updated = pyqtSignal(list)      # analizador: dBFS de cada zona (ver spectrum.py)
    error_occurred = pyqtSignal(str)
    operation_finished = pyqtSignal(bool, str)
    # Resultado de un atajo, para el aviso en pantalla: {"kind": "channel",
    # "name", "volume", "mute"} o {"kind": "mic", "mute"}
    action_feedback = pyqtSignal(dict)
    # Aviso importante que no es la respuesta a un clic (p. ej. un filtro que
    # falla y se desactiva solo): la ventana lo enseña aunque esté en la bandeja
    notice = pyqtSignal(str)
    finished = pyqtSignal()
    # Una orden (atajo, --action, Stream Deck…) ya atendida: la ventana lleva
    # la cuenta para no encolar más de las que el motor puede digerir
    action_done = pyqtSignal()

    MASTER_SINK_NAME = "korvex_master"
    MASTER2_SINK_NAME = "korvex_master2"     # mezcla de la segunda salida
    CHANNEL_PREFIX = "korvex_ch_"
    OUR_PREFIX = "korvex_"
    ROUTES = ("both", "main", "second")
    MIC_SOURCE = "korvex_mic"                # micrófono virtual que ven Discord/OBS
    # Propiedades del flujo que traen el id de la app (= nombre de su .desktop)
    APP_ID_PROPS = ("application.id", "pipewire.access.portal.app_id",
                    "flatpak.app-id", "snap.name", "window.x11.class")
    DUCK_THRESHOLD = 0.04                    # nivel del canal que activa el ducking
    DUCK_HOLD = 0.9                          # s de silencio antes de volver a subir
    SYSTEM_CHANNEL_VISIBLE_NAME = "System"

    def __init__(self, config_path: str):
        super().__init__()
        self.config_path = config_path
        self.pulse: Optional[pulsectl.Pulse] = None
        self._running = False; self._stopping = False; self._reconnecting = False
        # Lo pone la ventana (otro hilo) al cerrar: las órdenes que queden en
        # cola se saltan y stop() llega enseguida aunque hubiera cientos
        self.stop_pending = False
        self._reconnect_attempts = 0
        self._reconnect_timer: Optional[QTimer] = None
        self._save_timer: Optional[QTimer] = None
        self._config_dirty = False
        self._ops_lock = threading.Lock()
        self._module_ids: Dict[str, int] = {}
        self._sink_name_to_index: Dict[str, int] = {}
        self._channel_volumes: Dict[str, int] = {}
        self._channel_mutes: Dict[str, bool] = {}
        # OJO: después de inicializar los dicts de arriba. Antes se cargaba al
        # principio y la línea anterior lo machacaba: los volúmenes y mutes
        # guardados nunca se restauraban (todo volvía al 100 % al reiniciar).
        self.config = self._load_config()
        self._move_attempts: Dict[int, tuple] = {}   # si -> (intentos, último)
        self._resolver = AppResolver()
        self._muted_controller_streams: set = set()   # vibración silenciada sin mando
        self._volume_checked: set = set()   # flujos ya revisados por _restore_app_volumes
        self._last_sink_set: Dict[str, float] = {}   # sink -> cuándo le pusimos vol/mute
        self._graph_ready_at = 0.0
        self._lb_extra = ""   # argumentos extra de module-loopback (ver _detect_server)
        self._output_retry_at = 0.0
        self._second_retry_at = 0.0
        self._meter_mode = "channels"   # qué vúmetros se leen (ver set_meter_mode)
        self._deck_meters: set = set()  # los que enseña una Stream Deck (set_deck_meters)
        self._last_deck: dict = {}
        self._deck_tick = 0
        self._last_peaks: dict = {}
        self._peak_cache: Dict[str, float] = {}
        self._peak_lock = threading.Lock()
        self._peak_readers: Dict[str, PeakReader] = {}
        self._spectrum = None                          # SpectrumReader del analizador
        self._last_bands = None                        # lo último que se mandó de él
        self._original_default_sink_name: Optional[str] = None
        self._active_output: str = ""      # dispositivo físico al que va el Master
        self._active_second: str = ""      # dispositivo de la segunda salida (si suena)
        self._links: Dict[str, LoopbackProcess] = {}   # enlaces con retardo
        self._fx: Dict[str, FilterProcess] = {}        # filtros (EQ de canales, micro)
        self._fx_fails: Dict[str, int] = {}            # filtro -> caídas seguidas
        self._fx_broken: set = set()                   # canales que suenan sin su EQ
        self._mic_safe = False                         # micro sin plugins LADSPA
        self._eq_bypass: set = set()                   # «Comparar»: canales (o "mic") sin EQ
        self._limiter_broken = False                   # el limitador de salida falló
        self._mic_retry_at = 0.0
        self._mic_set_at = 0.0
        self._mic_monitor_target = ""
        self._duck_factor = 1.0                        # 1 = sin ducking
        self._duck_last_voice = 0.0
        self._duck_timer: Optional[QTimer] = None
        self._has_pw_loopback = False
        self._has_fx = False
        self._poll_timer: Optional[QTimer] = None
        self._peak_timer: Optional[QTimer] = None
        log("INIT", f"pw-metadata={HAS_PW_METADATA} pactl={HAS_PACTL} "
                    f"pw-dump={HAS_PW_DUMP} parec={HAS_PAREC}")

    def _detect_server(self):
        """PipeWire no añade búfer en los loopbacks; PulseAudio clásico mete
        200 ms por loopback si no se le dice nada (y aquí hay dos en serie:
        canal -> Master -> salida), así que ahí se pide latencia baja."""
        try:
            name = self.pulse.server_info().server_name or ""
        except Exception:
            name = ""
        is_pw = "pipewire" in name.lower()
        self._lb_extra = "" if is_pw else " latency_msec=30"
        self._has_pw_loopback = is_pw and shutil.which("pw-loopback") is not None
        # Se mira una vez por conexión (antes, varias veces en cada sondeo)
        self._has_fx = self._has_pw_loopback and shutil.which("pipewire") is not None \
            and shutil.which("pw-cli") is not None
        log("INIT", f"Servidor de audio: {name or '?'}")

    @pyqtSlot()
    def start(self):
        if self._running: return
        try:
            self.pulse = pulsectl.Pulse('korvex-worker')
            self._detect_server()
            self._original_default_sink_name = self.pulse.server_info().default_sink_name
            if (self._original_default_sink_name or "").startswith(("korvex_", self.CHANNEL_PREFIX)):
                self._original_default_sink_name = None   # restos de una sesión anterior
            log("START", f"Default sink: {self._original_default_sink_name}")
            self._cleanup_ghost_modules()
            self._ensure_audio_graph()
            self._running = True; self._stopping = False
            self._reconnecting = False; self._reconnect_attempts = 0
            if self._poll_timer is None:
                self._poll_timer = QTimer(self)
                self._poll_timer.setInterval(250)
                self._poll_timer.timeout.connect(self._poll_loop)
            self._poll_timer.start()
            if self._peak_timer is None:
                self._peak_timer = QTimer(self)
                self._peak_timer.setInterval(33)   # 30 fps: igual de fluido, menos CPU
                self._peak_timer.timeout.connect(self._emit_peaks)
            if self._meters_enabled: self._peak_timer.start()
            self._poll_loop()
        except Exception as e:
            log("ERROR", f"Fatal init: {e}")
            self.error_occurred.emit(tr("No se pudo preparar el audio: {error}", error=e))
            # Deshacer lo que se llegara a crear y devolver la salida del
            # sistema a su sitio (stop() también emite finished)
            self.stop()

    @pyqtSlot()
    def stop(self):
        log("STOP", "Deteniendo worker...")
        self._stopping = True; self._running = False
        if self._poll_timer: self._poll_timer.stop()
        if self._peak_timer: self._peak_timer.stop()
        if self._reconnect_timer:
            self._reconnect_timer.stop()
        if self._save_timer: self._save_timer.stop()
        if self._duck_timer: self._duck_timer.stop()
        self._duck_factor = 1.0
        self._stop_all_peak_readers()
        acquired = self._ops_lock.acquire(timeout=2.0)
        if self.pulse:
            try:
                restore = self._original_default_sink_name
                if not restore or not self._sink_exists(restore):
                    restore = self._active_output
                if restore:
                    try:
                        so = self._get_sink_by_name(restore)
                        if so: self.pulse.default_set(so)
                    except Exception as e:
                        log("STOP", f"no se pudo restaurar el sink por defecto: {e}")
                real_idx = self._get_sink_index(self._original_default_sink_name or "")
                if real_idx is None:
                    phys = [s for s in self.pulse.sink_list()
                            if not s.name.startswith(self.OUR_PREFIX)]
                    if phys: real_idx = phys[0].index
                if real_idx is not None:
                    our = {self.MASTER_SINK_NAME, self.MASTER2_SINK_NAME} | {
                        k.split(':', 1)[1] for k in self._module_ids if k.startswith('sink:')}
                    pend = self.config.setdefault("app_volume_restore", {})
                    for si in self.pulse.sink_input_list():
                        if self._is_our_loopback(si): continue
                        try:
                            so = self.pulse.sink_info(si.sink)
                            if so.name not in our: continue
                            self._compensate_leaving_app(si, so.name, pend)
                            self.pulse.sink_input_move(si.index, real_idx)
                        except Exception: pass   # la app puede haberse cerrado
                    self._config_dirty = True
            except Exception as e:
                log("STOP", f"error devolviendo apps a la salida real: {e}")
            finally:
                self._stop_links()
                self._stop_fx()
                self._unload_all_tracked_modules()
                try: self.pulse.close()
                except Exception: pass
                self.pulse = None
        else:
            # Sin conexión (p. ej. cerrando a mitad de una reconexión): los
            # pw-loopback y filtros son procesos aparte y seguirían vivos
            self._stop_links()
            self._stop_fx()
        self._flush_config()
        if acquired: self._ops_lock.release()
        self.finished.emit()

    def _poll_loop(self):
        if not self._running or self._stopping or self._reconnecting: return
        if not self._ops_lock.acquire(timeout=0.1): return
        released = False
        try:
            if not self.pulse: raise PulseError("No connection")
            self.state_updated.emit(self._collect_state())
        except Exception as e:
            # Solo se reconecta si el servidor no responde de verdad: un error
            # suelto (un flujo que desaparece a mitad de sondeo, un proceso de
            # /proc que acaba de terminar…) no es una desconexión, y rehacer el
            # grafo cortaría el audio. Y al revés: pulsectl no siempre avisa de
            # la desconexión con PulseError (a veces es un CallError).
            if self._pulse_alive():
                log_once("POLL", f"{type(e).__name__}: {e}")
                return
            self._ops_lock.release(); released = True
            self._handle_pulse_disconnect(); return
        finally:
            if not released:
                try: self._ops_lock.release()
                except Exception: pass

    def _pulse_alive(self) -> bool:
        if not self.pulse or getattr(self.pulse, "connected", None) is False: return False
        try:
            self.pulse.server_info(); return True
        except Exception:
            return False

    def _handle_pulse_disconnect(self):
        if self._reconnecting or self._stopping: return
        self._reconnecting = True
        if self._poll_timer: self._poll_timer.stop()
        if self._peak_timer: self._peak_timer.stop()
        zero = {k: 0.0 for k in list(self._peak_readers) + list(self._channel_volumes)}
        self._stop_all_peak_readers()
        if self.pulse:
            try: self.pulse.close()
            except Exception: pass
        self.pulse = None; self._module_ids.clear()
        # Los índices de sinks/flujos no sobreviven a un reinicio del servidor:
        # si se conservan, un flujo nuevo con un índice reutilizado heredaría el
        # estado de otro (p. ej. no se le aplicaría el volumen del canal).
        self._sink_name_to_index.clear()
        self._volume_checked.clear(); self._move_attempts.clear()
        self._mic_monitor_target = ""; self._mic_set_at = 0.0
        self._last_peaks = {}
        try: self.peaks_updated.emit(zero)
        except Exception: pass
        if self._deck_meters:          # que la Stream Deck no se quede con el último nivel
            self._last_deck = {k: 0 for k in self._deck_meters}
            try: self.deck_peaks.emit(dict(self._last_deck))
            except Exception: pass
        log("PULSE", "Conexión perdida con el servidor de audio; reconectando…")
        wait_time = min(0.5 * (2 ** self._reconnect_attempts), 5.0)
        self._reconnect_attempts += 1
        self._schedule_reconnect(int(wait_time * 1000))

    def _schedule_reconnect(self, ms: int):
        # Un solo timer reutilizado (antes se creaba uno nuevo en cada intento)
        if self._reconnect_timer is None:
            self._reconnect_timer = QTimer(self)
            self._reconnect_timer.setSingleShot(True)
            self._reconnect_timer.timeout.connect(self._attempt_reconnect)
        self._reconnect_timer.start(ms)

    def _attempt_reconnect(self):
        if self._stopping: return
        try:
            self.pulse = pulsectl.Pulse('korvex-reconnect')
            self._detect_server()
            self._module_ids.clear()   # restos de un intento anterior a medias
            self._cleanup_ghost_modules()
            self._ensure_audio_graph()
            self._reconnecting = False; self._reconnect_attempts = 0
            self._running = True
            log("PULSE", "Reconectado")
            if self._poll_timer: self._poll_timer.start()
            if self._peak_timer and self._meters_enabled: self._peak_timer.start()
        except Exception as e:
            log_once("ERROR", f"reconnect: {e}")
            if self.pulse:
                try: self.pulse.close()
                except Exception: pass
                self.pulse = None
            self._schedule_reconnect(1000)

    def _collect_state(self):
        state = AppState()
        now = time.time()
        all_sinks_list = self.pulse.sink_list()   # una sola consulta por sondeo
        server = self.pulse.server_info()
        server_default = server.default_sink_name or ""
        raw = self._get_current_channels_raw(all_sinks_list)
        assignments = self.config.get("assignments", {})
        all_sinks_by_idx = {s.index: s for s in all_sinks_list}
        all_sinks_by_name = {s.name: s for s in all_sinks_list}
        self._sink_name_to_index = {s.name: s.index for s in all_sinks_list}

        sink_inputs = self.pulse.sink_input_list()
        current_si_idx = {si.index for si in sink_inputs}
        for k in [k for k in self._move_attempts if k not in current_si_idx]:
            del self._move_attempts[k]

        self._guard_controller_streams(sink_inputs, all_sinks_by_idx,
                                       all_sinks_by_name, now)

        for sn in raw.keys():
            self._start_peak_reader(sn)   # arranca o relanza si parec murió

        for sink_name, info in raw.items():
            so = all_sinks_by_name.get(sink_name)
            if so is not None:
                self._sync_channel_from_sink(sink_name, so, now)
            vol = self._channel_volumes.get(sink_name, 100)
            mute = self._channel_mutes.get(sink_name, False)
            with self._peak_lock:
                peak = self._peak_cache.get(sink_name, 0.0)
            if mute or vol == 0: peak = 0.0
            is_sys = info["description"] == self.SYSTEM_CHANNEL_VISIBLE_NAME
            state.channels[sink_name] = ChannelInfo(
                sink_name=sink_name, name=info["description"],
                sink_index=info["sink_index"],
                volume=vol, mute=mute, peak=min(1.0, peak), is_system=is_sys)
            if is_sys: state.system_channel_sink_name = sink_name

        groups: Dict[str, dict] = {}
        restore_done: set = set()
        cap = self._volume_cap()
        self._volume_checked &= current_si_idx
        live_pids = set()
        for si in sink_inputs:
            if self._is_our_loopback(si): continue
            if self._should_ignore_sink_input(si): continue
            so = all_sinks_by_idx.get(si.sink)
            ch_sink = so.name if (so and so.name in raw) else "unknown"
            ident = self._resolver.resolve(si)
            declared = si.proplist.get("application.process.id", "")
            if declared.isdigit(): live_pids.add(int(declared))
            g = groups.setdefault(ident.key, {"ident": ident, "streams": [],
                "icon_name": si.proplist.get("application.icon_name", "") or "",
                # Id de la app (Flatpak/Snap/portal) = nombre de su .desktop
                "hints": tuple(dict.fromkeys(ident.icon_hints + tuple(
                    v for v in (si.proplist.get(k2, "") for k2 in self.APP_ID_PROPS) if v)))})
            g["streams"].append((si, ch_sink))
            if cap and si.volume and si.volume.value_flat > 1.005:
                # Con tope de seguridad, ninguna app por encima del 100 %
                # (pavucontrol permite subirlas hasta el 150 %)
                try: self._set_app_volume(self.pulse, si, 100)
                except Exception as e:
                    if not is_index_error(e): log_once("VOLUME", f"tope {ident.key}: {e}")
            # OJO: el estado (volumen/mute) se lee del objeto de sink_input_list();
            # pulse.sink_input_mute(idx) con un solo argumento MUTEA la app.

            # Asignación: primero la de la app concreta (p. ej. steam:1144200);
            # si no hay, la antigua por binario (p. ej. "wine64-preloader": Gaming
            # sigue valiendo para todos los juegos de Proton sin asignación propia).
            tv = assignments.get(ident.key)
            for alias in ident.aliases:          # p. ej. "app:Unreal Engine" de antes
                if tv is None: tv = assignments.get(alias)
            if tv is None and ident.binary != ident.key:
                tv = assignments.get(ident.binary)
            if tv is None:
                # Juego nuevo sin canal: asignación automática (si está activada)
                tv = self._auto_assign(ident, raw)
            target_sink_name = next((sn for sn, ci in raw.items()
                                     if ci["description"] == tv), None) if tv else None
            # Restaurar/normalizar el volumen propio de la app (una vez por flujo),
            # pero solo cuando ya está en su canal definitivo: al arrancar puede
            # pasar un instante por System antes de ir a su canal asignado.
            if ch_sink != "unknown" and si.index not in self._volume_checked \
                    and (target_sink_name is None or ch_sink == target_sink_name):
                self._volume_checked.add(si.index)
                try: self._restore_app_volumes(si, ident.key, ch_sink, restore_done)
                except Exception as e:
                    if not is_index_error(e): log_once("VOLUME", f"{ident.key}: {e}")
            if target_sink_name:
                if ch_sink == target_sink_name:
                    self._move_attempts.pop(si.index, None)
                else:
                    # Se reintenta si algo (WirePlumber, el propio juego) lo saca
                    # del canal, pero con límite para no pelearse indefinidamente.
                    tries, last = self._move_attempts.get(si.index, (0, 0.0))
                    if tries < 5 and now - last >= 1.5 * tries:
                        self._move_attempts[si.index] = (tries + 1, now)
                        self._move_stream(si.index, target_sink_name)
                        if tries + 1 == 5:
                            log("MOVE", f"{ident.name}: no se queda en {target_sink_name}; "
                                        "otro programa lo está moviendo")

        self._resolver.prune(live_pids)
        if restore_done:
            pend = self.config.get("app_volume_restore", {})
            fixed = self.config.setdefault("legacy_fixed", [])
            for kind, key in restore_done:
                if kind == "restore": pend.pop(key, None)
                elif key not in fixed: fixed.append(key)
            self._save_config()

        # Salida física: seguir a la preferida cuando se conecta/desconecta
        physical = self._get_physical_sinks_raw(all_sinks_list)
        phys_names = [d["name"] for d in physical]
        main_link = self._links.get("main")
        link_dead = main_link is not None and not main_link.alive() and \
            now - main_link.started_at > 5.0      # pw-loopback caído: relanzar
        if (self._pick_output_target(physical) != self._active_output
                or (self._active_output and self._active_output not in phys_names)
                or link_dead) \
                and now >= self._output_retry_at:
            self._update_output_routing()
            # Si no se pudo enrutar (p. ej. dispositivo ocupado), reintentar
            # cada 5 s en vez de en cada sondeo
            self._output_retry_at = 0.0 if self._active_output else now + 5.0
        second_link = self._links.get("second")
        second_dead = second_link is not None and not second_link.alive() and \
            now - second_link.started_at > 5.0
        if (self._second_target(phys_names) != self._active_second or second_dead) \
                and now >= self._second_retry_at:
            self._update_second_routing()
            self._second_retry_at = 0.0 if self._active_second or \
                not self._second_target(phys_names) else now + 5.0
        if self._second_enabled():
            m2 = all_sinks_by_name.get(self.MASTER2_SINK_NAME)
            if m2 is not None and m2.volume:
                # Igual que los canales: nada más crearla WirePlumber le pone el
                # último volumen que recuerda (manda lo guardado unos segundos);
                # después, un cambio hecho desde fuera (KDE) se adopta.
                v = max(0, min(100, int(round(m2.volume.value_flat * 100))))
                if v != self._second_cfg()["volume"]:
                    if now - self._last_sink_set.get(self.MASTER2_SINK_NAME, 0.0) < 5.0:
                        self._apply_second_volume()
                    else:
                        self.config.setdefault("second_output", {})["volume"] = v
                        self._save_config()
        self._watch_channel_fx(now)
        try: sources = self.pulse.source_list()
        except Exception: sources = []
        self._sync_mic(sources, now)
        if self._meter_mode.startswith("eq:"): self._sync_spectrum()
        self._sync_ducking(set(raw))
        state.sources = self._physical_sources(sources)
        mic = self._mic_cfg()
        mic["active"] = any(so.name == self.MIC_SOURCE for so in sources)
        mic["fx_safe"] = self._mic_safe     # ruido/tono desactivados porque fallaban
        mic["eq_bypass"] = "mic" in self._eq_bypass
        # Mute del micro del sistema (para la bandeja cuando no se usa KORVEX Mic)
        dsrc = next((so for so in sources if so.name == (server.default_source_name or "")), None)
        mic["system_mute"] = bool(dsrc.mute) if dsrc is not None else False
        # (y su volumen, para la Stream Deck cuando no se usa KORVEX Mic)
        mic["system_volume"] = int(round(dsrc.volume.value_flat * 100)) \
            if dsrc is not None and dsrc.volume else None
        state.mic = mic
        state.auto_assign = self._auto_assign_cfg()
        state.ducking = self._duck_cfg()
        state.fx_supported = self._fx_supported()
        state.pitch_supported = rubberband_available()
        state.noise_supported = noise_gate_available()
        state.dynamics_supported = dynamics_available()
        state.limiter = {"enabled": bool(self.config.get("limiter")),
                         "active": any(k.startswith("out:") for k in self._fx),
                         "failed": self._limiter_broken}
        # En cada sondeo (250 ms): al conectar unos auriculares Bluetooth,
        # WirePlumber los pone por defecto y se lleva allí las apps, que sonarían
        # sin pasar por su canal (sin su volumen) hasta devolverlo a System.
        self._enforce_default_sink(server_default)
        principals: Dict[str, int] = {}
        for key, g in groups.items():
            ident = g["ident"]
            psi, pch = pick_principal_stream(g["streams"])
            principals[key] = psi.index
            state.processes.append(ProcessInfo(
                index=psi.index, name=ident.name, binary=ident.binary,
                icon_name=g["icon_name"], current_channel_sink_name=pch,
                volume=int(round(psi.volume.value_flat * 100)) if psi.volume else 100,
                # muteada si lo están todos sus flujos (el botón actúa sobre todos)
                mute=all(bool(s.mute) for s, _ in g["streams"]),
                app_key=key, icon_path=ident.icon_path, icon_hints=g["hints"],
                stream_count=len(g["streams"]),
                mixed_channels=len({ch for _, ch in g["streams"]}) > 1))
        self._sync_app_meters(principals)

        state.channel_order = self._channel_order(list(state.channels))
        state.volume_cap = self._volume_cap()
        sc = self._second_cfg()
        sc["active"] = bool(self._active_second)
        state.second_output = sc
        state.main_delay_ms = self._main_delay()
        state.delay_supported = self._has_pw_loopback
        for sn, ci in state.channels.items():
            ci.route = self._channel_route(sn)
            eqc = self._channel_eq_cfg(sn)
            ci.eq, ci.eq_pro, ci.eq_mode = eqc["eq"], eqc["eq_pro"], eqc["eq_mode"]
            ci.eq_failed = sn in self._fx_broken
            ci.eq_bypass = sn in self._eq_bypass
            ci.night = self._channel_night(sn)
        state.physical_sinks = physical
        state.current_output_sink = self._active_output
        state.preferred_output_sink = self.config.get("output_sink", "")
        state.preferred_output_desc = self.config.get("output_sink_desc", "")
        state.assignments = assignments.copy()
        return state

    @pyqtSlot()
    def ack_action(self):
        """Va en la cola justo detrás de cada orden: al llegar aquí, ya está hecha."""
        self.action_done.emit()

    def _try_lock(self, timeout=2.0):
        if not self._running or self._reconnecting or self._stopping: return False
        return self._ops_lock.acquire(timeout=timeout)

    def _check_lock(self):
        if not self._running or self._reconnecting or self._stopping:
            self.operation_finished.emit(False, tr("Sistema no listo")); return False
        if not self._ops_lock.acquire(timeout=2.0):
            self.operation_finished.emit(False, tr("Sistema ocupado")); return False
        if not self.pulse:
            self._ops_lock.release()
            self.operation_finished.emit(False, tr("Sin conexión")); return False
        return True

    def _unlock(self):
        try: self._ops_lock.release()
        except Exception: pass
