"""Salidas: principal, segunda salida, retardos y ruta de cada canal."""

import subprocess, time
from typing import List, Optional

import pulsectl
from PyQt6.QtCore import pyqtSlot

from korvex.audio.filters import FilterProcess, dynamics_available, eq_is_flat, normalize_eq
from korvex.audio.loopback import LoopbackProcess
from korvex.audio.util import is_index_error
from korvex.i18n import tr
from korvex.audio.tools import HAS_PACTL
from korvex.log import log, log_limited, log_once


class RoutingMixin:

    # ------------------------------------------------------------------
    # SALIDAS: principal y segunda (opcional)
    # Cada canal entra en el Master Mix (salida principal), en el Second Mix
    # (segunda salida) o en los dos, según su "route". Cada mezcla va a su
    # dispositivo con un loopback (o pw-loopback si lleva retardo).
    # ------------------------------------------------------------------
    def _second_cfg(self) -> dict:
        sc = self.config.get("second_output")
        sc = sc if isinstance(sc, dict) else {}
        def num(k, d, lo, hi):
            try: return max(lo, min(hi, int(sc.get(k, d))))
            except (TypeError, ValueError): return d
        return {"enabled": bool(sc.get("enabled")), "sink": str(sc.get("sink") or ""),
                "desc": str(sc.get("desc") or ""), "volume": num("volume", 100, 0, 100),
                "delay_ms": num("delay_ms", 0, 0, 1000)}

    def _second_enabled(self) -> bool:
        sc = self._second_cfg()
        return sc["enabled"] and bool(sc["sink"])

    def _main_delay(self) -> int:
        try: return max(0, min(1000, int(self.config.get("main_delay_ms", 0) or 0)))
        except (TypeError, ValueError): return 0

    def _channel_route(self, sink_name: str) -> str:
        for c in self.config.get("channels", []):
            if c.get("sink_name") == sink_name:
                r = c.get("route", "both")
                return r if r in self.ROUTES else "both"
        return "both"

    def _wanted_mixes(self, sink_name: str) -> set:
        if not self._second_enabled(): return {"master"}
        r = self._channel_route(sink_name)
        return {"master", "master2"} if r == "both" else ({"master"} if r == "main" else {"master2"})

    def _sync_channel_links(self, only: Optional[str] = None) -> bool:
        """Crea/quita los loopbacks canal -> mezcla según la ruta de cada canal.
        Devuelve False si alguno que hacía falta no se pudo crear."""
        if not self.pulse: return False
        try: existing = {s.name for s in self.pulse.sink_list()}
        except Exception: existing = set()
        ok = True
        chans = [only] if only else list(self._get_current_channels_raw().keys())
        for sn in chans:
            want = self._wanted_mixes(sn)
            eq = self._channel_eq(sn)
            night = self._channel_night(sn) and dynamics_available()
            # Un canal cuyo filtro falla una y otra vez suena sin ecualizar:
            # mejor sin EQ que en silencio
            use_fx = (not eq_is_flat(eq) or night) and self._fx_supported() \
                and sn not in self._fx_broken
            # «Comparar»: el EQ a 0 en directo, sin tocar lo guardado
            live_eq = [0.0] * len(eq) if sn in self._eq_bypass else eq
            for mix, mix_sink in (("master", self.MASTER_SINK_NAME),
                                  ("master2", self.MASTER2_SINK_NAME)):
                key = f"lb:{sn}->{mix}"
                if mix in want and mix_sink in existing:
                    if use_fx:
                        # Con ecualizador: el enlace es un filtro de PipeWire
                        self._unload_module(key)
                        fx = self._fx.get(key)
                        # Modo noche: compresor + limitador, después del EQ
                        new = FilterProcess(f"{sn[len(self.CHANNEL_PREFIX):]}_{mix}", sn, True,
                                            {"target.object": mix_sink}, 2, live_eq,
                                            comp="night" if night else "", limiter=night)
                        restart = fx is None or fx.structure() != new.structure() \
                            or not fx.alive()
                        if not restart and fx.eq != normalize_eq(live_eq) \
                                and not fx.set_params(live_eq, 0):
                            restart = True
                        if restart:
                            if fx: fx.stop()
                            self._fx.pop(key, None)
                            if new.start():
                                self._fx[key] = new
                            else:
                                # Ni siquiera arranca (p. ej. falta el programa
                                # pipewire): el canal sigue sonando sin EQ
                                self._fx_give_up(sn, retry=False)
                                return self._sync_channel_links(only) and ok
                    else:
                        fx = self._fx.pop(key, None)
                        if fx: fx.stop()
                        if key not in self._module_ids:
                            if self._load_module("module-loopback",
                                    f"source={sn}.monitor sink={mix_sink} "
                                    f"source_dont_move=true sink_dont_move=true{self._lb_extra}",
                                    key) is None:
                                ok = False
                else:
                    if key in self._module_ids: self._unload_module(key)
                    fx = self._fx.pop(key, None)
                    if fx: fx.stop()
        return ok

    # Contramedidas por si un filtro se cae (no debería): cuántas caídas
    # seguidas se aguantan y qué cuenta como «se cayó nada más arrancar»
    FX_FAIL_LIMIT = 3
    FX_QUICK_DEATH = 30.0

    def _note_fx_death(self, key: str, fx: FilterProcess, now: float) -> int:
        """Apunta una caída del filtro y devuelve cuántas lleva seguidas."""
        quick = now - fx.started_at < self.FX_QUICK_DEATH
        n = self._fx_fails.get(key, 0) + 1 if quick else 1
        self._fx_fails[key] = n
        return n

    def _watch_channel_fx(self, now: float):
        """Filtros de EQ de los canales: relanzar si se cierran (como mucho cada
        5 s) y, si se caen una y otra vez, quitar el EQ de ese canal para que
        no se quede en silencio."""
        for key, fx in list(self._fx.items()):
            if not key.startswith(("lb:", "out:")) or self._fx.get(key) is not fx: continue
            if fx.alive():
                if now - fx.started_at > self.FX_QUICK_DEATH: self._fx_fails.pop(key, None)
                continue
            if now - fx.started_at <= 5.0: continue
            n = self._note_fx_death(key, fx, now)
            if n >= self.FX_FAIL_LIMIT:
                if key.startswith("out:"): self._limiter_give_up()
                else: self._fx_give_up(key[3:].split("->", 1)[0])
            else:
                log("FX", f"{fx.name}: el filtro se cerró ({n}/{self.FX_FAIL_LIMIT}); se relanza")
                fx.start()

    def _fx_give_up(self, sn: str, retry: bool = True):
        """El EQ de este canal no funciona: el canal vuelve a la conexión
        normal (sin EQ) y se avisa una vez. Se reintenta al tocar su EQ."""
        if sn in self._fx_broken: return
        self._fx_broken.add(sn)
        for k in [k for k in self._fx_fails if k.startswith(f"lb:{sn}->")]:
            self._fx_fails.pop(k)
        self._stop_fx(f"lb:{sn}->")
        log("FX", f"{sn}: el filtro del ecualizador falla; el canal sigue sin ecualizar")
        name = self._channel_descriptions().get(sn, sn)
        self.notice.emit(tr("El ecualizador de «{name}» ha fallado y se ha desactivado para "
                            "que el canal siga sonando. Se volverá a probar cuando cambies "
                            "su ecualizador.", name=name))
        if retry: self._sync_channel_links(only=sn)

    def _limiter_give_up(self):
        """El limitador de la salida falla: la salida vuelve al enlace normal
        (sin limitador) para no quedarse sin sonido."""
        if self._limiter_broken: return
        self._limiter_broken = True
        self._fx_fails = {k: v for k, v in self._fx_fails.items() if not k.startswith("out:")}
        self._stop_fx("out:")
        log("FX", "el limitador de la salida falla; la salida sigue sin él")
        self.notice.emit(tr("El limitador de la salida ha fallado y se ha desactivado para "
                            "que no te quedes sin sonido. Se volverá a probar cuando lo "
                            "actives de nuevo."))
        self._update_output_routing(); self._update_second_routing()

    def _channel_night(self, sink_name: str) -> bool:
        for c in self.config.get("channels", []):
            if c.get("sink_name") == sink_name: return bool(c.get("night"))
        return False

    def _limiter_wanted(self) -> bool:
        """Limitador de protección en las salidas (desactivado de fábrica)."""
        return bool(self.config.get("limiter")) and self._fx_supported() \
            and dynamics_available() and not self._limiter_broken

    def _fx_supported(self) -> bool:
        """Los filtros (EQ, micro) necesitan PipeWire con sus herramientas."""
        return self._has_fx

    def _stop_fx(self, prefix: str = ""):
        for k in [k for k in self._fx if k.startswith(prefix)]:
            self._fx.pop(k).stop()

    def _recreate_channel_loopbacks(self):
        if not self.pulse: return
        for k in [k for k in self._module_ids
                  if k.startswith("lb:") and (k.endswith("->master") or k.endswith("->master2"))]:
            self._unload_module(k)
        self._stop_fx("lb:")
        self._sync_channel_links()

    def _ensure_second_mix(self):
        """Crea (o quita) la mezcla de la segunda salida."""
        if self._second_enabled():
            if not self._sink_exists(self.MASTER2_SINK_NAME):
                self._create_null_sink(self.MASTER2_SINK_NAME, "KORVEX Second Mix")
            else:
                self._track_existing_sink_module(self.MASTER2_SINK_NAME)
            self._apply_second_volume()
        else:
            for k in [k for k in self._module_ids if k.endswith("->master2")]:
                self._unload_module(k)
            for k in [k for k in self._fx if k.endswith("->master2")]:
                self._fx.pop(k).stop()
            self._set_output_link("second", self.MASTER2_SINK_NAME, "", 0)
            self._unload_module(f"sink:{self.MASTER2_SINK_NAME}")
            self._active_second = ""

    def _apply_second_volume(self):
        idx = self._get_sink_index(self.MASTER2_SINK_NAME)
        if idx is None: return
        try:
            info = self.pulse.sink_info(idx)
            n = len(info.volume.values) if info.volume and info.volume.values else 2
            self._last_sink_set[self.MASTER2_SINK_NAME] = time.time()
            self.pulse.sink_volume_set(idx, pulsectl.PulseVolumeInfo(
                [self._second_cfg()["volume"] / 100.0] * n))
        except Exception as e:
            if not is_index_error(e): log("ERROR", f"volumen segunda salida: {e}")

    def _stop_links(self):
        for link in self._links.values(): link.stop()
        self._links.clear()

    def _set_output_link(self, which: str, mix_sink: str, target: str, delay_ms: int) -> bool:
        """Mezcla -> dispositivo. Sin retardo: module-loopback (lo de siempre);
        con retardo: pw-loopback. target vacío = quitar el enlace."""
        key = "lb:master->output" if which == "main" else "lb:master2->output"
        fkey = f"out:{which}"
        link = self._links.get(which)
        if not target or not self._limiter_wanted():
            fx = self._fx.pop(fkey, None)
            if fx: fx.stop()
        if not target:
            self._unload_module(key)
            if link: link.stop(); self._links.pop(which, None)
            return False
        if self._limiter_wanted():
            # Con limitador: el enlace es un filtro (que lleva también el retardo)
            self._unload_module(key)
            if link: link.stop(); self._links.pop(which, None)
            new = FilterProcess(f"out_{which}", mix_sink, True, {"target.object": target}, 2,
                                None, limiter=True, delay_ms=delay_ms)
            fx = self._fx.get(fkey)
            if fx is not None and fx.structure() == new.structure() and fx.alive():
                return True
            if fx: fx.stop()
            self._fx.pop(fkey, None)
            if new.start():
                self._fx[fkey] = new
                return True
            self._limiter_give_up()      # rehace las salidas sin limitador
            return bool(self._active_output if which == "main" else self._active_second)
        if delay_ms > 0 and self._has_pw_loopback:
            self._unload_module(key)
            if link and link.matches(mix_sink, target, delay_ms) and link.alive():
                return True
            if link: link.stop()
            link = LoopbackProcess(which, mix_sink, target, delay_ms)
            if link.start():
                self._links[which] = link
                return True
            self._links.pop(which, None)
            return False
        if link: link.stop(); self._links.pop(which, None)
        self._unload_module(key)
        return self._load_module("module-loopback",
            f"source={mix_sink}.monitor sink={target} "
            f"source_dont_move=true sink_dont_move=true{self._lb_extra}", key) is not None

    def _second_target(self, phys_names: List[str]) -> str:
        """Dispositivo de la segunda salida si está conectado y no es el mismo
        al que ya va la principal (sonaría todo dos veces)."""
        if not self._second_enabled(): return ""
        sink = self._second_cfg()["sink"]
        return sink if sink in phys_names and sink != self._active_output else ""

    def _update_second_routing(self):
        if not self.pulse: return
        phys = [d["name"] for d in self._get_physical_sinks_raw()]
        target = self._second_target(phys)
        ok = self._set_output_link("second", self.MASTER2_SINK_NAME, target,
                                   self._second_cfg()["delay_ms"])
        self._active_second = target if ok else ""
        if self._second_enabled() and not target:
            log_once("OUTPUT", f"Segunda salida '{self._second_cfg()['sink']}' no conectada")

    def _pick_output_target(self, physical: List[dict]) -> str:
        """La salida elegida si está conectada; si no (p. ej. auriculares
        Bluetooth apagados), un respaldo para no quedarse sin sonido: la que
        sonaba, la que había por defecto o, si no, la que elegiría WirePlumber
        (dispositivo real con más prioridad, no un sink virtual)."""
        names = [d["name"] for d in physical]
        preferred = self.config.get("output_sink", "")
        if preferred in names: return preferred
        if self._second_enabled():
            # De respaldo nunca el de la segunda salida: sonaría todo dos veces
            second = self._second_cfg()["sink"]
            physical = [d for d in physical if d["name"] != second]
            names = [d["name"] for d in physical]
        for cand in (self._active_output, self._original_default_sink_name):
            if cand and cand in names: return cand
        if not physical: return ""
        return max(physical, key=lambda d: d.get("rank", (0, 0)))["name"]

    @staticmethod
    def _sink_rank(s) -> tuple:
        pl = s.proplist or {}
        virtual = (s.name == "auto_null" or
                   (not pl.get("device.api") and
                    "null" in (pl.get("factory.name", "") or "")))
        try: prio = int(pl.get("priority.session", "0") or 0)
        except ValueError: prio = 0
        return (0 if virtual else 1, prio)

    def _update_output_routing(self):
        if not self.pulse: return
        target = self._pick_output_target(self._get_physical_sinks_raw())
        self._active_output = ""
        ok = self._set_output_link("main", self.MASTER_SINK_NAME, target, self._main_delay())
        if target:
            if ok:
                self._active_output = target
            if not self.config.get("output_sink"):
                # Primera vez: se guarda como preferida. Un respaldo temporal
                # NO sobrescribe la preferencia del usuario.
                self.config["output_sink"] = target
                self._save_config()
        preferred = self.config.get("output_sink", "")
        if preferred and target and preferred != target:
            log("OUTPUT", f"'{preferred}' no está conectada; usando '{target}' de respaldo")
        elif not target:
            log("OUTPUT", "No hay ningún dispositivo de salida físico disponible")

    def _enforce_default_sink(self, current: Optional[str] = None):
        """Las apps deben entrar por un canal. Si la salida por defecto acaba en
        el Master o en un dispositivo físico (WirePlumber la cambia sola al
        desconectar/conectar auriculares), se devuelve a System."""
        if current is None:
            try:
                current = self.pulse.server_info().default_sink_name or ""
            except Exception as e:
                log_once("POLL", f"server_info: {e}"); return
        if current.startswith(self.CHANNEL_PREFIX):
            self._stale_default = ""; return
        now = time.time()
        # pipewire-pulse a veces deja a KORVEX con una copia vieja de la
        # salida por defecto: ya está en System, pero esta conexión sigue
        # diciendo la de antes y, como ponerla otra vez no cambia nada, no
        # avisa y no se corrige nunca. KORVEX la «arreglaba» 4 veces por
        # segundo sin fin (240 líneas por minuto en el registro). Si se acaba
        # de poner y vuelve a salir la misma, se pregunta con otra conexión.
        stale = getattr(self, "_stale_default", "")
        if current == stale and now - getattr(self, "_stale_checked", 0.0) < 2.0: return
        if now - getattr(self, "_default_set_at", 0.0) < 5.0 or current == stale:
            real = self._fresh_default_sink()
            self._stale_checked = now
            if real.startswith(self.CHANNEL_PREFIX):
                if current != stale:
                    log_once("OUTPUT", "el servidor de audio da a KORVEX una salida por defecto "
                                       "antigua; ya está en su sitio, se ignora")
                self._stale_default = current
                return
        self._stale_default = ""
        so = self._get_sink_by_name(f"{self.CHANNEL_PREFIX}system")
        if so:
            try:
                self.pulse.default_set(so)
                self._default_set_at = now
                if now - self._graph_ready_at > 2.0:   # al arrancar no es noticia
                    log_limited("OUTPUT", f"Salida del sistema '{current}' -> System")
            except Exception as e:
                log_once("POLL", f"default_set: {e}")

    @staticmethod
    def _fresh_default_sink() -> str:
        """La salida por defecto preguntada con una conexión nueva (pactl), o
        "" si no se puede saber."""
        if not HAS_PACTL: return ""
        try:
            r = subprocess.run(["pactl", "get-default-sink"], capture_output=True, text=True,
                               timeout=1.0)
            return r.stdout.strip() if r.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            return ""

    # ------------------------------------------------------------------
    # Segunda salida, retardos y ruta de cada canal
    # ------------------------------------------------------------------
    @pyqtSlot(bool, str)
    def set_second_output(self, enabled, sink_name):
        if not self._check_lock(): return
        try:
            if sink_name and sink_name.startswith(self.OUR_PREFIX):
                raise ValueError(tr("No se puede usar un canal virtual como salida"))
            so = self._get_sink_by_name(sink_name) if sink_name else None
            sc = self.config.setdefault("second_output", {})
            sc["enabled"] = bool(enabled)
            if sink_name:
                sc["sink"] = sink_name
                sc["desc"] = so.description if so else sc.get("desc", sink_name)
            self._save_config()
            self._ensure_second_mix()
            self._sync_channel_links()
            self._update_second_routing()
            log("OUTPUT", f"Segunda salida: {'activada' if enabled else 'desactivada'}"
                          f"{f' -> {sink_name}' if enabled and sink_name else ''}")
        except Exception as e:
            log("ERROR", f"set_second_output: {e}")
            self.operation_finished.emit(False, str(e))
        finally: self._unlock()

    @pyqtSlot(int)
    def set_second_volume(self, volume):
        if not self._try_lock(timeout=1.0): return
        try:
            self.config.setdefault("second_output", {})["volume"] = max(0, min(100, int(volume)))
            self._save_config()
            if self._second_enabled(): self._apply_second_volume()
        except Exception as e:
            log("ERROR", f"set_second_volume: {e}")
        finally: self._unlock()

    @pyqtSlot(str, int)
    def set_output_delay(self, which, ms):
        """Retardo (ms) de la salida "main" o "second" para sincronizarlas."""
        if not self._try_lock(timeout=2.0): return
        try:
            ms = max(0, min(1000, int(ms)))
            if which == "main":
                self.config["main_delay_ms"] = ms
                self._save_config()
                self._update_output_routing()
            elif which == "second":
                self.config.setdefault("second_output", {})["delay_ms"] = ms
                self._save_config()
                self._update_second_routing()
        except Exception as e:
            log("ERROR", f"set_output_delay: {e}")
        finally: self._unlock()

    @pyqtSlot(str, str)
    def set_channel_route(self, sink_name, route):
        if route not in self.ROUTES: return
        if not self._try_lock(timeout=2.0): return
        try:
            for c in self.config.get("channels", []):
                if c.get("sink_name") == sink_name:
                    c["route"] = route; break
            self._save_config()
            self._sync_channel_links(only=sink_name)
        except Exception as e:
            log("ERROR", f"set_channel_route: {e}")
        finally: self._unlock()

    @pyqtSlot(bool)
    def set_limiter(self, enabled):
        """Limitador de protección en la salida principal y la segunda."""
        if not self._try_lock(timeout=2.0): return
        try:
            self.config["limiter"] = bool(enabled)
            self._limiter_broken = False
            self._fx_fails = {k: v for k, v in self._fx_fails.items() if not k.startswith("out:")}
            self._save_config()
            self._update_output_routing(); self._update_second_routing()
            log("OUTPUT", f"Limitador: {'activado' if enabled else 'desactivado'}")
        except Exception as e:
            log("ERROR", f"set_limiter: {e}")
        finally: self._unlock()

    @pyqtSlot(str)
    def set_output_sink(self, sink_name):
        if not self._check_lock(): return
        try:
            if sink_name.startswith(self.OUR_PREFIX):
                raise ValueError(tr("No se puede enrutar a canal virtual"))
            if not self._sink_exists(sink_name):
                raise ValueError(tr("Ese dispositivo no existe"))
            so = self._get_sink_by_name(sink_name)
            self.config["output_sink"] = sink_name
            self.config["output_sink_desc"] = so.description if so else sink_name
            self._save_config()
            if self._active_output != sink_name:
                self._update_output_routing()
            self.operation_finished.emit(True, tr("Salida actualizada"))
        except Exception as e:
            log("ERROR", f"set_output_sink: {e}")
            self.operation_finished.emit(False, str(e))
        finally: self._unlock()
