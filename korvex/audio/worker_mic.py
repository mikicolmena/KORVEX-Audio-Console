"""Micrófono: fuente real -> filtro (EQ + tono) -> «KORVEX Mic»."""

import time
from typing import List

import pulsectl
from PyQt6.QtCore import pyqtSlot

from korvex.audio.filters import (
    EQ_MODES, NOISE_MAX, FilterProcess, active_eq, clean_eq, clean_eq_mode, clean_eq_pro,
    dynamics_available, noise_gate_available, rubberband_available,
)
from korvex.audio.util import is_index_error
from korvex.i18n import tr
from korvex.log import log, log_once, log_limited


class MicMixin:

    # ------------------------------------------------------------------
    # Micrófono: fuente real -> filtro (EQ + tono) -> «KORVEX Mic» (virtual)
    # ------------------------------------------------------------------
    def _mic_cfg(self) -> dict:
        m = self.config.get("mic")
        m = m if isinstance(m, dict) else {}
        def num(k, dflt, lo, hi):
            try: return max(lo, min(hi, int(m.get(k, dflt))))
            except (TypeError, ValueError): return dflt
        try: pitch = max(-12.0, min(12.0, float(m.get("pitch", 0) or 0)))
        except (TypeError, ValueError): pitch = 0.0
        return {"enabled": bool(m.get("enabled")), "source": str(m.get("source") or ""),
                "desc": str(m.get("desc") or ""), "volume": num("volume", 100, 0, 100),
                "mute": bool(m.get("mute")), "eq": clean_eq(m.get("eq")),
                "eq_pro": clean_eq_pro(m.get("eq_pro")),
                "eq_mode": clean_eq_mode(m.get("eq_mode")),
                "pitch": pitch, "monitor": bool(m.get("monitor")),
                # Reducción de ruido (desactivada de fábrica): intensidad 1-10
                "noise_enabled": bool(m.get("noise_enabled")),
                "noise_level": num("noise_level", 5, 1, NOISE_MAX),
                # Compresor de voz (desactivado de fábrica)
                "comp": bool(m.get("comp"))}

    def _physical_sources(self, sources) -> List[dict]:
        res = []
        for so in sources:
            if so.name.startswith(self.OUR_PREFIX) or so.name.endswith(".monitor"): continue
            if getattr(so, "monitor_of_sink", 0xFFFFFFFF) not in (0xFFFFFFFF, -1, None): continue
            res.append({"name": so.name, "description": so.description})
        return res

    def _sync_mic(self, sources, now: float):
        cfg = self._mic_cfg()
        by_name = {so.name: so for so in sources}
        phys = [d["name"] for d in self._physical_sources(sources)]
        target = cfg["source"] if cfg["source"] in phys else ""
        if cfg["enabled"] and not cfg["source"] and phys:
            # Primera vez: el micro por defecto del sistema
            try: dflt = self.pulse.server_info().default_source_name or ""
            except Exception: dflt = ""
            target = dflt if dflt in phys else phys[0]
            m = self.config.setdefault("mic", {})
            m["source"] = target
            m["desc"] = next((so.description for so in sources if so.name == target), target)
            self._save_config()
        fx = self._fx.get("mic")
        if not (cfg["enabled"] and target and self._fx_supported()):
            if fx: self._fx.pop("mic").stop()
            self._unload_module("lb:mic->monitor"); self._mic_monitor_target = ""
            self._stop_peak_reader("mic")
            return
        pitch = cfg["pitch"] if rubberband_available() else 0.0
        noise = cfg["noise_level"] if cfg["noise_enabled"] and noise_gate_available() else 0
        comp = "voice" if cfg["comp"] and dynamics_available() else ""
        eq = active_eq(cfg["eq_mode"], cfg["eq"], cfg["eq_pro"])
        if "mic" in self._eq_bypass: eq = [0.0] * len(eq)     # «Comparar»
        dead = fx is not None and not fx.alive() and now - fx.started_at > 5.0
        if dead:
            self._mic_fx_died(fx, now, abs(pitch) >= 0.05 or noise > 0 or bool(comp))
        if self._mic_safe: pitch, noise, comp = 0.0, 0, ""   # los plugins externos fallaban
        if dead:
            if now < self._mic_retry_at:
                fx.stop(); self._fx.pop("mic", None)
                return
        elif fx is not None and fx.alive() and now - fx.started_at > self.FX_QUICK_DEATH:
            self._fx_fails.pop("mic", None); self._mic_retry_at = 0.0   # funciona
        if fx is None and now < self._mic_retry_at: return
        new = FilterProcess("mic", target, False,
                            {"node.name": self.MIC_SOURCE, "media.class": "Audio/Source",
                             "node.description": "KORVEX Mic"}, 1, eq, pitch, noise, comp=comp)
        if fx is None or fx.structure() != new.structure() or dead:
            if fx: fx.stop()
            self._fx.pop("mic", None)
            if new.start():
                self._fx["mic"] = new
                self._mic_set_at = 0.0
                log("MIC", f"KORVEX Mic desde '{target}'")
            else:
                # No arranca ni el proceso: no reintentar en cada sondeo (250 ms)
                if self._mic_retry_at == 0.0:
                    self.notice.emit(tr("KORVEX Mic no consigue arrancar. Se seguirá "
                                        "intentando cada minuto."))
                self._mic_retry_at = now + 60.0
                log_once("MIC", "no se pudo arrancar el filtro del micro; se reintenta cada minuto")
            return
        elif fx.eq != eq or abs(fx.pitch - pitch) >= 0.05 or fx.noise != noise:
            if not fx.set_params(eq, pitch, noise):
                fx.stop(); self._fx.pop("mic", None)   # se recrea en el siguiente sondeo
                return
        src = by_name.get(self.MIC_SOURCE)
        if src is None: return
        # Volumen/mute del micro virtual (Discord puede tocarlo: se adopta)
        svol = max(0, min(100, int(round(src.volume.value_flat * 100)))) if src.volume else 100
        if svol != cfg["volume"] or bool(src.mute) != cfg["mute"]:
            if self._mic_set_at == 0.0 or now - self._mic_set_at < 5.0:
                self._apply_mic_state(src)
            else:
                m = self.config.setdefault("mic", {})
                m["volume"], m["mute"] = svol, bool(src.mute)
                self._save_config()
        # Oírse (monitor) por la salida principal
        want = self._active_output if cfg["monitor"] else ""
        if want != getattr(self, "_mic_monitor_target", ""):
            self._unload_module("lb:mic->monitor")
            self._mic_monitor_target = ""
            if want and self._load_module("module-loopback",
                    f"source={self.MIC_SOURCE} sink={want} latency_msec=20 "
                    f"source_dont_move=true sink_dont_move=true", "lb:mic->monitor") is not None:
                self._mic_monitor_target = want
        if self._meter_mode == "mic" or "mic" in self._deck_meters:
            self._start_peak_reader("mic", device=self.MIC_SOURCE, kind="mic")

    def _mic_fx_died(self, fx, now: float, uses_plugins: bool):
        """El filtro del micro se ha cerrado. A la tercera caída seguida: primero
        se quitan los plugins externos (reducción de ruido, cambio de voz,
        compresor) y, si aun así se cae, se reintenta solo una vez por minuto."""
        n = self._note_fx_death("mic", fx, now)
        if n < self.FX_FAIL_LIMIT:
            log("MIC", f"el filtro del micro se cerró ({n}/{self.FX_FAIL_LIMIT}); se relanza")
            return
        self._fx_fails.pop("mic", None)
        if not self._mic_safe and uses_plugins:
            self._mic_safe = True
            log("MIC", "el filtro del micro falla: se quitan los plugins externos")
            self.notice.emit(tr("La reducción de ruido, el compresor y el cambio de voz del "
                                "micrófono han fallado y se han desactivado para que KORVEX "
                                "Mic siga funcionando. Se volverán a probar cuando los cambies."))
            return
        if self._mic_retry_at == 0.0:
            self.notice.emit(tr("KORVEX Mic no consigue arrancar. Se seguirá intentando "
                                "cada minuto."))
        self._mic_retry_at = now + 60.0
        log("MIC", "el filtro del micro sigue fallando; se reintenta en 1 min")

    def _apply_mic_state(self, src=None):
        try:
            if src is None:
                src = next((so for so in self.pulse.source_list()
                            if so.name == self.MIC_SOURCE), None)
            if src is None: return
            cfg = self._mic_cfg()
            n = len(src.volume.values) if src.volume and src.volume.values else 1
            self._mic_set_at = time.time()
            self.pulse.source_volume_set(src.index, pulsectl.PulseVolumeInfo([cfg["volume"] / 100.0] * n))
            self.pulse.source_mute(src.index, cfg["mute"])
        except Exception as e:
            if not is_index_error(e): log_once("MIC", f"volumen: {e}")

    @pyqtSlot()
    def toggle_mic_mute(self):
        """Atajo «mic:mute»: mutea/desmutea KORVEX Mic si está activo y, si no,
        el micrófono por defecto del sistema (así sirve aunque no uses KORVEX Mic)."""
        if self.stop_pending or not self._try_lock(timeout=2.0): return
        try:
            cfg = self._mic_cfg()
            mic = next((so for so in self.pulse.source_list() if so.name == self.MIC_SOURCE), None)
            if cfg["enabled"] and mic is not None:
                self.config.setdefault("mic", {})["mute"] = not cfg["mute"]
                self._save_config()
                self._apply_mic_state(mic)
                new = not cfg["mute"]
            else:
                name = self.pulse.server_info().default_source_name or ""
                src = next((so for so in self.pulse.source_list() if so.name == name), None)
                if src is None:
                    log_limited("ACTION", "no hay micrófono para mutear"); return
                new = not bool(src.mute)
                self.pulse.source_mute(src.index, new)
            log_limited("ACTION", f"micrófono {'muteado' if new else 'activo'}")
            self.action_feedback.emit({"kind": "mic", "mute": new})
        except Exception as e:
            log("ERROR", f"toggle_mic_mute: {e}")
        finally: self._unlock()

    @pyqtSlot(dict)
    def set_mic(self, changes):
        """Cambia la config del micro (solo las claves que vengan)."""
        if not self._try_lock(timeout=2.0): return
        try:
            m = self.config.setdefault("mic", {})
            for k in ("enabled", "source", "desc", "volume", "mute", "eq", "pitch", "monitor",
                      "noise_enabled", "noise_level", "eq_pro", "comp"):
                if k in changes: m[k] = changes[k]
            if changes.get("eq_mode") in EQ_MODES: m["eq_mode"] = changes["eq_mode"]
            if {"pitch", "noise_enabled", "noise_level", "comp", "source", "enabled"} & set(changes):
                # Tras un fallo, cambiarlo es la señal para volver a probar
                self._mic_safe = False; self._mic_retry_at = 0.0
                self._fx_fails.pop("mic", None)
            if "source" in changes:
                so = next((x for x in self.pulse.source_list() if x.name == changes["source"]), None)
                if so: m["desc"] = so.description
            self._save_config()
            if "volume" in changes or "mute" in changes: self._apply_mic_state()
            self._sync_mic(self.pulse.source_list(), time.time())
        except Exception as e:
            log("ERROR", f"set_mic: {e}")
        finally: self._unlock()
