"""Filtros de PipeWire (filter-chain): ecualizador y cambio de tono."""

import json, os, signal, subprocess, time
from typing import List, Optional

from korvex.log import log, log_once


# Bandas del ecualizador: (nombre, filtro de PipeWire, frecuencia, Q)
EQ_BANDS = (("low", "bq_lowshelf", 120.0, 0.7),
            ("mid", "bq_peaking", 1200.0, 0.8),
            ("high", "bq_highshelf", 6000.0, 0.7))
EQ_MAX_DB = 12

def ladspa_dirs() -> List[str]:
    dirs = [d for d in (os.environ.get("LADSPA_PATH") or "").split(":") if d]
    return dirs + ["/usr/lib/ladspa", "/usr/lib/x86_64-linux-gnu/ladspa",
                   "/usr/lib64/ladspa", "/usr/local/lib/ladspa"]

_rubberband_cache = [0.0, False]
def rubberband_available() -> bool:
    """Plugin del cambio de tono (paquete rubberband-ladspa). Se vuelve a
    mirar cada 30 s, por si se instala con la app abierta."""
    if time.time() - _rubberband_cache[0] > 30:
        _rubberband_cache[:] = [time.time(), any(
            os.path.isfile(os.path.join(d, "ladspa-rubberband.so")) for d in ladspa_dirs())]
    return _rubberband_cache[1]

def eq_is_flat(eq) -> bool:
    return not eq or all(abs(float(g)) < 0.05 for g in eq)

def clean_eq(eq) -> List[float]:
    try:
        vals = [max(-EQ_MAX_DB, min(EQ_MAX_DB, round(float(g), 1))) for g in list(eq)[:3]]
    except (TypeError, ValueError):
        vals = []
    return (vals + [0.0, 0.0, 0.0])[:3]

class FilterProcess:
    """Un proceso `pipewire -c <conf>` con module-filter-chain: ecualizador
    (biquads de PipeWire) y, si se pide, cambio de tono (LADSPA rubberband).
    Los mandos se cambian en directo con pw-cli, sin cortar el audio."""
    PREFIX = "korvex_fx_"

    def __init__(self, name: str, capture_target: str, capture_is_sink: bool,
                 playback: dict, channels: int, eq, pitch: float = 0.0):
        self.name = name
        self.node_in = f"{self.PREFIX}{name}_in"
        self.capture_target, self.capture_is_sink = capture_target, capture_is_sink
        self.playback = dict(playback)
        self.playback.setdefault("node.name", f"{self.PREFIX}{name}_out")
        self.channels = channels
        self.eq = clean_eq(eq)
        self.pitch = float(pitch or 0.0)
        self.proc: Optional[subprocess.Popen] = None
        self.started_at = 0.0
        self._node_id: Optional[int] = None

    @staticmethod
    def conf_dir() -> str:
        return os.path.join(os.path.expanduser("~/.cache/korvex-audio-console"), "filters")

    def structure(self) -> tuple:
        """Lo que obliga a reiniciar el proceso si cambia (el resto va en directo)."""
        return (self.capture_target, self.capture_is_sink, tuple(sorted(self.playback.items())),
                self.channels, abs(self.pitch) >= 0.05)

    def _q(self, v) -> str:
        return '"' + str(v).replace("\\", "").replace('"', "") + '"'

    def _conf(self) -> str:
        nodes, links = [], []
        prev = None
        for (band, label, freq, q), gain in zip(EQ_BANDS, self.eq):
            nodes.append(f'{{ type = builtin name = {band} label = {label} '
                         f'control = {{ "Freq" = {freq} "Q" = {q} "Gain" = {gain} }} }}')
            if prev: links.append(f'{{ output = "{prev}:Out" input = "{band}:In" }}')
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

    def set_params(self, eq, pitch: float) -> bool:
        """Cambia los mandos en directo. False si hace falta reiniciar
        (p. ej. activar/quitar el cambio de tono)."""
        eq = clean_eq(eq); pitch = float(pitch or 0.0)
        if (abs(pitch) >= 0.05) != (abs(self.pitch) >= 0.05): return False
        nid = self._find_node()
        if nid is None: return False
        params = " ".join(f'"{band}:Gain" {g}' for (band, *_), g in zip(EQ_BANDS, eq))
        if abs(pitch) >= 0.05: params += f' "pitch:Semitones" {pitch}'
        try:
            r = subprocess.run(["pw-cli", "s", str(nid), "Props", f"{{ params = [ {params} ] }}"],
                               capture_output=True, text=True, timeout=3)
            if r.returncode != 0: return False
        except Exception:
            return False
        self.eq, self.pitch = eq, pitch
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
