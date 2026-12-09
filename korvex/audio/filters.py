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


def dynamics_available() -> bool:
    """Compresores y limitador de swh-plugins (modo noche, compresor de voz,
    limitador de la salida)."""
    return all(ladspa_available(f) for f in
               ("sc4_1882.so", "sc4m_1916.so", "fast_lookahead_limiter_1913.so"))


# Compresores (SC4 de swh-plugins). "night": modo noche de un canal, iguala el
# volumen (lo fuerte baja, lo flojo sube). "voice": compresor de voz del micro.
COMP_PRESETS = {
    "night": (("RMS/peak", 0.3), ("Attack time (ms)", 10.0), ("Release time (ms)", 300.0),
              ("Threshold level (dB)", -24.0), ("Ratio (1:n)", 4.0),
              ("Knee radius (dB)", 6.0), ("Makeup gain (dB)", 8.0)),
    "voice": (("RMS/peak", 0.0), ("Attack time (ms)", 5.0), ("Release time (ms)", 150.0),
              ("Threshold level (dB)", -22.0), ("Ratio (1:n)", 3.0),
              ("Knee radius (dB)", 6.0), ("Makeup gain (dB)", 7.0)),
}
LIMIT_DB = -1.0          # techo del limitador: ningún pico pasa de -1 dBFS
MAX_DELAY_S = 1.0        # retardo máximo del filtro de salida (los mandos llegan a 0,5 s)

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
    """Un proceso `pipewire -c <conf>` con module-filter-chain. En orden:
    reducción de ruido (micro), ecualizador (biquads de PipeWire), compresor,
    cambio de tono, limitador y retardo. Los mandos del EQ, el tono y el ruido
    se cambian en directo con pw-cli, sin cortar el audio.

    Con dos canales el grafo se escribe a mano, izquierdo y derecho: el
    compresor y el limitador son estéreo (enlazados), así que al bajar el
    volumen por un pico no se desplaza el sonido hacia un lado."""
    PREFIX = "korvex_fx_"

    def __init__(self, name: str, capture_target: str, capture_is_sink: bool,
                 playback: dict, channels: int, eq, pitch: float = 0.0,
                 noise: float = 0.0, comp: str = "", limiter: bool = False,
                 delay_ms: int = 0):
        """eq: 3 o 10 ganancias, o None sin ecualizador. noise: intensidad de la
        reducción de ruido (0 = desactivada, 1-10). comp: "" / "night" / "voice"."""
        self.name = name
        self.node_in = f"{self.PREFIX}{name}_in"
        self.capture_target, self.capture_is_sink = capture_target, capture_is_sink
        self.playback = dict(playback)
        self.playback.setdefault("node.name", f"{self.PREFIX}{name}_out")
        self.channels = channels
        self.eq = normalize_eq(eq) if eq is not None else []   # 3 / 10 bandas, o ninguna
        self.pitch = float(pitch or 0.0)
        self.noise = max(0.0, min(float(NOISE_MAX), float(noise or 0.0)))
        self.comp = comp if comp in COMP_PRESETS else ""
        self.limiter = bool(limiter)
        self.delay_ms = max(0, min(int(MAX_DELAY_S * 1000), int(delay_ms or 0)))
        self.proc: Optional[subprocess.Popen] = None
        self.started_at = 0.0
        self._node_id: Optional[int] = None

    @staticmethod
    def conf_dir() -> str:
        return os.path.join(os.path.expanduser("~/.cache/korvex-audio-console"), "filters")

    def structure(self) -> tuple:
        """Lo que obliga a reiniciar el proceso si cambia (el resto va en directo)."""
        return (self.capture_target, self.capture_is_sink, tuple(sorted(self.playback.items())),
                self.channels, len(self.eq), abs(self.pitch) >= 0.05, self.noise > 0,
                self.comp, self.limiter, self.delay_ms)

    def _q(self, v) -> str:
        return '"' + str(v).replace("\\", "").replace('"', "") + '"'

    def _sides(self) -> tuple:
        return ("_l", "_r") if self.channels == 2 else ("",)

    @staticmethod
    def _controls(pairs) -> str:
        return " ".join(f'"{k}" = {v}' for k, v in pairs)

    def _graph(self):
        """(nodos, enlaces, entradas, salidas) del filter.graph."""
        sides = self._sides()
        nodes: List[str] = []
        chain = {s: [] for s in sides}         # lado -> [(nodo, entrada, salida)]

        def mono(name, body, inp="In", out="Out"):
            for s in sides:
                nodes.append(f"{{ name = {name}{s} {body} }}")
                chain[s].append((f"{name}{s}", inp, out))

        def stereo(name, body, ins, outs):
            nodes.append(f"{{ name = {name} {body} }}")
            for s, i, o in zip(sides, ins, outs):
                chain[s].append((name, i, o))

        if self.noise > 0:
            # Reducción de ruido, antes del ecualizador:
            # 1) quitar graves de fondo (zumbido, golpes en la mesa)
            mono("hp", 'type = builtin label = bq_highpass control = { "Freq" = 90.0 "Q" = 0.7 }')
            # 2) puerta de ruido (swh-plugins): silencio mientras no hablas. El
            #    detector solo escucha la banda de la voz (80 Hz-8 kHz)
            mono("gate", 'type = ladspa plugin = gate_1410 label = gate control = { '
                         '"LF key filter (Hz)" = 80.0 "HF key filter (Hz)" = 8000.0 '
                         f'"Threshold (dB)" = {noise_gate_threshold_db(self.noise)} '
                         '"Attack (ms)" = 2.0 "Hold (ms)" = 250.0 "Decay (ms)" = 150.0 '
                         f'"Range (dB)" = -90.0 "{GATE_OUTPUT_SELECT}" = 0 }}',
                 "Input", "Output")
        if self.eq:
            for (band, label, freq, q), gain in zip(bands_for(self.eq), self.eq):
                mono(band, f'type = builtin label = {label} '
                           f'control = {{ "Freq" = {freq} "Q" = {q} "Gain" = {gain} }}')
        if self.comp:
            ctl = self._controls(COMP_PRESETS[self.comp])
            if len(sides) == 2:
                stereo("comp", f"type = ladspa plugin = sc4_1882 label = sc4 control = {{ {ctl} }}",
                       ("Left input", "Right input"), ("Left output", "Right output"))
            else:
                mono("comp", f"type = ladspa plugin = sc4m_1916 label = sc4m control = {{ {ctl} }}",
                     "Input", "Output")
        if abs(self.pitch) >= 0.05:
            mono("pitch", 'type = ladspa plugin = ladspa-rubberband '
                          'label = rubberband-live-pitchshifter-mono '
                          f'control = {{ "Semitones" = {self.pitch} }}', "Input", "Output")
        if self.limiter:
            ctl = self._controls((("Input gain (dB)", 0.0), ("Limit (dB)", LIMIT_DB),
                                  ("Release time (s)", 0.08)))
            body = (f"type = ladspa plugin = fast_lookahead_limiter_1913 "
                    f"label = fastLookaheadLimiter control = {{ {ctl} }}")
            if len(sides) == 2:
                stereo("limit", body, ("Input 1", "Input 2"), ("Output 1", "Output 2"))
            else:
                # Mono: el limitador estéreo con la misma señal en las dos entradas
                nodes.append(f"{{ name = limit {body} }}")
                chain[""].append(("limit", "Input 1", "Output 1"))
        if self.delay_ms > 0:
            mono("delay", f'type = builtin label = delay config = {{ "max-delay" = {MAX_DELAY_S} }} '
                          f'control = {{ "Delay (s)" = {self.delay_ms / 1000.0} }}')
        if not nodes:
            mono("copy", "type = builtin label = copy")
        links = []
        for s in sides:
            for (a, _ai, ao), (b, bi, _bo) in zip(chain[s], chain[s][1:]):
                links.append(f'{{ output = "{a}:{ao}" input = "{b}:{bi}" }}')
        inputs = [f'"{chain[s][0][0]}:{chain[s][0][1]}"' for s in sides]
        outputs = [f'"{chain[s][-1][0]}:{chain[s][-1][2]}"' for s in sides]
        return nodes, links, inputs, outputs

    def _conf(self) -> str:
        nodes, links, inputs, outputs = self._graph()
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
          inputs = [ {" ".join(inputs)} ]
          outputs = [ {" ".join(outputs)} ]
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
        eq = normalize_eq(eq) if self.eq else []; pitch = float(pitch or 0.0)
        if len(eq) != len(self.eq): return False       # cambio de modo: otro grafo
        noise = self.noise if noise is None else max(0.0, min(float(NOISE_MAX), float(noise)))
        if (abs(pitch) >= 0.05) != (abs(self.pitch) >= 0.05): return False
        if (noise > 0) != (self.noise > 0): return False
        sides = self._sides()
        params = " ".join(f'"{band}{s}:Gain" {g}' for (band, *_), g in zip(bands_for(eq), eq)
                          for s in sides) if eq else ""
        if abs(pitch) >= 0.05: params += f' "pitch:Semitones" {pitch}'
        if noise > 0:
            params += "".join(f' "gate{s}:Threshold (dB)" {noise_gate_threshold_db(noise)}'
                              for s in sides)
        if not params.strip(): return True             # nada que se mueva en directo
        nid = self._find_node()
        if nid is None: return False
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
