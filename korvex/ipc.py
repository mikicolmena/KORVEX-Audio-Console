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
    meters a,b       manda los niveles de esos canales (su sink, o «mic») como
                     «peaks {"korvex_ch_x": 0-100, …}», ~15 veces/s y solo si
                     cambian; «meters» a secas deja de mandarlos
    nowplaying on    manda lo que suena: «nowplaying {"id", "title", "artist",
                     "player", "image", "image_paused"}» (las imágenes, PNG
                     de la tecla en data:) o «nowplaying null» si no hay
                     reproductores; ahora y al cambiar de canción.
                     «nowplaying off» deja de mandarlo

El estado lleva además ``media`` ({"playing": bool, "players": int}, ver
korvex.media) en cuanto hay alguien suscrito.

Conectar y cerrar sin mandar nada = mostrar la ventana (lo de siempre).
El socket vive en XDG_RUNTIME_DIR (solo lo puede abrir tu usuario).

OpenDeck en Flatpak no ve XDG_RUNTIME_DIR, pero comparte la red del equipo y
con ella los sockets Unix «abstractos». Por eso KORVEX abre además uno
abstracto (``abstract_name()``) al que solo dejamos entrar a procesos de tu
usuario que no estén en un Flatpak o que sean el Flatpak de OpenDeck
(``peer_allowed``). El plugin, a su vez, comprueba que al otro lado hay un
proceso de tu usuario.
"""

import configparser, json, os, socket, struct, time
from typing import List, Optional

PROTOCOL_VERSION = 4   # 2: mic:set, second:*, output:<salida>; outputs y second en el estado
                       # 3: media:* y «media» en el estado; meters / peaks (vúmetros)
                       # 4: nowplaying (portada de lo que suena)
MAX_LINE = 4096              # una orden nunca es tan larga: más es basura
SOCKET_NAME = "korvex-audio-console.sock"
# Flatpaks que pueden entrar por el socket abstracto (OpenDeck en Flathub)
ALLOWED_FLATPAKS = frozenset({"me.amankhanna.opendeck"})


def abstract_name() -> str:
    """Nombre del socket abstracto (sin el «\\0» inicial). Lleva el uid
    porque el espacio abstracto lo comparten todos los usuarios del equipo."""
    return f"korvex-audio-console.{os.getuid()}"


def peer_cred(fd: int):
    """(pid, uid, gid) del proceso al otro lado de un socket Unix."""
    with socket.socket(fileno=os.dup(fd)) as s:
        return struct.unpack("3i", s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                                struct.calcsize("3i")))


def flatpak_app(pid: int) -> Optional[str]:
    """Id del Flatpak en el que corre ``pid``; "" si no es un Flatpak.
    None si no se puede saber (proceso ya cerrado, sin permiso…)."""
    root = f"/proc/{pid}/root"
    try:
        with open(os.path.join(root, ".flatpak-info"), encoding="utf-8") as f:
            text = f.read(65536)
    except FileNotFoundError:
        return "" if os.path.isdir(root) else None
    except OSError:
        return None
    cp = configparser.ConfigParser(interpolation=None)
    try: cp.read_string(text)
    except configparser.Error: return None
    # Una app lleva [Application]; un runtime lanzado a pelo solo [Runtime]
    return (cp.get("Application", "name", fallback=None)
            or cp.get("Runtime", "name", fallback=None))


def peer_allowed(fd: int) -> bool:
    """¿Puede usar el socket abstracto quien se acaba de conectar? Tu usuario
    y, si va en un Flatpak, solo OpenDeck (otras apps en Flatpak con red no)."""
    try: pid, uid, _gid = peer_cred(fd)
    except OSError: return False
    if uid != os.getuid() or pid <= 0: return False
    app = flatpak_app(pid)
    return app == "" or app in ALLOWED_FLATPAKS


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
    deadline = time.monotonic() + timeout
    while True:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(timeout)
                s.connect(path or socket_path())
                s.sendall(data)
            return True
        except (BlockingIOError, InterruptedError):
            # La cola del socket está llena (muchas órdenes a la vez, p. ej. una
            # macro): un socket Unix con timeout no espera, falla al momento.
            # Se reintenta un poco en vez de caer al camino lento con Qt.
            if time.monotonic() >= deadline: return False
            time.sleep(0.005)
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
           "monitor": bool(m.get("monitor")),
           "eq": korvex_mic and _eq_on(m.get("eq_mode"), m.get("eq"), m.get("eq_pro")),
           "eq_bypass": bool(m.get("eq_bypass"))}
    duck = state.ducking or {}
    out = state.current_output_sink or ""
    phys = [d for d in state.physical_sinks or [] if d.get("name")]
    out_desc = next((d.get("description", "") for d in phys if d.get("name") == out), out)
    sc = getattr(state, "second_output", None) or {}
    return {"v": PROTOCOL_VERSION, "app": app_version, "channels": chans, "mic": mic,
            "ducking": bool(duck.get("enabled")),
            "ducking_ready": bool(duck.get("trigger")) and bool(duck.get("targets")),
            "limiter": bool((state.limiter or {}).get("enabled")),
            "output": out_desc, "output_id": out,
            "outputs": [{"id": d["name"], "name": d.get("description") or d["name"]}
                        for d in phys[:32]],
            "second": {"ready": bool(sc.get("sink")), "enabled": bool(sc.get("enabled")),
                       "volume": int(sc.get("volume", 100) or 0),
                       "name": str(sc.get("desc") or sc.get("sink") or "")}}


def _eq_on(mode, eq, eq_pro) -> bool:
    """¿Tiene el micro un ecualizador que suene? (sin importar filters: Qt no)."""
    gains = eq_pro if mode == "pro" else eq
    try: return any(abs(float(g)) >= 0.05 for g in gains or [])
    except (TypeError, ValueError): return False


def encode_state(snapshot: Optional[dict]) -> bytes:
    return ("state " + json.dumps(snapshot, ensure_ascii=False,
                                  separators=(",", ":")) + "\n").encode("utf-8")
