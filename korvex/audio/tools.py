"""Herramientas del sistema de audio disponibles (se miran una vez al importar)."""

import shutil, sys


HAS_PW_METADATA = shutil.which("pw-metadata") is not None
HAS_PACTL = shutil.which("pactl") is not None
HAS_PW_DUMP = shutil.which("pw-dump") is not None
HAS_PAREC = shutil.which("parec") is not None
BIG_ENDIAN = sys.byteorder == "big"   # parec entrega s16le
