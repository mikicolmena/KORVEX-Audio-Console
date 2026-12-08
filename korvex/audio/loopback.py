"""Enlaces con retardo (pw-loopback) para sincronizar dos salidas."""

import os, signal, subprocess, time
from typing import Optional

from korvex.log import log


class LoopbackProcess:
    """Lleva el audio de un sink virtual (su monitor) a un dispositivo con un
    retardo fijo, para sincronizar dos salidas (los auriculares Bluetooth van
    ~150-250 ms por detrás de los de cable). module-loopback de pipewire-pulse
    no admite retardo, así que se usa pw-loopback (solo con PipeWire)."""
    PREFIX = "korvex_link_"

    def __init__(self, which: str, source_sink: str, target: str, delay_ms: int):
        self.name = f"{self.PREFIX}{which}"
        self.source_sink, self.target, self.delay_ms = source_sink, target, delay_ms
        self.proc: Optional[subprocess.Popen] = None
        self.started_at = 0.0

    def matches(self, source_sink: str, target: str, delay_ms: int) -> bool:
        return (self.source_sink, self.target, self.delay_ms) == (source_sink, target, delay_ms)

    def start(self) -> bool:
        self.started_at = time.time()
        # dont-reconnect: si el dispositivo desaparece, el enlace NO se va a la
        # salida por defecto (System), lo que haría un bucle de audio
        cap = ("{ stream.capture.sink=true node.dont-reconnect=true node.passive=true "
               f"media.name=\"{self.name}\" }}")
        play = f"{{ node.dont-reconnect=true media.name=\"{self.name}\" }}"
        try:
            self.proc = subprocess.Popen(
                ["pw-loopback", "--name", self.name,
                 "--delay", f"{self.delay_ms / 1000.0:.3f}",
                 "-C", self.source_sink, "-P", self.target,
                 "--capture-props", cap, "--playback-props", play],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True)
            return True
        except OSError as e:
            log("OUTPUT", f"pw-loopback: {e}")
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

    @classmethod
    def kill_orphans(cls):
        """pw-loopback de una sesión anterior que se cerró de golpe (mismo
        usuario y misma sesión de audio)."""
        my_rt = (os.environ.get("XDG_RUNTIME_DIR") or "").encode()
        for d in os.listdir("/proc"):
            if not d.isdigit(): continue
            try:
                if os.stat(f"/proc/{d}").st_uid != os.getuid(): continue
                with open(f"/proc/{d}/cmdline", "rb") as f:
                    args = f.read().split(b"\0")
                if os.path.basename(args[0]) != b"pw-loopback": continue
                if not any(a.startswith(cls.PREFIX.encode()) for a in args): continue
                with open(f"/proc/{d}/environ", "rb") as f:
                    if b"XDG_RUNTIME_DIR=" + my_rt not in f.read().split(b"\0"): continue
                os.kill(int(d), signal.SIGTERM)
                log("CLEANUP", f"pw-loopback huérfano {d} terminado")
            except (OSError, ValueError):
                continue
