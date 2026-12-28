"""Vúmetros: qué lectores parec están activos según lo que se ve."""

import time
from typing import Dict, Optional

from PyQt6.QtCore import pyqtSlot

from korvex.audio.peaks import PeakReader
from korvex.audio.spectrum import SpectrumReader, available as spectrum_available
from korvex.audio.tools import HAS_PAREC


def deck_level(level: float) -> int:
    """Nivel del vúmetro (0-1, con la ganancia de PeakReader) -> 0-100 para la
    pantalla de una rueda, con la MISMA curva que el volumen (cúbica, la de
    PulseAudio/PipeWire): un canal al 50 % suena a 1/8 (-18 dB), y en una
    escala lineal la barra apenas pasaba del 10 %. Así la música fuerte llega
    hasta donde está la barra del volumen. En pasos de 2 %: lo que no se nota
    no se manda (ni se repinta). Por debajo de -60 dB, nada (ruido de fondo)."""
    amp = max(0.0, min(1.0, level / PeakReader.GAIN))
    if amp < 0.001: return 0
    return round(amp ** (1 / 3) * 50) * 2


class MetersMixin:

    @property
    def _meters_enabled(self) -> bool:
        return self._meter_mode != "off" or bool(self._deck_meters)

    def _meter_wanted(self, key: str, kind: str) -> bool:
        """¿Hace falta este vúmetro? El de la pestaña que se ve, el del
        ducking (siempre) y los que pide la Stream Deck (aunque la ventana
        esté oculta)."""
        return kind == "duck" or kind == self._meter_mode or key in self._deck_meters

    @pyqtSlot(list)
    def set_deck_meters(self, keys: list):
        """Vúmetros que enseña una Stream Deck en sus ruedas: canales (su
        sink) y "mic" (KORVEX Mic). Lista vacía = ninguno."""
        want = set()
        for k in keys or []:
            if isinstance(k, str) and (k == "mic" or k.startswith("korvex_ch_")):
                want.add(k)
            if len(want) >= self.MAX_DECK_METERS: break
        old, self._deck_meters = self._deck_meters, want
        for key in old - want:
            if not self._meter_wanted(key, self._reader_kind(key)): self._stop_peak_reader(key)
        self._last_deck = {}
        if self._running and not self._reconnecting:
            for key in want - old:
                if key != "mic" and self._sink_exists(key): self._start_peak_reader(key)
            # (el del micro arranca en el siguiente sondeo, en _sync_mic)
            if self._peak_timer:
                if self._meters_enabled: self._peak_timer.start()
                else: self._peak_timer.stop()

    MAX_DECK_METERS = 16
    DECK_EVERY = 2               # a la Stream Deck, uno de cada 2 ticks (~15 por segundo)

    @pyqtSlot(str)
    def set_meter_mode(self, mode: str):
        """Qué vúmetros se leen: "channels" (Mezclador), "apps" (Aplicaciones)
        u "off" (ventana oculta/minimizada u otra pestaña). Cada vúmetro es un
        parec con 50 lecturas/s: solo se leen los que se están viendo."""
        if mode == self._meter_mode: return
        if mode not in ("channels", "apps", "mic", "off") and not mode.startswith("eq:"): return
        old, self._meter_mode = self._meter_mode, mode
        # "eq:<canal o mic>": el analizador de espectro de esa pista
        self._sync_spectrum()
        # Lo que deja de verse: se para y se pone a 0 (que al volver no se vea
        # el último nivel congelado). El lector del ducking sigue siempre.
        zero = {}
        for key in list(self._peak_readers):
            if not self._meter_wanted(key, self._reader_kind(key)):
                self._stop_peak_reader(key); zero[key] = 0.0
        if old == "channels" or mode == "off":
            zero.update({sn: 0.0 for sn in self._channel_volumes})
        self._last_peaks = {}
        if zero: self.peaks_updated.emit(zero)
        if mode == "off":
            if self._peak_timer and not self._meters_enabled: self._peak_timer.stop()
            return
        # (los del micro arrancan en el siguiente sondeo, en _sync_mic)
        if self._running and not self._reconnecting:
            if self._peak_timer: self._peak_timer.start()
            if mode == "channels":
                for sn in list(self._channel_volumes):
                    if self._sink_exists(sn): self._start_peak_reader(sn)
            # los de apps arrancan en el siguiente sondeo (_sync_app_meters)

    def _spectrum_device(self, key: str) -> str:
        if key == "mic":
            # Lo que entra por el micro (antes del ecualizador); la curva
            # «con EQ» la calcula la página
            src = self._mic_cfg()["source"]
            if not src and self.pulse:
                try: src = self.pulse.server_info().default_source_name or ""
                except Exception: src = ""
            return src
        return f"{key}.monitor" if key else ""

    def _sync_spectrum(self):
        """Arranca/para el analizador según lo que se ve."""
        mode = self._meter_mode
        dev = self._spectrum_device(mode[3:]) if mode.startswith("eq:") else ""
        if not (spectrum_available() and self._running and not self._reconnecting):
            dev = ""
        cur = self._spectrum
        if cur is not None and (cur.device != dev or not cur.is_alive()):
            if cur.device == dev and time.time() - cur.started_at < 5.0: return   # parec murió hace nada
            cur.stop(); self._spectrum = cur = None
        if dev and cur is None:
            self._spectrum = SpectrumReader(dev); self._spectrum.start(); self._last_bands = None

    @pyqtSlot(bool)
    def set_meters_enabled(self, enabled: bool):
        """Compatibilidad: True = vúmetros del mezclador, False = ninguno."""
        self.set_meter_mode("channels" if enabled else "off")

    @staticmethod
    def _reader_kind(key: str) -> str:
        if key.startswith("app:"): return "apps"
        if key.startswith("duck:"): return "duck"
        if key == "mic": return "mic"
        return "channels"

    def _start_peak_reader(self, sink_name: str, stream_index: Optional[int] = None,
                           device: Optional[str] = None, kind: Optional[str] = None):
        if not HAS_PAREC: return
        kind = kind or ("apps" if stream_index is not None else "channels")
        # El del ducking va siempre; el resto, solo si se está viendo (o lo
        # enseña una Stream Deck)
        if not self._meter_wanted(sink_name, kind): return
        old = self._peak_readers.get(sink_name)
        if old is not None:
            if old.stream_index != stream_index or old.device != device:
                self._stop_peak_reader(sink_name)       # la app cambió de flujo principal
            elif old.is_alive():
                return
            # parec murió (p. ej. el sink se suspendió o se recreó): se relanza,
            # pero como mucho una vez cada 5 s para no entrar en bucle.
            elif time.time() - old.started_at < 5.0:
                return
            else:
                self._peak_readers.pop(sink_name, None)
        reader = PeakReader(sink_name, self._peak_cache, self._peak_lock, stream_index, device)
        reader.start()
        self._peak_readers[sink_name] = reader

    def _sync_app_meters(self, principals: Dict[str, int]):
        """Un vúmetro por app (el de su flujo principal) mientras se ve la
        pestaña Aplicaciones."""
        if self._meter_mode != "apps":
            return
        for key in [k for k in self._peak_readers if k.startswith("app:")]:
            if key[4:] not in principals: self._stop_peak_reader(key)
        for app_key, si_idx in principals.items():
            self._start_peak_reader(f"app:{app_key}", si_idx)

    def _stop_peak_reader(self, sink_name: str):
        reader = self._peak_readers.pop(sink_name, None)
        if reader: reader.stop()
        with self._peak_lock: self._peak_cache.pop(sink_name, None)

    def _stop_all_peak_readers(self):
        for sn in list(self._peak_readers.keys()):
            self._stop_peak_reader(sn)
        if self._spectrum is not None:
            self._spectrum.stop(); self._spectrum = None

    @pyqtSlot()
    def _emit_peaks(self):
        if not self._running or self._stopping or self._reconnecting: return
        if self._spectrum is not None:
            bands = self._spectrum.bands()
            # Igual que los vúmetros: si no cambió (silencio), no se repinta
            if bands is not None and bands != self._last_bands:
                self._last_bands = bands
                try: self.spectrum_updated.emit(bands)
                except Exception: pass
        with self._peak_lock:
            snapshot = {k: v for k, v in self._peak_cache.items() if not k.startswith("duck:")}
        for sn in list(snapshot.keys()):
            if self._channel_mutes.get(sn, False) or self._channel_volumes.get(sn, 100) == 0:
                snapshot[sn] = 0.0
            else:
                snapshot[sn] = round(snapshot[sn], 3)
        if self._deck_meters:
            self._deck_tick = (self._deck_tick + 1) % self.DECK_EVERY
            if self._deck_tick == 0:
                deck = {k: deck_level(snapshot.get(k, 0.0)) for k in self._deck_meters}
                if deck != self._last_deck:
                    self._last_deck = deck
                    try: self.deck_peaks.emit(deck)
                    except Exception: pass
        # Con la ventana oculta solo se leen los de la Stream Deck: las páginas no
        if self._meter_mode == "off": return
        # En silencio no se manda nada: antes eran 50 señales/s con todo a 0
        if snapshot == self._last_peaks: return
        self._last_peaks = snapshot
        try: self.peaks_updated.emit(snapshot)
        except Exception: pass
