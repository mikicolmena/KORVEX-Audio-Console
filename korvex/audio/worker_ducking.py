"""Ducking: bajar unos canales mientras suena otro (p. ej. Discord)."""

import time

from PyQt6.QtCore import QTimer, pyqtSlot

from korvex.log import log, log_once


class DuckingMixin:

    # ------------------------------------------------------------------
    # Ducking: bajar unos canales mientras suena otro (p. ej. Discord)
    # ------------------------------------------------------------------
    def _duck_cfg(self) -> dict:
        d = self.config.get("ducking")
        d = d if isinstance(d, dict) else {}
        try: level = max(0, min(100, int(d.get("level", 30))))
        except (TypeError, ValueError): level = 30
        targets = [t for t in (d.get("targets") or []) if isinstance(t, str)]
        return {"enabled": bool(d.get("enabled")), "trigger": str(d.get("trigger") or ""),
                "targets": targets, "level": level}

    def _effective_volume(self, sink_name: str) -> int:
        vol = self._channel_volumes.get(sink_name, 100)
        if self._duck_factor < 1.0:
            d = self._duck_cfg()
            if d["enabled"] and sink_name in d["targets"] and sink_name != d["trigger"]:
                vol = int(round(vol * self._duck_factor))
        return vol

    def _sync_ducking(self, channels):
        """Arranca/para lo que necesita el ducking según la configuración."""
        d = self._duck_cfg()
        on = d["enabled"] and d["trigger"] in channels and bool(d["targets"])
        key = f"duck:{d['trigger']}"
        for k in [k for k in self._peak_readers if k.startswith("duck:") and (not on or k != key)]:
            self._stop_peak_reader(k)
        if on:
            self._start_peak_reader(key, device=f"{d['trigger']}.monitor", kind="duck")
            if self._duck_timer is None:
                self._duck_timer = QTimer(self); self._duck_timer.setInterval(50)
                self._duck_timer.timeout.connect(self._duck_tick)
            if not self._duck_timer.isActive(): self._duck_timer.start()
        else:
            if self._duck_timer: self._duck_timer.stop()
            if self._duck_factor < 1.0: self._set_duck_factor(1.0, channels)

    def _set_duck_factor(self, f: float, channels=None):
        self._duck_factor = f
        d = self._duck_cfg()
        for sn in d["targets"]:
            if sn != d["trigger"] and (channels is None or sn in channels):
                self._apply_channel_sink_state(sn)

    @pyqtSlot()
    def _duck_tick(self):
        if not self._running or self._stopping or self._reconnecting: return
        if not self._ops_lock.acquire(blocking=False): return   # ocupado: siguiente tick
        try:
            d = self._duck_cfg()
            if not d["enabled"]: return
            now = time.time()
            with self._peak_lock:
                level = self._peak_cache.get(f"duck:{d['trigger']}", 0.0)
            if level > self.DUCK_THRESHOLD and not self._channel_mutes.get(d["trigger"], False):
                self._duck_last_voice = now
            target = d["level"] / 100.0 if now - self._duck_last_voice < self.DUCK_HOLD else 1.0
            f = self._duck_factor
            # Baja rápido (~100 ms) y vuelve suave (~0,8 s)
            f = max(target, f - 0.35) if target < f else min(target, f + 0.06)
            if abs(f - self._duck_factor) > 1e-3:
                self._set_duck_factor(f)
        except Exception as e:
            log_once("DUCK", f"{e}")
        finally:
            self._ops_lock.release()

    @pyqtSlot(dict)
    def set_ducking(self, cfg):
        if not self._try_lock(timeout=2.0): return
        try:
            d = self.config.setdefault("ducking", {})
            for k in ("enabled", "trigger", "targets", "level"):
                if k in cfg: d[k] = cfg[k]
            self._save_config()
            self._sync_ducking(set(self._channel_volumes))
        except Exception as e:
            log("ERROR", f"set_ducking: {e}")
        finally: self._unlock()
