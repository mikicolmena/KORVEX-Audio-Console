"""Analizador de espectro en vivo (página Ecualizador).

Lee el audio de la pista con parec (mono, 48 kHz) y calcula cuánta energía
hay en cada zona de frecuencias, de 20 Hz a 20 kHz en escala logarítmica,
como se dibuja la curva del ecualizador. Solo funciona mientras se ve la
página Ecualizador con el analizador activado."""

import math, subprocess, threading, time
from typing import List, Optional

from korvex.audio.tools import HAS_PAREC
from korvex.log import log

try:
    import numpy as np
except ImportError:          # el .deb lo trae (python3-numpy); sin él no hay analizador
    np = None

RATE = 48000
FFT_SIZE = 8192              # 5,9 Hz por punto: los graves se distinguen bien
N_BANDS = 96
F_LO, F_HI = 20.0, 20000.0
FLOOR_DB = -96.0


def available() -> bool:
    return np is not None and HAS_PAREC


def band_freqs(n: int = N_BANDS) -> List[float]:
    """Frecuencia central de cada zona (logarítmica, 20 Hz-20 kHz)."""
    return [F_LO * (F_HI / F_LO) ** ((i + 0.5) / n) for i in range(n)]


class SpectrumReader(threading.Thread):
    """Espectro de una fuente (el monitor de un canal o el micro)."""
    HOP = 2048               # cada ~43 ms un cálculo nuevo
    RELEASE = 0.80           # al bajar el sonido, la barra cae suave

    def __init__(self, device: str):
        super().__init__(daemon=True, name=f"Spectrum-{device}")
        self.device = device
        self._stop_flag = threading.Event()
        self._proc: Optional[subprocess.Popen] = None
        self._lock = threading.Lock()
        self._bands: Optional[List[float]] = None
        self.started_at = time.time()
        if np is not None:
            self._window = np.hanning(FFT_SIZE).astype(np.float32)
            # Ganancia de la ventana: un seno a 0 dBFS marca 0 dB
            self._norm = 2.0 / float(self._window.sum())
            freqs = np.fft.rfftfreq(FFT_SIZE, 1.0 / RATE)
            edges = [F_LO * (F_HI / F_LO) ** (i / N_BANDS) for i in range(N_BANDS + 1)]
            # Qué puntos de la FFT caen en cada zona. En los graves una zona es
            # más estrecha que un punto: entonces se usa el punto más cercano.
            self._idx = []
            for lo, hi in zip(edges, edges[1:]):
                sel = np.nonzero((freqs >= lo) & (freqs < hi))[0]
                if len(sel) == 0:
                    sel = np.array([int(np.argmin(np.abs(freqs - math.sqrt(lo * hi))))])
                self._idx.append(sel)

    def analyze(self, buf):
        """Últimas FFT_SIZE muestras -> nivel (dBFS) de cada zona."""
        mag = np.abs(np.fft.rfft(buf * self._window)) * self._norm
        power = mag * mag
        db = np.array([10.0 * math.log10(max(float(power[s].max()), 1e-12))
                       for s in self._idx], dtype=np.float32)
        return np.maximum(db, FLOOR_DB)

    def bands(self) -> Optional[List[float]]:
        """Nivel (dBFS) de cada zona, o None si aún no hay datos."""
        with self._lock:
            return list(self._bands) if self._bands is not None else None

    def stop(self):
        self._stop_flag.set()
        if self._proc:
            try: self._proc.terminate()
            except Exception: pass

    def run(self):
        if not available(): return
        try:
            self._proc = subprocess.Popen(
                ["parec", f"--device={self.device}", "--format=float32le", f"--rate={RATE}",
                 "--channels=1", "--latency-msec=30", "--raw"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=-1)
        except Exception as e:
            log("SPECTRUM", f"{self.device}: parec: {e}")
            return
        buf = np.zeros(FFT_SIZE, dtype=np.float32)
        level = np.full(N_BANDS, FLOOR_DB, dtype=np.float32)
        nbytes = self.HOP * 4
        try:
            while not self._stop_flag.is_set():
                chunk = bytearray()
                while len(chunk) < nbytes and not self._stop_flag.is_set():
                    piece = self._proc.stdout.read(nbytes - len(chunk))
                    if not piece: raise EOFError
                    chunk.extend(piece)
                if len(chunk) < nbytes: break
                new = np.frombuffer(bytes(chunk), dtype="<f4")
                buf = np.concatenate((buf[len(new):], new))
                db = self.analyze(buf)
                # Sube al momento, baja suave (se lee mejor)
                level = np.maximum(db, level * self.RELEASE + db * (1 - self.RELEASE))
                with self._lock:
                    self._bands = [round(float(v), 1) for v in level]
        except EOFError:
            pass
        except Exception as e:
            if not self._stop_flag.is_set():
                log("SPECTRUM", f"{self.device}: {e}")
        finally:
            with self._lock: self._bands = None
            try:
                if self._proc:
                    self._proc.terminate()
                    try: self._proc.wait(timeout=0.5)
                    except Exception: pass
            except Exception: pass
