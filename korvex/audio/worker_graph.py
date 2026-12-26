"""Grafo de audio: módulos de Pulse, sinks de KORVEX y consultas básicas."""

import os, subprocess, time

from korvex.audio.filters import FilterProcess
from korvex.audio.loopback import LoopbackProcess
from korvex.audio.tools import HAS_PACTL
from korvex.audio.util import (
    generate_sink_name, is_index_error, parse_module_args, sanitize_channel_name,
)
from korvex.log import log, log_once


class GraphMixin:

    def _load_module(self, name, args, key):
        if not self.pulse: return None
        try:
            mid = self.pulse.module_load(name, args)
            self._module_ids[key] = mid
            return mid
        except Exception as e:
            log_once("ERROR", f"Module {key}: {e}")
            return None

    def _unload_module(self, key):
        mid = self._module_ids.pop(key, None)
        if mid and self.pulse:
            try: self.pulse.module_unload(mid)
            except Exception as e:
                if not is_index_error(e): log("ERROR", f"unload {key}: {e}")

    def _unload_all_tracked_modules(self):
        for k in list(self._module_ids.keys()): self._unload_module(k)

    def _cleanup_ghost_modules(self):
        if not self.pulse: return
        try: LoopbackProcess.kill_orphans()
        except Exception as e: log("CLEANUP", f"pw-loopback: {e}")
        try: FilterProcess.kill_orphans()
        except Exception as e: log("CLEANUP", f"filtros: {e}")
        self._fx.clear()
        # Conexión nueva (arranque o PipeWire reiniciado): los filtros que
        # fallaban se vuelven a probar
        self._fx_fails.clear(); self._fx_broken.clear()
        self._mic_safe = False; self._mic_retry_at = 0.0; self._limiter_broken = False
        self._clean_filter_confs()
        try:
            for mod in self.pulse.module_list():
                args = parse_module_args(mod.argument or "")
                name = mod.name or ""
                ours = self.OUR_PREFIX
                is_sink = (name == "module-null-sink" and
                           args.get("sink_name", "").startswith(ours))
                is_lb = (name == "module-loopback" and (
                    (args.get("source", "").startswith(ours)
                     and args.get("source", "").endswith(".monitor")) or
                    args.get("source", "") == self.MIC_SOURCE or      # «Oírme»
                    args.get("sink", "").startswith(ours)))
                if is_sink or is_lb:
                    try: self.pulse.module_unload(mod.index)
                    except Exception as e: log("CLEANUP", f"módulo {mod.index}: {e}")
        except Exception as e:
            log("CLEANUP", f"module_list: {e}")

    @staticmethod
    def _clean_filter_confs():
        """Los .conf de filtros de canales que ya no existen se quedaban en la
        caché para siempre. Con los procesos ya terminados se borran todos (se
        vuelven a escribir al arrancar cada filtro)."""
        d = FilterProcess.conf_dir()
        try: names = os.listdir(d)
        except OSError: return
        for n in names:
            if n.endswith(".conf"):
                try: os.remove(os.path.join(d, n))
                except OSError: pass

    def _get_sink_by_name(self, name):
        if not self.pulse: return None
        try:
            for s in self.pulse.sink_list():
                if s.name == name: return s
        except Exception as e:
            log_once("ERROR", f"sink_list: {e}")
        return None

    def _create_null_sink(self, sink_name: str, description: str):
        description = sanitize_channel_name(description)
        # Las comillas dobles exteriores hacen falta para que PipeWire no corte el
        # nombre en el primer espacio ("Mi Canal" acababa como "Mi").
        args = f"sink_name={sink_name} sink_properties=\"device.description='{description}'\""
        return self._load_module("module-null-sink", args, f"sink:{sink_name}")

    def _track_existing_sink_module(self, sink_name: str):
        try:
            for mod in self.pulse.module_list():
                if mod.name == "module-null-sink" and \
                   parse_module_args(mod.argument).get("sink_name") == sink_name:
                    self._module_ids[f"sink:{sink_name}"] = mod.index
                    return
        except Exception as e:
            log("ERROR", f"module_list ({sink_name}): {e}")

    def _migrate_truncated_assignments(self, name: str):
        """Versiones anteriores creaban el sink con el nombre cortado en el primer
        espacio, y las asignaciones se guardaban con ese nombre cortado. Se
        reasignan al nombre completo para no perder el enrutado de las apps."""
        short = name.split(" ")[0]
        if short == name: return
        if any(c.get("name") == short for c in self.config.get("channels", [])): return
        for b, c in self.config.get("assignments", {}).items():
            if c == short: self.config["assignments"][b] = name

    def _ensure_audio_graph(self):
        if not self._sink_exists(self.MASTER_SINK_NAME):
            self._create_null_sink(self.MASTER_SINK_NAME, "KORVEX Master Mix")
        else:
            self._track_existing_sink_module(self.MASTER_SINK_NAME)
        self._ensure_second_mix()
        sys_sink = f"{self.CHANNEL_PREFIX}system"
        if not self._sink_exists(sys_sink):
            self._create_null_sink(sys_sink, self.SYSTEM_CHANNEL_VISIBLE_NAME)
        else:
            self._track_existing_sink_module(sys_sink)
        for ch_cfg in self.config.get("channels", []):
            name = ch_cfg["name"]
            if name == self.SYSTEM_CHANNEL_VISIBLE_NAME: continue
            clean = sanitize_channel_name(name)
            if clean != name:
                # Nombre antiguo con comillas: se normaliza también en las asignaciones
                ch_cfg["name"] = clean
                for b, c in self.config.get("assignments", {}).items():
                    if c == name: self.config["assignments"][b] = clean
                name = clean
            self._migrate_truncated_assignments(name)
            sink_name = ch_cfg.get("sink_name", generate_sink_name(name))
            if not sink_name.startswith(self.CHANNEL_PREFIX):
                sink_name = generate_sink_name(name)
            if not self._sink_exists(sink_name):
                mid = self._create_null_sink(sink_name, name)
                if mid: ch_cfg["sink_name"] = sink_name
            else:
                self._track_existing_sink_module(sink_name)
        self._sink_name_to_index.clear()
        for sn in self._get_current_channels_raw():
            # Volumen y mute guardados -> sink (si no, tras reiniciar quedaba al 100 %)
            self._apply_channel_sink_state(sn)
        self._recreate_channel_loopbacks()
        self._update_output_routing()
        self._update_second_routing()
        try:
            so = self._get_sink_by_name(sys_sink)
            if so: self.pulse.default_set(so)
        except Exception as e:
            log("ERROR", f"default_set System: {e}")
        for sn in self._get_current_channels_raw().keys():
            self._start_peak_reader(sn)
        self._graph_ready_at = time.time()
        self._save_config()

    def _sink_exists(self, name):
        if not self.pulse: return False
        try: return any(s.name == name for s in self.pulse.sink_list())
        except Exception: return False

    def _get_sink_index(self, name):
        idx = self._sink_name_to_index.get(name)
        if idx is not None: return idx
        if not self.pulse: return None
        try:
            for s in self.pulse.sink_list():
                if s.name == name:
                    self._sink_name_to_index[name] = s.index
                    return s.index
        except Exception as e:
            log_once("ERROR", f"sink_list: {e}")
        return None

    def _sink_input_exists(self, si_index) -> bool:
        if not self.pulse: return False
        try:
            for si in self.pulse.sink_input_list():
                if si.index == si_index: return True
        except Exception: pass
        return False

    def _is_our_loopback(self, si) -> bool:
        try:
            nn = (si.proplist.get("node.name", "") or "").lower()
            mn = (si.proplist.get("media.name", "") or "").lower()
            sn_ = (si.name or "").lower()
            an = (si.proplist.get("application.name", "") or "").lower()
            if nn.startswith("loopback-"): return True
            if LoopbackProcess.PREFIX in nn: return True     # enlaces con retardo
            if nn.startswith(FilterProcess.PREFIX): return True   # ecualizadores
            if "loopback" in nn and "output" in nn: return True
            if sn_.startswith("loopback from"): return True
            if mn.startswith("loopback from"): return True
            if "loopback" in an and "korvex" in (nn + an): return True
        except Exception: pass
        return False

    # Salidas de audio de mandos: el DualSense lleva en sus canales traseros
    # la vibración háptica, y el DualShock 4 tiene altavoz propio.
    CONTROLLER_SINK_HINTS = ("dualsense", "dualshock", "wireless_controller")

    def _controller_target(self, si) -> str:
        """Si el flujo va dirigido a propósito al altavoz o a los hápticos de un
        mando (p. ej. la vibración del DualSense en chiaki-ng o Steam), devuelve
        el nombre de ese sink; si no, cadena vacía."""
        try:
            target = si.proplist.get("target.object", "") or ""
        except Exception:
            return ""
        low = target.lower()
        return target if any(k in low for k in self.CONTROLLER_SINK_HINTS) else ""

    def _guard_controller_streams(self, sink_inputs, sinks_by_idx, sinks_by_name, now):
        """Saca de los canales de KORVEX los flujos de vibración de los mandos.

        Si uno acaba en un canal (por ejemplo porque el mando se desconectó y
        WirePlumber lo mandó a la salida por defecto), se oiría como un zumbido
        en los cascos. Se devuelve a su mando y, si el mando no está, se
        silencia hasta que vuelva."""
        live = set()
        for si in sink_inputs:
            target = self._controller_target(si)
            if not target:
                continue
            live.add(si.index)
            so = sinks_by_idx.get(si.sink)
            on_channel = so is not None and so.name.startswith(self.OUR_PREFIX)
            if not on_channel:
                if si.index in self._muted_controller_streams:
                    try: self.pulse.sink_input_mute(si.index, False)
                    except Exception as e:
                        if not is_index_error(e): log_once("HAPTICS", f"{si.index}: {e}")
                    self._muted_controller_streams.discard(si.index)
                continue
            dest = sinks_by_name.get(target)
            tries, last = self._move_attempts.get(si.index, (0, 0.0))
            if dest is not None and tries < 5 and now - last >= 1.5 * tries:
                self._move_attempts[si.index] = (tries + 1, now)
                try: self.pulse.sink_input_move(si.index, dest.index)
                except Exception as e:
                    if not is_index_error(e): log_once("HAPTICS", f"{si.index}: {e}")
            elif dest is None and si.index not in self._muted_controller_streams:
                try:
                    self.pulse.sink_input_mute(si.index, True)
                    self._muted_controller_streams.add(si.index)
                except Exception as e:
                    if not is_index_error(e): log_once("HAPTICS", f"{si.index}: {e}")
        self._muted_controller_streams &= live

    def _should_ignore_sink_input(self, si) -> bool:
        """Ignora streams del sistema que no queremos mostrar."""
        try:
            binary = (si.proplist.get("application.process.binary", "") or "").lower()
            app_name = (si.proplist.get("application.name", "") or "").lower()
            node_name = (si.proplist.get("node.name", "") or "").lower()

            # speech-dispatcher y sus drivers (dummy, espeak, festival, etc.)
            if binary.startswith("sd_") or app_name.startswith("speech-dispatcher"):
                return True
            if "speech-dispatcher" in node_name:
                return True

            # Vibración/altavoz de un mando: no es audio para los canales
            if self._controller_target(si):
                return True

            # Otros streams internos comunes que no aportan nada al usuario
            ignored_binaries = {
                "pipewire", "wireplumber", "pulseaudio",
                "gnome-shell", "plasmashell",
            }
            if binary in ignored_binaries:
                return True
        except Exception:
            pass
        return False

    def _move_stream(self, si_index: int, target_sink_name: str) -> bool:
        si_info = None
        try:
            for si in self.pulse.sink_input_list():
                if si.index == si_index: si_info = si; break
        except Exception: return False
        if si_info is None: return False
        # Primero por la conexión que ya está abierta (al momento, sin lanzar
        # procesos); pactl solo de respaldo y con poco tiempo: esto corre en
        # el hilo de audio y un pactl colgado lo paraba hasta 3 s
        moved, err = False, None
        idx = self._get_sink_index(target_sink_name)
        if idx is not None:
            try:
                self.pulse.sink_input_move(si_index, idx)
                moved = True
            except Exception as e:
                err = e
        if not moved and HAS_PACTL:
            try:
                r = subprocess.run(
                    ["pactl", "move-sink-input", str(si_index), target_sink_name],
                    capture_output=True, text=True, timeout=1)
                moved = r.returncode == 0
            except Exception: pass
        if not moved and err is not None and not is_index_error(err):
            log_once("MOVE", f"{si_index} -> {target_sink_name}: {err}")
        return moved

    def _get_current_channels_raw(self, sinks=None):
        res = {}
        if not self.pulse: return res
        for s in (sinks if sinks is not None else self.pulse.sink_list()):
            if s.name != self.MASTER_SINK_NAME and s.name.startswith(self.CHANNEL_PREFIX):
                res[s.name] = {"sink_name": s.name, "sink_index": s.index,
                               "description": s.description}
        return res

    def _get_physical_sinks_raw(self, sinks=None):
        if not self.pulse: return []
        return [{"name": s.name, "description": s.description, "rank": self._sink_rank(s)}
                for s in (sinks if sinks is not None else self.pulse.sink_list())
                if not s.name.startswith(self.OUR_PREFIX)]
