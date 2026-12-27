"""Configuración del motor (config.json): carga saneada y guardado atómico."""

import json, os, shutil, time

from PyQt6.QtCore import QTimer, pyqtSlot

from korvex.log import log


class ConfigMixin:

    def _load_config(self):
        os.makedirs(self.config_path, exist_ok=True)
        fpath = os.path.join(self.config_path, "config.json")
        default = {"channels": [], "assignments": {}, "output_sink": "",
                   "channel_volumes": {}, "channel_mutes": {}}
        if os.path.exists(fpath):
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if not isinstance(data, dict): raise ValueError("no es un objeto JSON")
                default.update(data)
            except Exception as e:
                # No machacar la config del usuario: se guarda una copia antes de
                # seguir con los valores por defecto.
                backup = f"{fpath}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}"
                try: shutil.copy2(fpath, backup)
                except Exception: backup = "(no se pudo copiar)"
                log("ERROR", f"config.json ilegible ({e}). Copia en {backup}")
        # Valores sanos aunque el JSON se haya editado a mano
        vols, mutes = {}, {}
        # (si no es un objeto, se ignora: antes un «"channel_volumes": 5»
        # editado a mano hacía que la app no arrancara)
        raw_v, raw_m = default.get("channel_volumes"), default.get("channel_mutes")
        for sn, v in (raw_v if isinstance(raw_v, dict) else {}).items():
            try: vols[str(sn)] = max(0, min(100, int(v)))
            except (TypeError, ValueError, OverflowError): pass
        for sn, m in (raw_m if isinstance(raw_m, dict) else {}).items():
            mutes[str(sn)] = bool(m)
        if not isinstance(default.get("assignments"), dict): default["assignments"] = {}
        if not isinstance(default.get("channels"), list): default["channels"] = []
        default["channels"] = [c for c in default["channels"]
                               if isinstance(c, dict) and isinstance(c.get("name"), str)]
        if not isinstance(default.get("app_volume_restore"), dict):
            default["app_volume_restore"] = {}
        # Apps que bajamos al cerrar y no han vuelto a abrirse en 60 días: se
        # olvidan (si no, la lista crecía para siempre). Las de versiones
        # anteriores, sin fecha, cuentan desde hoy.
        now = int(time.time())
        pend = default["app_volume_restore"]
        for key in list(pend):
            e = pend[key]
            if not isinstance(e, dict) or not {"set", "orig", "set_mute", "orig_mute"} <= set(e):
                pend.pop(key); continue
            try: at = int(e.get("at") or now)
            except (TypeError, ValueError): at = now   # editado a mano: cuenta desde hoy
            e["at"] = at
            if now - at > 60 * 86400: pend.pop(key)
        if not any(c.get("name") == self.SYSTEM_CHANNEL_VISIBLE_NAME
                   for c in default.get("channels", [])):
            default.setdefault("channels", []).insert(0,
                {"name": self.SYSTEM_CHANNEL_VISIBLE_NAME,
                 "sink_name": f"{self.CHANNEL_PREFIX}system"})
        self._channel_volumes, self._channel_mutes = vols, mutes
        if default.get("volume_model") != 2:
            # Config de una versión <= 1.2.2: esas versiones copiaban el volumen
            # del canal en cada app. Se apunta qué tenía cada canal para devolver
            # esas apps al 100 % cuando aparezcan (ver _restore_app_volumes).
            default["legacy_channel_volumes"] = {
                sn: {"vol": int(self._channel_volumes.get(sn, 100)),
                     "mute": bool(self._channel_mutes.get(sn, False))}
                for sn in set(self._channel_volumes) | set(self._channel_mutes)
                if int(self._channel_volumes.get(sn, 100)) != 100
                or self._channel_mutes.get(sn, False)}
            default["volume_model"] = 2
            self._config_dirty = True
        default.setdefault("app_volume_restore", {})
        return default

    def _save_config(self):
        self.config["channel_volumes"] = self._channel_volumes
        self.config["channel_mutes"] = self._channel_mutes
        self._config_dirty = True
        if self._save_timer is None:
            self._save_timer = QTimer(self)
            self._save_timer.setSingleShot(True)
            self._save_timer.timeout.connect(self._flush_config)
        if not self._save_timer.isActive():
            self._save_timer.start(500)

    @pyqtSlot()
    def _flush_config(self):
        if not self._config_dirty: return
        fpath = os.path.join(self.config_path, "config.json")
        tmp = fpath + ".tmp"
        try:
            # Escritura atómica: si se corta a mitad, config.json sigue intacto
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=4, ensure_ascii=False)
                f.flush(); os.fsync(f.fileno())
            os.replace(tmp, fpath)
            self._config_dirty = False
        except Exception as e:
            log("ERROR", f"config save: {e}")
