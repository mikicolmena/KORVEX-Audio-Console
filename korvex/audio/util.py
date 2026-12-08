"""Utilidades de nombres de canales/sinks y de módulos de Pulse."""

import re
from typing import Dict


def slugify(text: str) -> str:
    # Solo ASCII: PulseAudio clásico no acepta "korvex_ch_música" como nombre de
    # sink ("Música" -> "musica"). Los canales ya creados guardan su sink_name.
    import unicodedata
    text = unicodedata.normalize("NFKD", text.strip().lower())
    text = text.encode("ascii", "ignore").decode("ascii")
    text = re.sub(r'[^\w\s-]', '', text, flags=re.ASCII)
    return re.sub(r'[-\s]+', '_', text)[:40] or "canal"

def sanitize_channel_name(name: str) -> str:
    """Hace seguro un nombre visible para los argumentos de módulo de Pulse/PipeWire.
    Las comillas y barras invertidas rompen `device.description='...'`, así que se
    sustituyen por sus equivalentes tipográficos (se ven casi igual)."""
    name = (name or "").strip()
    name = name.replace("\\", "/").replace("'", "\u2019").replace('"', "\u201d")
    return re.sub(r"\s+", " ", name)[:60]

def generate_sink_name(base_name: str) -> str:
    return f"korvex_ch_{slugify(base_name)}"

def parse_module_args(args_str: str) -> Dict[str, str]:
    res = {}
    for m in re.finditer(r'(\w+)\s*=\s*("([^"]*)"|(\S+))', args_str or ""):
        k = m.group(1)
        v = m.group(3) if m.group(3) is not None else m.group(4)
        res[k] = v.strip('"')
    return res

def is_index_error(exc: Exception) -> bool:
    s = str(exc)
    return s.isdigit() or "No such" in s or "does not exist" in s
