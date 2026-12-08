"""Lectura del nivel de audio (vúmetros) con parec."""

import array, math, subprocess, threading, time
from typing import Optional

from korvex.audio.tools import BIG_ENDIAN, HAS_PAREC
from korvex.log import log


class PeakReader(threading.Thread):
    SAMPLE_RATE = 48000
    CHANNELS = 2
    CHUNK_MS = 20
    RELEASE_TAU = 0.10
    GAIN = 1.8

    def __init__(self, sink_name: str, cache: dict, lock: threading.Lock,
                 stream_index: Optional[int] = None, device: Optional[str] = None):
        """Lee el nivel del monitor de un canal (sink_name = korvex_ch_*); con
        stream_index, el de un flujo concreto de una app; con device, el de
        esa fuente (p. ej. el micro). sink_name es la clave con la que se
        publica el nivel ("app:…", "mic", "duck:…")."""
        super().__init__(daemon=True, name=f"PeakReader-{sink_name}")
        self.sink_name = sink_name
        self.stream_index = stream_index
        self.device = device
        if stream_index is not None: self.source_arg = f"--monitor-stream={stream_index}"
        elif device: self.source_arg = f"--device={device}"
        else: self.source_arg = f"--device={sink_name}.monitor"
        self.cache = cache
        self.lock = lock
        self._stop_flag = threading.Event()
        self._proc: Optional[subprocess.Popen] = None
        self.started_at = time.time()

    def stop(self):
        self._stop_flag.set()
        if self._proc:
            try: self._proc.terminate()
            except Exception: pass

    def run(self):
        if not HAS_PAREC: return
        try:
            self._proc = subprocess.Popen(
                ["parec",
                 self.source_arg,
                 "--format=s16le",
                 f"--rate={self.SAMPLE_RATE}",
                 f"--channels={self.CHANNELS}",
                 "--latency-msec=20",
                 "--raw"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                bufsize=-1
            )
        except Exception as e:
            log("PEAK", f"{self.sink_name}: parec: {e}")
            return

        frames = int(self.SAMPLE_RATE * self.CHUNK_MS / 1000)
        total = frames * self.CHANNELS
        nbytes = total * 2
        dt = self.CHUNK_MS / 1000.0
        a_rel = 1.0 - math.exp(-dt / self.RELEASE_TAU)
        level = 0.0

        try:
            while not self._stop_flag.is_set():
                buf = bytearray()
                while len(buf) < nbytes and not self._stop_flag.is_set():
                    piece = self._proc.stdout.read(nbytes - len(buf))
                    if not piece: raise EOFError("parec stdout cerrado")
                    buf.extend(piece)
                if len(buf) < nbytes: break

                # max/min de array van en C: ~100x menos CPU que recorrer las
                # 1920 muestras en Python (50 veces por segundo y por canal)
                samples = array.array("h")
                samples.frombytes(bytes(buf))
                if BIG_ENDIAN: samples.byteswap()
                peak = max(max(samples), -min(samples))

                p = min(1.0, peak / 32768.0 * self.GAIN)
                if p > level: level = p
                else: level += (p - level) * a_rel

                with self.lock:
                    self.cache[self.sink_name] = level
        except EOFError:
            pass
        except Exception as e:
            if not self._stop_flag.is_set():
                log("PEAK", f"{self.sink_name}: {e}")
        finally:
            if not self._stop_flag.is_set():
                # Que el vúmetro no se quede congelado en el último nivel
                with self.lock:
                    self.cache[self.sink_name] = 0.0
            try:
                if self._proc:
                    self._proc.terminate()
                    try: self._proc.wait(timeout=0.5)
                    except Exception: pass
            except Exception: pass
