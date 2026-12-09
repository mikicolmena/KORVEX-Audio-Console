"""Filtros de PipeWire (filter-chain): reducción de ruido, ecualizador y cambio de tono."""

import json, os, signal, subprocess, time
from typing import List, Optional

from korvex.log import log, log_once


# Bandas del ecualizador simple: (nombre, filtro de PipeWire, frecuencia, Q)
EQ_BANDS = (("low", "bq_lowshelf", 120.0, 0.7),
            ("mid", "bq_peaking", 1200.0, 0.8),
            ("high", "bq_highshelf", 6000.0, 0.7))
# Ecualizador profesional: gráfico de 10 bandas por octavas (las frecuencias
# ISO de los ecualizadores de estudio), cada una un filtro de campana de una
# octava de ancho (Q = 1,41)
PRO_FREQS = (31.0, 63.0, 125.0, 250.0, 500.0, 1000.0, 2000.0, 4000.0, 8000.0, 16000.0)
PRO_Q = 1.41
PRO_BANDS = tuple((f"b{int(fr)}", "bq_peaking", fr, PRO_Q) for fr in PRO_FREQS)
EQ_MAX_DB = 12
EQ_MODES = ("simple", "pro")

def ladspa_dirs() -> List[str]:
    dirs = [d for d in (os.environ.get("LADSPA_PATH") or "").split(":") if d]
    return dirs + ["/usr/lib/ladspa", "/usr/lib/x86_64-linux-gnu/ladspa",
                   "/usr/lib64/ladspa", "/usr/local/lib/ladspa"]

_plugin_cache: dict = {}     # archivo -> (cuándo se miró, ¿está?)


def ladspa_available(filename: str) -> bool:
    """¿Está instalado ese plugin LADSPA? Se vuelve a mirar cada 30 s, por si
    se instala con la app abierta."""
    when, ok = _plugin_cache.get(filename, (0.0, False))
    if time.time() - when > 30:
        ok = any(os.path.isfile(os.path.join(d, filename)) for d in ladspa_dirs())
        _plugin_cache[filename] = (time.time(), ok)
    return ok


def rubberband_available() -> bool:
    """Plugin del cambio de tono (paquete rubberband-ladspa)."""
    return ladspa_available("ladspa-rubberband.so")


def noise_gate_available() -> bool:
    """Puerta de ruido de swh-plugins (dependencia recomendada del .deb).
    La `noisegate` propia de PipeWire no sirve: en PipeWire 1.6 su control
    «Level» queda fijado a 0 y la puerta no se abre nunca."""
    return ladspa_available("gate_1410.so")


NOISE_MAX = 10
GATE_OUTPUT_SELECT = "Output select (-1 = key listen, 0 = gate, 1 = bypass)"


def noise_gate_threshold_db(level: float) -> float:
    """Intensidad 1-10 -> umbral de la puerta de ruido: 1 = -60 dB (solo
    silencia el ruido muy bajo) ... 10 = -24 dB (hay que hablar claro)."""
    level = max(1.0, min(float(NOISE_MAX), float(level)))
    return -64.0 + 4.0 * level

def eq_is_flat(eq) -> bool:
    return not eq or all(abs(float(g)) < 0.05 for g in eq)

def clean_eq(eq, n: int = len(EQ_BANDS)) -> List[float]:
    try:
        vals = [max(-EQ_MAX_DB, min(EQ_MAX_DB, round(float(g), 1))) for g in list(eq)[:n]]
        # NaN: sin valor (min/max no lo filtran bien)
        vals = [0.0 if v != v else v for v in vals]
    except (TypeError, ValueError):
        vals = []
    return (vals + [0.0] * n)[:n]

def clean_eq_pro(eq) -> List[float]:
    return clean_eq(eq, len(PRO_BANDS))

def clean_eq_mode(mode) -> str:
    return mode if mode in EQ_MODES else "simple"

def active_eq(mode, eq, eq_pro) -> List[float]:
    """Las ganancias que suenan: las del modo elegido (cada modo guarda las suyas)."""
    return clean_eq_pro(eq_pro) if clean_eq_mode(mode) == "pro" else clean_eq(eq)

def normalize_eq(eq) -> List[float]:
    """3 ganancias (simple) o 10 (profesional), saneadas."""
    try: n = len(eq)
    except TypeError: n = 0
    return clean_eq_pro(eq) if n == len(PRO_BANDS) else clean_eq(eq)

def bands_for(eq) -> tuple:
    return PRO_BANDS if len(eq) == len(PRO_BANDS) else EQ_BANDS

