"""Canal de control local (socket Unix de la instancia única).

Lo usan ``--action``, los atajos de otros escritorios y el plugin de Stream
Deck (OpenDeck). Este módulo NO importa Qt ni nada pesado: así
``korvex-audio-console --action …`` manda la orden en unos milisegundos sin
cargar la interfaz.

Protocolo: líneas de texto UTF-8 terminadas en «\\n».

Cliente -> KORVEX
    action <orden>   ejecuta una orden (ver korvex.actions)
    state            responde una vez con «state <json>»
    subscribe        responde «state <json>» y vuelve a mandarlo cada vez que
                     cambia algo (volumen, mute, micro…), nunca más de 4 veces/s
    ping             responde «pong»

Conectar y cerrar sin mandar nada = mostrar la ventana (lo de siempre).
El socket vive en XDG_RUNTIME_DIR (solo lo puede abrir tu usuario).
"""

import json, os, socket
from typing import List, Optional

PROTOCOL_VERSION = 1
MAX_LINE = 4096              # una orden nunca es tan larga: más es basura
SOCKET_NAME = "korvex-audio-console.sock"


def socket_path() -> str:
    base = os.environ.get("XDG_RUNTIME_DIR")
    if not base or not os.path.isdir(base):
        # Sin XDG_RUNTIME_DIR: carpeta propia (antes no se creaba y la
        # instancia única no funcionaba)
        base = f"/tmp/korvex-{os.getuid()}"
        try: os.makedirs(base, mode=0o700, exist_ok=True)
        except OSError: pass
    return os.path.join(base, SOCKET_NAME)


def arg_value(argv: List[str], name: str) -> Optional[str]:
    """Valor de «--name valor» o «--name=valor»; "" si va sin valor; None si no está."""
    for i, a in enumerate(argv):
        if a == name: return argv[i + 1] if i + 1 < len(argv) else ""
        if a.startswith(name + "="): return a.split("=", 1)[1]
    return None


def send_action(spec: str, timeout: float = 0.5, path: Optional[str] = None) -> bool:
    """Manda una orden a la KORVEX abierta. False si no está abierta."""
    spec = " ".join((spec or "").split()) or "show"     # una sola línea
    data = f"action {spec}\n".encode("utf-8", "replace")
    if len(data) > MAX_LINE: return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(path or socket_path())
            s.sendall(data)
        return True
    except OSError:
        return False


def fast_action(argv: List[str]) -> bool:
    """``--action`` sin cargar Qt. True si ya se entregó la orden; False para
    seguir por el camino normal (que avisa de que la app no está abierta)."""
    spec = arg_value(argv, "--action")
    return spec is not None and send_action(spec)


def deck_state(state, app_version: str = "") -> dict:
    """Lo que necesita una Stream Deck del último AppState: canales en su
    orden, micrófono, ducking, limitador y salida. Solo datos que cambian
    poco (nada de vúmetros), para mandarlo solo cuando cambia."""
    chans = []
    for sn in state.channel_order:
        ci = state.channels.get(sn)
        if ci is None: continue
        try: eq = ci.active_eq()
        except Exception: eq = []
        chans.append({"id": sn, "name": ci.name, "volume": int(ci.volume),
                      "mute": bool(ci.mute), "system": bool(ci.is_system),
                      "eq": any(abs(float(g)) >= 0.05 for g in eq or []),
                      "eq_bypass": bool(getattr(ci, "eq_bypass", False)),
                      "night": bool(getattr(ci, "night", False))})
    m = state.mic or {}
    korvex_mic = bool(m.get("enabled")) and bool(m.get("active"))
    mic = {"korvex": korvex_mic,
           # KORVEX Mic si está activo; si no, el micro del sistema (como la bandeja)
           "mute": bool(m.get("mute")) if korvex_mic else bool(m.get("system_mute")),
           "volume": int(m.get("volume", 100)) if korvex_mic else m.get("system_volume"),
           "noise": bool(m.get("noise_enabled")), "comp": bool(m.get("comp")),
           "monitor": bool(m.get("monitor"))}
    duck = state.ducking or {}
    out = state.current_output_sink or ""
    out_desc = next((d.get("description", "") for d in state.physical_sinks or []
                     if d.get("name") == out), out)
    return {"v": PROTOCOL_VERSION, "app": app_version, "channels": chans, "mic": mic,
            "ducking": bool(duck.get("enabled")),
            "ducking_ready": bool(duck.get("trigger")) and bool(duck.get("targets")),
            "limiter": bool((state.limiter or {}).get("enabled")),
            "output": out_desc}


def encode_state(snapshot: Optional[dict]) -> bytes:
    return ("state " + json.dumps(snapshot, ensure_ascii=False,
                                  separators=(",", ":")) + "\n").encode("utf-8")
