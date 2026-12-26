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
    mic:noise         activar / quitar la reducción de ruido
    mic:comp          activar / quitar el compresor de voz
    mic:eq            quitar / volver a poner el ecualizador del micro
    mic:monitor       oírte / dejar de oírte
    limiter           activar / quitar el limitador de la salida
    duck              activar / quitar el ducking
    output:next       pasar a la siguiente salida (auriculares, altavoces…)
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
)

# Órdenes sin canal (además de show y mic:mute)
GLOBAL_ACTIONS = ("mic:up", "mic:down", "mic:noise", "mic:comp", "mic:eq", "mic:monitor",
                  "limiter", "duck", "output:next")


@dataclass(frozen=True)
class Action:
    kind: str                  # "show", "mute", "up", "down", "set", "eq", "night",
                               # "mic_mute" o "global" (channel = la orden, p. ej. "duck")
    channel: str = ""
    value: Optional[int] = None   # set: volumen; up/down y mic:up/mic:down: el paso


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
    for cmd in ("mic:up", "mic:down"):
        if spec.startswith(cmd + ":"):
            num = spec[len(cmd) + 1:].strip()
            if num.isdigit() and 1 <= int(num) <= 100:
                return Action("global", cmd, int(num))
            return None
    act, sep, rest = spec.partition(":")
    if not sep or not rest:
        return None
    if act in ("up", "down"):
        ch, step = _split_step(rest)
        return Action(act, ch, step)
    if act in ("mute", "eq", "night"):
        return Action(act, rest)
    if act == "set":
        # El nombre del canal puede llevar «:»; el número va al final
        ch, sep, num = rest.rpartition(":")
        if not sep or not ch or not num.strip().isdigit():
            return None
        return Action("set", ch, max(0, min(100, int(num))))
    return None