class FilterProcess:
    """Un proceso `pipewire -c <conf>` con module-filter-chain: ecualizador
    (biquads de PipeWire) y, si se pide, cambio de tono (LADSPA rubberband).
    Los mandos se cambian en directo con pw-cli, sin cortar el audio."""
    PREFIX = "korvex_fx_"

    def __init__(self, name: str, capture_target: str, capture_is_sink: bool,
                 playback: dict, channels: int, eq, pitch: float = 0.0,
                 noise: float = 0.0):
        """noise: intensidad de la reducción de ruido (0 = desactivada, 1-10)."""
        self.name = name
        self.node_in = f"{self.PREFIX}{name}_in"
        self.capture_target, self.capture_is_sink = capture_target, capture_is_sink
        self.playback = dict(playback)
        self.playback.setdefault("node.name", f"{self.PREFIX}{name}_out")
        self.channels = channels
        self.eq = normalize_eq(eq)       # 3 bandas (simple) o 10 (profesional)
        self.pitch = float(pitch or 0.0)
        self.noise = max(0.0, min(float(NOISE_MAX), float(noise or 0.0)))
        self.proc: Optional[subprocess.Popen] = None
        self.started_at = 0.0
        self._node_id: Optional[int] = None

    @staticmethod
    def conf_dir() -> str:
        return os.path.join(os.path.expanduser("~/.cache/korvex-audio-console"), "filters")

    def structure(self) -> tuple:
        """Lo que obliga a reiniciar el proceso si cambia (el resto va en directo)."""
        return (self.capture_target, self.capture_is_sink, tuple(sorted(self.playback.items())),
                self.channels, len(self.eq), abs(self.pitch) >= 0.05, self.noise > 0)

    def _q(self, v) -> str:
        return '"' + str(v).replace("\\", "").replace('"', "") + '"'

    def _conf(self) -> str:
        nodes, links = [], []
        prev = None
        if self.noise > 0:
            # Reducción de ruido, antes del ecualizador:
            # 1) quitar graves de fondo (zumbido, golpes en la mesa)
            nodes.append('{ type = builtin name = hp label = bq_highpass '
                         'control = { "Freq" = 90.0 "Q" = 0.7 } }')
            # 2) puerta de ruido (swh-plugins): silencio mientras no hablas. El
            #    detector solo escucha la banda de la voz (80 Hz-8 kHz)
            nodes.append('{ type = ladspa name = gate plugin = gate_1410 label = gate control = { '
                         '"LF key filter (Hz)" = 80.0 "HF key filter (Hz)" = 8000.0 '
                         f'"Threshold (dB)" = {noise_gate_threshold_db(self.noise)} '
                         '"Attack (ms)" = 2.0 "Hold (ms)" = 250.0 "Decay (ms)" = 150.0 '
                         f'"Range (dB)" = -90.0 "{GATE_OUTPUT_SELECT}" = 0 }} }}')
            links.append('{ output = "hp:Out" input = "gate:Input" }')
            prev = "gate"
        for (band, label, freq, q), gain in zip(bands_for(self.eq), self.eq):
            nodes.append(f'{{ type = builtin name = {band} label = {label} '
                         f'control = {{ "Freq" = {freq} "Q" = {q} "Gain" = {gain} }} }}')
            if prev:
                out = "gate:Output" if prev == "gate" else f"{prev}:Out"
                links.append(f'{{ output = "{out}" input = "{band}:In" }}')
            prev = band
        if abs(self.pitch) >= 0.05:
            nodes.append('{ type = ladspa name = pitch plugin = ladspa-rubberband '
                         'label = rubberband-live-pitchshifter-mono '
                         f'control = {{ "Semitones" = {self.pitch} }} }}')
            links.append(f'{{ output = "{prev}:Out" input = "pitch:Input" }}')
        pos = "[ MONO ]" if self.channels == 1 else "[ FL FR ]"
        cap = (f'node.name = {self._q(self.node_in)} target.object = {self._q(self.capture_target)} '
               f'stream.capture.sink = {"true" if self.capture_is_sink else "false"} '
               f'node.dont-reconnect = true node.passive = true '
               f'audio.channels = {self.channels} audio.position = {pos}')
        play = " ".join(f"{k} = {self._q(v)}" for k, v in self.playback.items())
        play += f' node.dont-reconnect = true audio.channels = {self.channels} audio.position = {pos}'
        return f"""# Generado por KORVEX Audio Console: no editar
context.properties = {{ log.level = 1 }}
context.spa-libs = {{
    audio.convert.* = audioconvert/libspa-audioconvert
    support.*       = support/libspa-support
}}
context.modules = [
    {{ name = libpipewire-module-rt flags = [ ifexists nofail ] }}
    {{ name = libpipewire-module-protocol-native }}
    {{ name = libpipewire-module-client-node }}
    {{ name = libpipewire-module-adapter }}
    {{ name = libpipewire-module-filter-chain
      args = {{
        node.description = {self._q("KORVEX " + self.name)}
        media.name = {self._q("KORVEX " + self.name)}
        filter.graph = {{
          nodes = [ {" ".join(nodes)} ]
          links = [ {" ".join(links)} ]
        }}
        capture.props = {{ {cap} }}
        playback.props = {{ {play} }}
      }}
    }}
]
"""

    def start(self) -> bool:
        self.started_at = time.time(); self._node_id = None
        try:
            os.makedirs(self.conf_dir(), exist_ok=True)
            path = os.path.join(self.conf_dir(), f"{self.name}.conf")
            with open(path, "w", encoding="utf-8") as f: f.write(self._conf())
            self.proc = subprocess.Popen(["pipewire", "-c", path],
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                         start_new_session=True)
            return True
        except OSError as e:
            log("FX", f"{self.name}: {e}")
            self.proc = None
            return False

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def stop(self):
        if self.proc is None: return
        try:
            self.proc.terminate()
            try: self.proc.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                self.proc.kill(); self.proc.wait(timeout=1.0)
        except Exception:
            pass
        self.proc = None

    def _find_node(self) -> Optional[int]:
        if self._node_id is not None: return self._node_id
        try:
            out = subprocess.run(["pw-dump"], capture_output=True, text=True, timeout=3).stdout
            for o in json.loads(out or "[]"):
                if o.get("type") == "PipeWire:Interface:Node" and \
                        (o.get("info") or {}).get("props", {}).get("node.name") == self.node_in:
                    self._node_id = int(o["id"]); break
        except Exception as e:
            log_once("FX", f"pw-dump: {e}")
        return self._node_id

    def set_params(self, eq, pitch: float, noise: Optional[float] = None) -> bool:
        """Cambia los mandos en directo. False si hace falta reiniciar
        (p. ej. activar/quitar el cambio de tono o la reducción de ruido)."""
        eq = normalize_eq(eq); pitch = float(pitch or 0.0)
        if len(eq) != len(self.eq): return False       # cambio de modo: otro grafo
        noise = self.noise if noise is None else max(0.0, min(float(NOISE_MAX), float(noise)))
        if (abs(pitch) >= 0.05) != (abs(self.pitch) >= 0.05): return False
        if (noise > 0) != (self.noise > 0): return False
        nid = self._find_node()
        if nid is None: return False
        params = " ".join(f'"{band}:Gain" {g}' for (band, *_), g in zip(bands_for(eq), eq))
        if abs(pitch) >= 0.05: params += f' "pitch:Semitones" {pitch}'
        if noise > 0:
            params += f' "gate:Threshold (dB)" {noise_gate_threshold_db(noise)}'
        try:
            r = subprocess.run(["pw-cli", "s", str(nid), "Props", f"{{ params = [ {params} ] }}"],
                               capture_output=True, text=True, timeout=3)
            if r.returncode != 0: return False
        except Exception:
            return False
        self.eq, self.pitch, self.noise = eq, pitch, noise
        return True

    @classmethod
    def kill_orphans(cls):
        """Filtros de una sesión anterior que se cerró de golpe."""
        conf_dir = cls.conf_dir().encode()
        my_rt = (os.environ.get("XDG_RUNTIME_DIR") or "").encode()
        for d in os.listdir("/proc"):
            if not d.isdigit(): continue
            try:
                if os.stat(f"/proc/{d}").st_uid != os.getuid(): continue
                with open(f"/proc/{d}/cmdline", "rb") as f:
                    args = f.read().split(b"\0")
                if os.path.basename(args[0]) != b"pipewire" or b"-c" not in args: continue
                if not any(a.startswith(conf_dir) for a in args): continue
                with open(f"/proc/{d}/environ", "rb") as f:
                    if b"XDG_RUNTIME_DIR=" + my_rt not in f.read().split(b"\0"): continue
                os.kill(int(d), signal.SIGTERM)
                log("CLEANUP", f"filtro huérfano {d} terminado")
            except (OSError, ValueError):
                continue
