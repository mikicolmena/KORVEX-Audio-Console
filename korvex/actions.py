"""Órdenes de los atajos (globales de KDE, ``--action`` y menú de la bandeja).

Formato (el canal es su nombre visible o su sink):

    show              mostrar u ocultar la ventana
    mute:Gaming       mutear / desmutear un canal
    mute:*            mutear / desmutear todos los canales
    up:Gaming         subir 5 %
    down:Gaming       bajar 5 %
    set:Gaming:50     poner el volumen exacto (0-100)
    mic:mute          mutear / desmutear el micrófono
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
    ("set:Canal:50", N_("volumen exacto")),
    ("mic:mute", N_("mutear / desmutear el micrófono")),
)


@dataclass(frozen=True)
class Action:
    kind: str                  # "show", "mute", "up", "down", "set", "mic_mute"
    channel: str = ""
    value: Optional[int] = None


def parse_action(spec: str) -> Optional[Action]:
    """Texto -> Action, o None si no es válido."""
    spec = (spec or "").strip()
    if spec == "show":
        return Action("show")
    if spec == "mic:mute":
        return Action("mic_mute")
    act, sep, rest = spec.partition(":")
    if not sep or not rest:
        return None
    if act in ("mute", "up", "down"):
        return Action(act, rest)
    if act == "set":
        # El nombre del canal puede llevar «:»; el número va al final
        ch, sep, num = rest.rpartition(":")
        if not sep or not ch or not num.strip().isdigit():
            return None
        return Action("set", ch, max(0, min(100, int(num))))
    return None
