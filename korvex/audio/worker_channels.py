"""Canales: volumen, mute, orden, tope, ecualizador, crear/borrar/renombrar."""

import time
from typing import Dict, List

import pulsectl
from PyQt6.QtCore import pyqtSlot

from korvex.actions import STEP
from korvex.audio.filters import EQ_MODES, active_eq, clean_eq, clean_eq_pro, clean_eq_mode
from korvex.audio.util import generate_sink_name, is_index_error, sanitize_channel_name
from korvex.i18n import tr
from korvex.log import log, log_limited


class ChannelsMixin:

    def _channel_eq_cfg(self, sink_name: str) -> dict:
        """Ajustes de los dos ecualizadores del canal y cuál suena."""
        for c in self.config.get("channels", []):
            if c.get("sink_name") == sink_name:
                return {"eq": clean_eq(c.get("eq")), "eq_pro": clean_eq_pro(c.get("eq_pro")),
                        "eq_mode": clean_eq_mode(c.get("eq_mode"))}
        return {"eq": clean_eq(None), "eq_pro": clean_eq_pro(None), "eq_mode": "simple"}

    def _channel_eq(self, sink_name: str) -> List[float]:
        """Las ganancias que suenan en el canal (3 o 10 bandas según el modo)."""
        c = self._channel_eq_cfg(sink_name)
        return active_eq(c["eq_mode"], c["eq"], c["eq_pro"])

    # ------------------------------------------------------------------
    # MODELO DE VOLUMEN
    # El fader y el MUTE de un canal actúan SOLO sobre su sink (korvex_ch_*).
    # Antes se aplicaban también a cada app: el volumen contaba dos veces
    # (30 % sonaba como 9 %) y, tras reiniciar, el sink volvía al 100 % y el
    # canal sonaba de golpe más fuerte. El volumen propio de cada app ya no
    # se toca (salvo para deshacer lo que hicieron versiones anteriores o el
    # cierre de la app; ver _restore_app_volumes).
    # ------------------------------------------------------------------
    def _apply_channel_sink_state(self, sink_name: str):
        """Pone el sink del canal al volumen/mute guardados."""
        if not self.pulse or sink_name not in self._channel_volumes: return
        idx = self._get_sink_index(sink_name)
        if idx is None: return
        try:
            info = self.pulse.sink_info(idx)
            n = len(info.volume.values) if info.volume and info.volume.values else 2
            cap = self._volume_cap()
            if cap and self._channel_volumes.get(sink_name, 100) > cap:
                self._channel_volumes[sink_name] = cap
            vol = self._effective_volume(sink_name) / 100.0
            self._last_sink_set[sink_name] = time.time()
            self.pulse.sink_volume_set(idx, pulsectl.PulseVolumeInfo([vol] * n))
            self.pulse.sink_mute(idx, bool(self._channel_mutes.get(sink_name, False)))
        except Exception as e:
            if not is_index_error(e): log("ERROR", f"vol/mute {sink_name}: {e}")

    def _sync_channel_from_sink(self, sink_name: str, so, now: float):
        """Compara el sink con lo guardado. Nada más crear los sinks, WirePlumber
        les pone el último volumen que recuerda: durante unos segundos manda lo
        guardado. Después, un cambio hecho fuera (control de volumen de KDE,
        pavucontrol…) se adopta para que el fader lo refleje."""
        # OJO: pulse.sink_mute(idx) con un solo argumento MUTEA: el estado se
        # lee siempre del objeto sink.
        svol = max(0, min(100, int(round(so.volume.value_flat * 100)))) if so.volume else 100
        smute = bool(so.mute)
        if sink_name not in self._channel_volumes:
            self._channel_volumes[sink_name] = svol
            self._channel_mutes[sink_name] = smute
            self._save_config(); return
        want_vol = self._effective_volume(sink_name)
        want_mute = bool(self._channel_mutes.get(sink_name, False))
        if abs(svol - want_vol) <= (1 if want_vol != self._channel_volumes[sink_name] else 0) \
                and smute == want_mute: return
        if now - max(self._graph_ready_at, self._last_sink_set.get(sink_name, 0.0)) < 5.0 \
                or want_vol != self._channel_volumes[sink_name]:
            # (durante el ducking el sink está bajado a propósito: no es un cambio externo)
            self._apply_channel_sink_state(sink_name)
        else:
            cap = self._volume_cap()
            log("VOLUME", f"{sink_name}: cambiado desde fuera -> {svol}%"
                          f"{' (mute)' if smute else ''}"
                          f"{f' (tope {cap}%)' if cap and svol > cap else ''}")
            self._channel_volumes[sink_name] = min(svol, cap) if cap else svol
            self._channel_mutes[sink_name] = smute
            self._save_config()
            if cap and svol > cap: self._apply_channel_sink_state(sink_name)

    @pyqtSlot(str, int)
    def set_volume(self, sink_name, volume):
        if not self._try_lock(timeout=2.0): return
        try:
            volume = max(0, min(self._volume_cap() or 100, int(volume)))
            self._channel_volumes[sink_name] = volume
            self._save_config()
            self._apply_channel_sink_state(sink_name)
        except Exception as e:
            log("ERROR", f"set_volume: {e}")
        finally: self._unlock()

    @pyqtSlot(str)
    def toggle_mute(self, sink_name):
        if not self._try_lock(timeout=2.0): return
        try:
            new_mute = not self._channel_mutes.get(sink_name, False)
            self._channel_mutes[sink_name] = new_mute
            self._channel_volumes.setdefault(sink_name, 100)
            self._save_config()
            self._apply_channel_sink_state(sink_name)
        except Exception as e:
            log("ERROR", f"toggle_mute: {e}")
        finally: self._unlock()

    # ------------------------------------------------------------------
    # Orden de los canales y tope de volumen
    # ------------------------------------------------------------------
    def _channel_order(self, sinks: List[str]) -> List[str]:
        """System primero; después el orden guardado (config["channels"]) y,
        al final, cualquier canal que no esté en la config."""
        sys_sink = f"{self.CHANNEL_PREFIX}system"
        order = [sys_sink] if sys_sink in sinks else []
        for c in self.config.get("channels", []):
            sn = c.get("sink_name", "")
            if sn in sinks and sn not in order: order.append(sn)
        order += sorted(sn for sn in sinks if sn not in order)
        return order

    @pyqtSlot(list)
    def reorder_channels(self, order):
        """Nuevo orden de los canales (arrastrar en el Mezclador). System no se mueve."""
        try:
            sys_sink = f"{self.CHANNEL_PREFIX}system"
            rank = {sn: i for i, sn in enumerate(o for o in order if o != sys_sink)}
            chans = self.config.get("channels", [])
            system = [c for c in chans if c.get("sink_name") == sys_sink or
                      c.get("name") == self.SYSTEM_CHANNEL_VISIBLE_NAME]
            rest = [c for c in chans if c not in system]
            rest.sort(key=lambda c: rank.get(c.get("sink_name", ""), len(rank)))
            if system + rest != chans:
                self.config["channels"] = system + rest
                self._save_config()
        except Exception as e:
            log("ERROR", f"reorder_channels: {e}")

    def _volume_cap(self) -> int:
        try: cap = int(self.config.get("volume_cap", 0) or 0)
        except (TypeError, ValueError): cap = 0
        return cap if 10 <= cap <= 100 else 0

    @pyqtSlot(int)
    def set_volume_cap(self, cap):
        """Tope de seguridad: ningún canal puede pasar de `cap` % (0 = sin tope)."""
        if not self._try_lock(timeout=2.0):
            self.config["volume_cap"] = int(cap); self._save_config(); return
        try:
            self.config["volume_cap"] = int(cap)
            cap = self._volume_cap()
            if cap:
                for sn, v in list(self._channel_volumes.items()):
                    if v > cap:
                        self._channel_volumes[sn] = cap
                        self._apply_channel_sink_state(sn)
                log("VOLUME", f"Tope de volumen: {cap}%")
            self._save_config()
        except Exception as e:
            log("ERROR", f"set_volume_cap: {e}")
        finally: self._unlock()

    @pyqtSlot(str, str, int)
    def channel_action(self, action, channel, value=-1):
        """Atajos, --action y bandeja: "mute", "up", "down", "set" (con `value`
        0-100; en up/down, `value` > 0 es el paso), "eq" o "night" sobre un canal (por nombre visible o sink); canal "*" +
        "mute" = mutear/desmutear todos. Avisa del resultado (action_feedback)."""
        if self.stop_pending: return
        sinks = list(self._channel_volumes)
        if channel == "*" and action == "mute":
            targets = sinks
        else:
            targets = [sn for sn in sinks if sn == channel] or \
                [sn for sn, d in self._channel_descriptions().items()
                 if d.lower() == (channel or "").lower()]
        if not targets:
            log_limited("ACTION", f"canal desconocido: {channel!r}"); return
        names = self._channel_descriptions()
        sn = targets[0]
        if action == "eq":
            self._channel_eq_toggle(sn, names.get(sn, sn)); return
        if action == "night":
            self._channel_night_toggle(sn, names.get(sn, sn)); return
        if action == "mute":
            if channel == "*":
                new = not all(self._channel_mutes.get(t, False) for t in targets)
                for t in targets:
                    if self._channel_mutes.get(t, False) != new: self.toggle_mute(t)
                self.action_feedback.emit({"kind": "all", "mute": new})
                return
            self.toggle_mute(sn)
        elif action in ("up", "down", "set"):
            cur = self._channel_volumes.get(sn, 100)
            if action == "set":
                if value is None or value < 0: return
                new_vol = value
            else:
                step = value if value is not None and 0 < value <= 100 else STEP
                new_vol = cur + (step if action == "up" else -step)
            self.set_volume(sn, new_vol)
        else:
            log_limited("ACTION", f"acción desconocida: {action!r}"); return
        self.action_feedback.emit({"kind": "channel", "name": names.get(sn, sn),
                                   "volume": self._channel_volumes.get(sn, 100),
                                   "mute": bool(self._channel_mutes.get(sn, False))})

    def _channel_descriptions(self) -> Dict[str, str]:
        res = {}
        for c in self.config.get("channels", []):
            if c.get("sink_name"): res[c["sink_name"]] = c.get("name", "")
        res.setdefault(f"{self.CHANNEL_PREFIX}system", self.SYSTEM_CHANNEL_VISIBLE_NAME)
        return res

    @pyqtSlot(str, dict)
    def set_channel_eq_settings(self, sink_name, changes):
        """Ecualizador del canal desde la página Ecualizador: solo las claves que
        vengan ("eq": 3 ganancias, "eq_pro": 10, "eq_mode": "simple"/"pro")."""
        if not self._try_lock(timeout=2.0): return
        try:
            for c in self.config.get("channels", []):
                if c.get("sink_name") == sink_name:
                    if "eq" in changes: c["eq"] = clean_eq(changes["eq"])
                    if "eq_pro" in changes: c["eq_pro"] = clean_eq_pro(changes["eq_pro"])
                    if changes.get("eq_mode") in EQ_MODES: c["eq_mode"] = changes["eq_mode"]
                    if "night" in changes: c["night"] = bool(changes["night"])
                    break
            self._save_config()
            # Si su filtro había fallado, al tocar el EQ se vuelve a probar
            self._fx_broken.discard(sink_name)
            for k in [k for k in self._fx_fails if k.startswith(f"lb:{sink_name}->")]:
                self._fx_fails.pop(k)
            self._sync_channel_links(only=sink_name)
        except Exception as e:
            log("ERROR", f"set_channel_eq_settings: {e}")
        finally: self._unlock()

    @pyqtSlot(str, bool)
    def set_eq_bypass(self, key, on):
        """«Comparar»: quita el EQ de un canal (o del micro, key "mic") mientras
        dure, en directo y sin tocar lo guardado."""
        if not self._try_lock(timeout=2.0): return
        try:
            self._apply_eq_bypass(key, bool(on))
        except Exception as e:
            log("ERROR", f"set_eq_bypass: {e}")
        finally: self._unlock()

    def _apply_eq_bypass(self, key: str, on: bool):
        if on == (key in self._eq_bypass): return
        if on: self._eq_bypass.add(key)
        else: self._eq_bypass.discard(key)
        if key == "mic":
            self._sync_mic(self.pulse.source_list(), time.time())
        else:
            self._sync_channel_links(only=key)

    @pyqtSlot(str)
    def add_channel(self, visible_name):
        visible_name = sanitize_channel_name(visible_name)
        if not visible_name:
            self.operation_finished.emit(False, tr("Nombre vacío")); return
        if not self._check_lock(): return
        try:
            raw = self._get_current_channels_raw()
            if any(i["description"] == visible_name for i in raw.values()):
                raise ValueError(tr("Ya existe un canal con ese nombre"))
            sn = generate_sink_name(visible_name)
            if self._sink_exists(sn):
                b, i = sn, 2
                while self._sink_exists(f"{b}_{i}"): i += 1
                sn = f"{b}_{i}"
            mid = self._create_null_sink(sn, visible_name)
            if mid is None: raise RuntimeError(tr("No se pudo crear el canal"))
            if not self._sync_channel_links(only=sn):
                for k in (f"lb:{sn}->master", f"lb:{sn}->master2", f"sink:{sn}"):
                    self._unload_module(k)
                raise RuntimeError(tr("No se pudo conectar el canal a la mezcla"))
            self.config.setdefault("channels", []).append(
                {"name": visible_name, "sink_name": sn})
            self._channel_volumes[sn] = 100
            self._channel_mutes[sn] = False
            self._save_config()
            self._apply_channel_sink_state(sn)
            self._start_peak_reader(sn)
            self.operation_finished.emit(True, tr("Canal creado"))
        except Exception as e:
            log("ERROR", f"add_channel: {e}")
            self.operation_finished.emit(False, str(e))
        finally: self._unlock()

    @pyqtSlot(str)
    def remove_channel(self, sink_name):
        if not self._check_lock(): return
        try:
            raw = self._get_current_channels_raw()
            info = raw.get(sink_name)
            if not info: raise ValueError(tr("Canal no encontrado"))
            if info["description"] == self.SYSTEM_CHANNEL_VISIBLE_NAME:
                raise ValueError(tr("No se puede borrar System"))
            sys_sink_name = f"{self.CHANNEL_PREFIX}system"
            sys_idx = self._get_sink_index(sys_sink_name)
            if sys_idx is not None:
                for si in self.pulse.sink_input_list():
                    if self._is_our_loopback(si): continue
                    if self._should_ignore_sink_input(si): continue
                    if si.sink == info["sink_index"]:
                        if self._sink_input_exists(si.index):
                            try: self.pulse.sink_input_move(si.index, sys_idx)
                            except Exception as e:
                                if not is_index_error(e):
                                    log("ERROR", f"mover {si.index} a System: {e}")
            dead_name = info["description"]
            for b, c in list(self.config.get("assignments", {}).items()):
                if c == dead_name:
                    self.config["assignments"][b] = self.SYSTEM_CHANNEL_VISIBLE_NAME
            auto = self.config.get("auto_assign")
            if isinstance(auto, dict) and auto.get("channel") == dead_name:
                auto["channel"] = ""; auto["enabled"] = False
            # El ducking no puede seguir apuntando a un canal que ya no existe
            # (si luego se creaba otro con el mismo nombre, heredaba el papel)
            duck = self.config.get("ducking")
            if isinstance(duck, dict):
                if duck.get("trigger") == sink_name:
                    duck["trigger"] = ""; duck["enabled"] = False
                    self._sync_ducking(set(self._channel_volumes) - {sink_name})
                if isinstance(duck.get("targets"), list):
                    duck["targets"] = [t for t in duck["targets"] if t != sink_name]
            self._stop_peak_reader(sink_name)
            self._unload_module(f"lb:{sink_name}->master")
            self._unload_module(f"lb:{sink_name}->master2")
            self._stop_fx(f"lb:{sink_name}->")
            self._unload_module(f"sink:{sink_name}")
            self.config["channels"] = [c for c in self.config.get("channels", [])
                                       if c.get("sink_name") != sink_name]
            self._channel_volumes.pop(sink_name, None)
            self._channel_mutes.pop(sink_name, None)
            self._eq_bypass.discard(sink_name); self._fx_broken.discard(sink_name)
            self._save_config()
            self.operation_finished.emit(True, tr("Canal borrado"))
        except Exception as e:
            log("ERROR", f"remove_channel: {e}")
            self.operation_finished.emit(False, str(e))
        finally: self._unlock()

    @pyqtSlot(str, str)
    def rename_channel(self, old_sink_name, new_visible_name):
        new_visible_name = sanitize_channel_name(new_visible_name)
        if not new_visible_name:
            self.operation_finished.emit(False, tr("Nombre vacío")); return
        if not self._check_lock(): return
        try:
            raw = self._get_current_channels_raw()
            info = raw.get(old_sink_name)
            if not info: raise ValueError(tr("Canal no encontrado"))
            if info["description"] == self.SYSTEM_CHANNEL_VISIBLE_NAME:
                raise ValueError(tr("No se puede renombrar System"))
            if info["description"] == new_visible_name:
                self.operation_finished.emit(True, tr("Sin cambios")); return
            if any(i["description"] == new_visible_name for i in raw.values()):
                raise ValueError(tr("Ya existe un canal con ese nombre"))
            self._recreate_channel_sink(old_sink_name, info["description"], new_visible_name)
            for c in self.config.get("channels", []):
                if c.get("sink_name") == old_sink_name: c["name"] = new_visible_name
            for b, c in self.config.get("assignments", {}).items():
                if c == info["description"]:
                    self.config["assignments"][b] = new_visible_name
            auto = self.config.get("auto_assign")
            if isinstance(auto, dict) and auto.get("channel") == info["description"]:
                auto["channel"] = new_visible_name
            self._save_config()
            self.operation_finished.emit(True, tr("Renombrado"))
        except Exception as e:
            log("ERROR", f"rename_channel: {e}")
            self.operation_finished.emit(False, str(e))
        finally: self._unlock()

    def _recreate_channel_sink(self, sink_name: str, old_desc: str, new_desc: str):
        """pulsectl no permite cambiar device.description de un sink, así que se
        recrea el null-sink con el MISMO sink_name (volumen, mute y config siguen
        valiendo) y se devuelven a él las apps que estaban sonando."""
        old_idx = self._get_sink_index(sink_name)
        streams = []
        if old_idx is not None:
            for si in self.pulse.sink_input_list():
                if self._is_our_loopback(si): continue
                if si.sink == old_idx: streams.append(si.index)
        if f"sink:{sink_name}" not in self._module_ids:
            self._track_existing_sink_module(sink_name)
        self._stop_peak_reader(sink_name)
        links = (f"lb:{sink_name}->master", f"lb:{sink_name}->master2")
        for k in links: self._unload_module(k)
        self._stop_fx(f"lb:{sink_name}->")
        self._unload_module(f"sink:{sink_name}")
        self._sink_name_to_index.pop(sink_name, None)

        def build(desc):
            if self._create_null_sink(sink_name, desc) is None: return False
            return self._sync_channel_links(only=sink_name)

        ok = build(new_desc)
        if not ok:
            # Deshacer: volver a dejar el canal como estaba
            for k in links: self._unload_module(k)
            self._unload_module(f"sink:{sink_name}")
            build(old_desc)
        self._sink_name_to_index.pop(sink_name, None)
        # El sink nuevo nace al 100 % y sin mute: se le devuelve su estado
        # ANTES de traer las apps, para que no suenen un instante más fuerte.
        self._channel_volumes.setdefault(sink_name, 100)
        self._apply_channel_sink_state(sink_name)
        for si_idx in streams:
            self._move_stream(si_idx, sink_name)
        self._start_peak_reader(sink_name)
        if not ok:
            raise RuntimeError(tr("No se pudo recrear el canal con el nuevo nombre"))
