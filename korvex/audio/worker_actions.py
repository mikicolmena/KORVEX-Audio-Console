"""Atajos sin canal (micro, limitador, ducking, salida) y los de ecualizador y
modo noche de un canal. Cada uno avisa del resultado (action_feedback) para
el aviso en pantalla."""

import pulsectl
from PyQt6.QtCore import pyqtSlot

from korvex.actions import STEP
from korvex.audio.filters import dynamics_available, eq_is_flat, noise_gate_available
from korvex.i18n import tr
from korvex.log import log, log_limited


class ActionsMixin:

    def _say(self, text: str, icon: str = "audio-volume-high", percent=None):
        info = {"kind": "text", "text": text, "icon": icon}
        if percent is not None: info["percent"] = int(percent)
        self.action_feedback.emit(info)

    @staticmethod
    def _on_off(on: bool) -> str:
        return tr("activado") if on else tr("desactivado")

    # ---------------- Por canal ----------------
    def _channel_eq_toggle(self, sn: str, name: str):
        """eq:Canal: quitar / volver a poner su ecualizador (como «Comparar»)."""
        if eq_is_flat(self._channel_eq(sn)):
            self._say(tr("{name}: no tiene ecualizador", name=name), "view-media-equalizer")
            return
        off = sn not in self._eq_bypass
        self.set_eq_bypass(sn, off)
        self._say(tr("{name}: ecualizador quitado", name=name) if off else
                  tr("{name}: ecualizador puesto", name=name), "view-media-equalizer")

    def _channel_night_toggle(self, sn: str, name: str):
        if not dynamics_available():
            self._say(tr("Falta el paquete swh-plugins"), "dialog-warning"); return
        on = not self._channel_night(sn)
        self.set_channel_eq_settings(sn, {"night": on})
        self._say(tr("{name}: modo noche {state}", name=name, state=self._on_off(on)),
                  "weather-clear-night")

    # ---------------- Sin canal ----------------
    @pyqtSlot(str)
    def global_action(self, cmd: str):
        """mic:up, mic:down, mic:set:N, mic:noise, mic:comp, mic:eq, mic:monitor,
        limiter, duck, output:next, output:<salida>, second:toggle, second:up,
        second:down, second:set:N (ver korvex.actions)."""
        if self.stop_pending: return
        try:
            # "mic:up:2" / "mic:set:80": con su paso o su volumen
            parts = cmd.split(":")
            base = ":".join(parts[:2])
            num = parts[2] if len(parts) == 3 and parts[2].isdigit() else None
            if base in ("mic:up", "mic:down", "second:up", "second:down"):
                step = int(num) if num is not None and 1 <= int(num) <= 100 else STEP
                delta = step if base.endswith(":up") else -step
                if base.startswith("mic"): self._mic_step(delta)
                else: self._second_step(delta)
            elif base in ("mic:set", "second:set"):
                if num is None: log_limited("ACTION", f"falta el volumen: {cmd!r}"); return
                vol = max(0, min(100, int(num)))
                if base == "mic:set": self._mic_step(0, absolute=vol)
                else: self._second_step(0, absolute=vol)
            elif cmd == "second:toggle": self._second_toggle()
            elif cmd.startswith("mic:"): self._mic_toggle(cmd[4:])
            elif cmd == "limiter":
                on = not bool(self.config.get("limiter"))
                if on and not dynamics_available():
                    self._say(tr("Falta el paquete swh-plugins"), "dialog-warning"); return
                self.set_limiter(on)
                self._say(tr("Limitador {state}", state=self._on_off(on)), "audio-volume-high")
            elif cmd == "duck": self._duck_toggle()
            elif cmd == "output:next": self._next_output()
            elif cmd.startswith("output:") and len(cmd) > 7: self._pick_output(cmd[7:])
            else: log_limited("ACTION", f"acción desconocida: {cmd!r}")
        except Exception as e:
            log("ERROR", f"global_action {cmd}: {e}")

    def _mic_step(self, delta: int, absolute=None):
        """Sube/baja KORVEX Mic o, si no se usa, el micro por defecto del
        sistema (absolute: poner ese volumen)."""
        if not self._try_lock(timeout=2.0): return
        try:
            cfg = self._mic_cfg()
            mic = next((so for so in self.pulse.source_list() if so.name == self.MIC_SOURCE), None)
            if cfg["enabled"] and mic is not None:
                vol = max(0, min(100, cfg["volume"] + delta if absolute is None else absolute))
                self.config.setdefault("mic", {})["volume"] = vol
                self._save_config()
                self._apply_mic_state(mic)
            else:
                name = self.pulse.server_info().default_source_name or ""
                src = next((so for so in self.pulse.source_list() if so.name == name), None)
                if src is None:
                    log_limited("ACTION", "no hay micrófono"); return
                cur = int(round(src.volume.value_flat * 100)) if src.volume else 100
                vol = max(0, min(100, cur + delta if absolute is None else absolute))
                n = len(src.volume.values) if src.volume and src.volume.values else 1
                self.pulse.source_volume_set(src.index, pulsectl.PulseVolumeInfo([vol / 100.0] * n))
        finally: self._unlock()
        self._say(tr("Micrófono"), "audio-input-microphone", vol)

    def _mic_toggle(self, what: str):
        cfg = self._mic_cfg()
        if not cfg["enabled"]:
            self._say(tr("KORVEX Mic está desactivado"), "audio-input-microphone"); return
        icon = "audio-input-microphone"
        if what == "eq":
            if eq_is_flat(self._mic_eq_active(cfg)):
                self._say(tr("Micrófono: no tiene ecualizador"), "view-media-equalizer"); return
            off = "mic" not in self._eq_bypass
            self.set_eq_bypass("mic", off)
            self._say(tr("Micrófono: ecualizador quitado") if off else
                      tr("Micrófono: ecualizador puesto"), "view-media-equalizer")
            return
        if what == "noise":
            if not noise_gate_available():
                self._say(tr("Falta el paquete swh-plugins"), "dialog-warning"); return
            on = not cfg["noise_enabled"]
            self.set_mic({"noise_enabled": on})
            self._say(tr("Reducción de ruido {state}", state=self._on_off(on)), icon)
        elif what == "comp":
            if not dynamics_available():
                self._say(tr("Falta el paquete swh-plugins"), "dialog-warning"); return
            on = not cfg["comp"]
            self.set_mic({"comp": on})
            self._say(tr("Compresor de voz {state}", state=self._on_off(on)), icon)
        elif what == "monitor":
            on = not cfg["monitor"]
            self.set_mic({"monitor": on})
            self._say(tr("Oírte: {state}", state=self._on_off(on)), "audio-headphones")
        else:
            log_limited("ACTION", f"acción de micro desconocida: {what!r}")

    def _mic_eq_active(self, cfg: dict) -> list:
        from korvex.audio.filters import active_eq
        return active_eq(cfg["eq_mode"], cfg["eq"], cfg["eq_pro"])

    def _duck_toggle(self):
        d = self._duck_cfg()
        if not d["trigger"] or not d["targets"]:
            self._say(tr("El ducking no está configurado (Ajustes)"), "dialog-information"); return
        on = not d["enabled"]
        self.set_ducking({"enabled": on})
        self._say(tr("Ducking {state}", state=self._on_off(on)), "audio-volume-low")

    def _next_output(self):
        """Pasa la salida principal al siguiente dispositivo conectado (sin la
        de la segunda salida, que sonaría todo dos veces)."""
        if not self._try_lock(timeout=2.0): return
        try:
            phys = self._get_physical_sinks_raw()
            if self._second_enabled():
                phys = [d for d in phys if d["name"] != self._second_cfg()["sink"]]
            if not phys:
                self._say(tr("No hay ninguna salida de audio"), "dialog-warning"); return
            names = [d["name"] for d in phys]
            i = names.index(self._active_output) if self._active_output in names else -1
            dev = phys[(i + 1) % len(phys)]
            self.config["output_sink"] = dev["name"]
            self.config["output_sink_desc"] = dev["description"]
            self._save_config()
            if dev["name"] != self._active_output: self._update_output_routing()
        finally: self._unlock()
        self._say(tr("Salida: {name}", name=dev["description"]), "audio-speakers")

    def _pick_output(self, wanted: str):
        """output:<salida>: la salida principal a ese dispositivo (por su
        sink o por su nombre visible, sin distinguir mayúsculas)."""
        if not self._try_lock(timeout=2.0): return
        try:
            phys = self._get_physical_sinks_raw()
            w = wanted.strip().lower()
            dev = next((d for d in phys if d["name"] == wanted.strip()), None) or \
                next((d for d in phys if (d["description"] or "").lower() == w), None)
            if dev is None:
                self._say(tr("Esa salida no está conectada: {name}", name=wanted), "dialog-warning")
                return
            self.config["output_sink"] = dev["name"]
            self.config["output_sink_desc"] = dev["description"]
            self._save_config()
            if dev["name"] != self._active_output: self._update_output_routing()
        finally: self._unlock()
        self._say(tr("Salida: {name}", name=dev["description"]), "audio-speakers")

    # ---------------- Doble salida ----------------
    def _second_toggle(self):
        sc = self._second_cfg()
        if not sc["sink"]:
            self._say(tr("La doble salida no está configurada (Salida Maestra)"),
                      "dialog-information"); return
        on = not sc["enabled"]
        self.set_second_output(on, sc["sink"])
        self._say(tr("Doble salida {state}", state=self._on_off(on)), "audio-speakers")

    def _second_step(self, delta: int, absolute=None):
        sc = self._second_cfg()
        vol = max(0, min(100, sc["volume"] + delta if absolute is None else absolute))
        self.set_second_volume(vol)
        self._say(tr("Doble salida"), "audio-speakers", vol)
