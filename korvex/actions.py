"""Órdenes de los atajos (globales de KDE, ``--action`` y menú de la bandeja).

Formato (el canal es su nombre visible o su sink):

    show              mostrar u ocultar la ventana
    mute:Gaming       mutear / desmutear un canal
    mute:*            mutear / desmutear todos los canales
    up:Gaming         subir 5 %
    down:Gaming       bajar 5 %
    up:Gaming:2       subir (o bajar) otro paso, del 1 al 100 % (ruedas de una Stream Deck)
    set:Gaming:50     poner el volumen exacto (0-100)
    eq:Gaming         quitar / volver a poner el ecualizador del canal (comparar)
    night:Gaming      activar / quitar el modo noche del canal
    mic:mute          mutear / desmutear el micrófono
    mic:up, mic:down  subir / bajar el micrófono 5 % (mic:up:2: con otro paso)
    mic:set:80        poner el volumen exacto del micrófono (0-100)
    mic:noise         activar / quitar la reducción de ruido
    mic:comp          activar / quitar el compresor de voz
    mic:eq            quitar / volver a poner el ecualizador del micro
    mic:monitor       oírte / dejar de oírte
    limiter           activar / quitar el limitador de la salida
    duck              activar / quitar el ducking
    output:next       pasar a la siguiente salida (auriculares, altavoces…)
    output:Auriculares  pasar a esa salida (su nombre visible o su sink)
    second:toggle     activar / quitar la doble salida
    second:up, second:down, second:set:80   volumen de la doble salida (second:up:2…)
    media:playpause   reproducir / pausar la música (Spotify, el navegador…)
    media:next, media:previous   canción siguiente / anterior

Las de volumen que llegan seguidas (una rueda girando, una tecla que se
repite) se juntan en una sola (ver VolumeBatch): el motor no se atasca.
"""

from dataclasses import dataclass
from typing import Optional

from korvex.i18n import N_

STEP = 5     # % que suben/bajan up y down

# Ayuda que se ve en Ajustes (se traduce al mostrarla: tr(desc, step=STEP), y
# en los ejemplos la palabra «Canal» por CHANNEL_WORD traducida)
CHANNEL_WORD = N_("Canal")
HELP_LINES = (
    ("show", N_("mostrar u ocultar la ventana")),
    ("mute:Canal", N_("mutear / desmutear un canal")),
    ("mute:*", N_("mutear / desmutear todos")),
    ("up:Canal / down:Canal", N_("subir / bajar un {step} %")),
    ("up:Canal:2 / down:Canal:2", N_("subir / bajar con otro paso (1-100 %)")),
    ("set:Canal:50", N_("volumen exacto")),
    ("eq:Canal", N_("quitar / poner su ecualizador")),
    ("night:Canal", N_("modo noche del canal")),
    ("mic:mute", N_("mutear / desmutear el micrófono")),
    ("mic:up / mic:down", N_("subir / bajar el micrófono")),
    ("mic:noise / mic:comp / mic:eq", N_("ruido, compresor o ecualizador del micro")),
    ("mic:monitor", N_("oírte / dejar de oírte")),
    ("limiter / duck", N_("limitador de la salida / ducking")),
    ("output:next", N_("siguiente salida de audio")),
    ("output:HDMI", N_("pasar a esa salida de audio")),
    ("mic:set:80", N_("volumen exacto del micrófono")),
    ("second:toggle", N_("doble salida sí / no")),
    ("second:up / second:down / second:set:80", N_("volumen de la doble salida")),
    ("media:playpause", N_("reproducir / pausar la música")),
    ("media:next / media:previous", N_("canción siguiente / anterior")),
)

# Órdenes sin canal (además de show y mic:mute)
GLOBAL_ACTIONS = ("mic:up", "mic:down", "mic:noise", "mic:comp", "mic:eq", "mic:monitor",
                  "limiter", "duck", "output:next", "second:toggle", "second:up", "second:down")
