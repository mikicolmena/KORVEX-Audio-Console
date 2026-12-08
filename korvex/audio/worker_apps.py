"""Apps: volumen y mute propios, restauraciones y asignación a canales."""

import time
from typing import Optional

import pulsectl
from PyQt6.QtCore import pyqtSlot

from korvex.audio.util import is_index_error
from korvex.log import log, log_once


class AppsMixin:

    def _compensate_leaving_app(self, si, ch_sink: str, pend: dict):
        """Al cerrar KORVEX las apps pasan directas al dispositivo físico y
        perderían la atenuación de su canal (un canal al 20 % sonaría de golpe
        al 100 %). Se baja la app lo mismo que bajaba el canal y se apunta para
        deshacerlo la próxima vez que entre al mezclador."""
        if self._should_ignore_sink_input(si): return
        ch_vol = self._channel_volumes.get(ch_sink, 100)
        ch_mute = bool(self._channel_mutes.get(ch_sink, False))
        if ch_vol >= 100 and not ch_mute: return
        cur_vol = int(round(si.volume.value_flat * 100)) if si.volume else 100
        cur_mute = bool(si.mute)
        # Volúmenes de Pulse: el producto de fracciones equivale a aplicar ambos
        new_vol = int(round(cur_vol * ch_vol / 100.0))
        new_mute = cur_mute or ch_mute
        self._set_app_volume(self.pulse, si, new_vol, new_mute)
        key = self._resolver.resolve(si).key
        if key not in pend:   # varios flujos de la misma app: vale el primero
            pend[key] = {"set": new_vol, "orig": cur_vol,
                         "set_mute": new_mute, "orig_mute": cur_mute, "at": int(time.time())}

    @staticmethod
    def _set_app_volume(pulse, si, vol_pct: Optional[int] = None, mute: Optional[bool] = None):
        if vol_pct is not None:
            n = len(si.volume.values) if si.volume and si.volume.values else 2
            pulse.sink_input_volume_set(si.index,
                pulsectl.PulseVolumeInfo([max(0, vol_pct) / 100.0] * n))
        if mute is not None:
            pulse.sink_input_mute(si.index, bool(mute))

    def _restore_app_volumes(self, si, key: str, ch_sink: str, done: set):
        """Deshace, una sola vez por app, cambios de volumen que no son del
        usuario: (1) al cerrar KORVEX se bajó la app para que siguiera sonando
        igual fuera del mezclador; (2) versiones <= 1.2.2 copiaban el volumen
        del canal en cada app. Si el usuario cambió ese volumen, se respeta."""
        cur_vol = int(round(si.volume.value_flat * 100)) if si.volume else 100
        cur_mute = bool(si.mute)
        pend = self.config.get("app_volume_restore", {})
        entry = pend.get(key)
        if entry is not None:
            new_vol = entry["orig"] if abs(cur_vol - entry["set"]) <= 1 else None
            new_mute = (entry["orig_mute"] if cur_mute == entry["set_mute"]
                        and entry["set_mute"] != entry["orig_mute"] else None)
            if new_vol is not None or new_mute is not None:
                self._set_app_volume(self.pulse, si, new_vol, new_mute)
                what = [f"volumen {cur_vol}% -> {new_vol}%"] if new_vol is not None else []
                if new_mute is not None: what.append("mute restaurado")
                log("VOLUME", f"{key}: restaurado tras el cierre anterior: {', '.join(what)}")
            done.add(("restore", key))
            return
        legacy = self.config.get("legacy_channel_volumes")
        if legacy is None or key in self.config.get("legacy_fixed", []): return
        lv = legacy.get(ch_sink)
        if lv is None: return
        new_vol = 100 if (lv["vol"] != 100 and abs(cur_vol - lv["vol"]) <= 1) else None
        new_mute = False if (lv["mute"] and cur_mute) else None
        if new_vol is not None or new_mute is not None:
            self._set_app_volume(self.pulse, si, new_vol, new_mute)
            what = [f"volumen {cur_vol}% -> 100%"] if new_vol is not None else []
            if new_mute is not None: what.append("quitado el mute por app (el canal sigue muteado)")
            log("VOLUME", f"{key}: normalizado desde 1.2.2: {', '.join(what)}")
        done.add(("legacy", key))

    # ------------------------------------------------------------------
    # Volumen propio de cada app (pestaña Aplicaciones)
    # ------------------------------------------------------------------
    def _app_streams(self, app_key: str) -> list:
        return [si for si in self.pulse.sink_input_list()
                if not self._is_our_loopback(si) and not self._should_ignore_sink_input(si)
                and self._resolver.resolve(si).key == app_key]

    @pyqtSlot(str, int)
    def set_app_volume(self, app_key, volume):
        """Volumen de la app (todos sus flujos). El fader del canal se aplica
        encima: suena a app × canal."""
        if not self._try_lock(timeout=1.0): return
        try:
            volume = max(0, min(100, int(volume)))
            for si in self._app_streams(app_key):
                try: self._set_app_volume(self.pulse, si, volume)
                except Exception as e:
                    if not is_index_error(e): log_once("VOLUME", f"{app_key}: {e}")
        except Exception as e:
            if not is_index_error(e): log("ERROR", f"set_app_volume: {e}")
        finally: self._unlock()

    @pyqtSlot(str)
    def toggle_app_mute(self, app_key):
        if not self._try_lock(timeout=1.0): return
        try:
            streams = self._app_streams(app_key)
            new_mute = not all(bool(si.mute) for si in streams)
            for si in streams:
                try: self._set_app_volume(self.pulse, si, None, new_mute)
                except Exception as e:
                    if not is_index_error(e): log_once("VOLUME", f"{app_key}: {e}")
        except Exception as e:
            if not is_index_error(e): log("ERROR", f"toggle_app_mute: {e}")
        finally: self._unlock()

    @pyqtSlot(str, str)
    def move_app(self, app_key, target_sink_name):
        """Mueve TODOS los flujos de una app al canal y recuerda la asignación."""
        if not self._try_lock(timeout=1.0): return
        try:
            raw = self._get_current_channels_raw()
            target_info = raw.get(target_sink_name)
            if not target_info: return
            for si in self.pulse.sink_input_list():
                if self._is_our_loopback(si) or self._should_ignore_sink_input(si):
                    continue
                if self._resolver.resolve(si).key != app_key:
                    continue
                self._move_attempts.pop(si.index, None)
                self._move_stream(si.index, target_sink_name)
            self.config.setdefault("assignments", {})[app_key] = target_info["description"]
            self._save_config()
        except Exception as e:
            if not is_index_error(e): log("ERROR", f"move_app: {e}")
        finally: self._unlock()

    # ------------------------------------------------------------------
    # Asignación automática de juegos (desactivada de fábrica)
    # ------------------------------------------------------------------
    # Claves de AppIdentity que son juegos reconocidos por su tienda/launcher
    GAME_KEY_PREFIXES = ("steam:", "epic:", "gog:", "heroic:", "lutris:")

    def _auto_assign_cfg(self) -> dict:
        a = self.config.get("auto_assign")
        a = a if isinstance(a, dict) else {}
        return {"enabled": bool(a.get("enabled")), "channel": str(a.get("channel") or "")}

    def _auto_assign(self, ident, raw: dict):
        """Canal (nombre visible) para un juego sin asignación, o None. La
        asignación se guarda: después se puede cambiar como cualquier otra."""
        cfg = self._auto_assign_cfg()
        if not cfg["enabled"] or not ident.key.startswith(self.GAME_KEY_PREFIXES):
            return None
        if not any(ci["description"] == cfg["channel"] for ci in raw.values()):
            return None                       # el canal elegido ya no existe
        self.config.setdefault("assignments", {})[ident.key] = cfg["channel"]
        self._save_config()
        log("MOVE", f"{ident.name}: juego nuevo -> {cfg['channel']} (asignación automática)")
        return cfg["channel"]

    @pyqtSlot(dict)
    def set_auto_assign(self, cfg):
        if not self._try_lock(timeout=2.0): return
        try:
            a = self.config.setdefault("auto_assign", {})
            for k in ("enabled", "channel"):
                if k in cfg: a[k] = cfg[k]
            self._save_config()
        except Exception as e:
            log("ERROR", f"set_auto_assign: {e}")
        finally: self._unlock()