# Las que aceptan un número detrás: el paso (up/down, 1-100) o el volumen (set, 0-100)
STEP_ACTIONS = ("mic:up", "mic:down", "second:up", "second:down")
SET_ACTIONS = ("mic:set", "second:set")
# Música (korvex.media): no pasan por el motor de audio
MEDIA_ACTIONS = ("media:playpause", "media:next", "media:previous")


@dataclass(frozen=True)
class Action:
    kind: str                  # "show", "mute", "up", "down", "set", "eq", "night",
                               # "mic_mute", "output" (channel = la salida),
                               # "media" (channel = playpause, next o previous) o
                               # "global" (channel = la orden, p. ej. "duck")
    channel: str = ""
    value: Optional[int] = None   # set y mic:set: volumen; up/down y mic:up…: el paso


def _split_step(rest: str):
    """"Gaming:2" -> ("Gaming", 2); sin paso (o fuera de 1-100) -> (rest, None).
    El nombre del canal puede llevar «:», así que el paso es lo último."""
    ch, sep, num = rest.rpartition(":")
    if sep and ch and num.strip().isdigit() and 1 <= int(num) <= 100:
        return ch, int(num)
    return rest, None


def parse_action(spec: str) -> Optional[Action]:
    """Texto -> Action, o None si no es válido."""
    spec = (spec or "").strip()
    if spec == "show":
        return Action("show")
    if spec == "mic:mute":
        return Action("mic_mute")
    if spec in GLOBAL_ACTIONS:
        return Action("global", spec)
    if spec in MEDIA_ACTIONS:
        return Action("media", spec.partition(":")[2])
    for cmd in STEP_ACTIONS + SET_ACTIONS:
        if spec.startswith(cmd + ":"):
            num = spec[len(cmd) + 1:].strip()
            if not num.isdigit(): return None
            n = int(num)
            if cmd in SET_ACTIONS: return Action("global", cmd, min(100, n))
            return Action("global", cmd, n) if 1 <= n <= 100 else None
        if spec == cmd and cmd in SET_ACTIONS:
            return None
    act, sep, rest = spec.partition(":")
    if not sep or not rest:
        return None
    if act in ("up", "down"):
        ch, step = _split_step(rest)
        return Action(act, ch, step)
    if act in ("mute", "eq", "night"):
        return Action(act, rest)
    if act == "output":
        return Action("output", rest.strip()) if rest.strip() else None
    if act == "set":
        # El nombre del canal puede llevar «:»; el número va al final
        ch, sep, num = rest.rpartition(":")
        if not sep or not ch or not num.strip().isdigit():
            return None
        return Action("set", ch, max(0, min(100, int(num))))
    return None


def global_spec(act: Action) -> str:
    """Action "global" -> el texto que entiende el motor ("mic:up:2", "duck")."""
    return f"{act.channel}:{act.value}" if act.value is not None else act.channel


class VolumeBatch:
    """Junta las órdenes de volumen que llegan seguidas (una rueda que gira
    rápido, una tecla que se repite, dos ruedas a la vez…) para que el motor
    haga UNA sola por canal en vez de cientos en cola.

    Por cada destino guarda un volumen exacto (si llegó un set) y lo que hay
    que sumar después: up 2 + up 2 + set 50 + up 2 -> set 52."""

    def __init__(self):
        self._pending = {}                  # destino -> [exacto o None, suma]

    def __bool__(self): return bool(self._pending)

    def add(self, target, op: str, value: Optional[int]):
        """op: "up", "down" (value = paso o None) o "set" (value = volumen)."""
        p = self._pending.setdefault(target, [None, 0])
        if op == "set":
            p[0], p[1] = max(0, min(100, int(value or 0))), 0
        else:
            step = value if value is not None and 0 < value <= 100 else STEP
            p[1] = max(-100, min(100, p[1] + (step if op == "up" else -step)))

    def take(self):
        """-> [(destino, "set"|"up"|"down", valor)] y se vacía. Sin cambio neto
        (subir y bajar lo mismo) no queda nada."""
        out = []
        for target, (exact, rel) in self._pending.items():
            if exact is not None:
                out.append((target, "set", max(0, min(100, exact + rel))))
            elif rel:
                out.append((target, "up" if rel > 0 else "down", abs(rel)))
        self._pending.clear()
        return out
