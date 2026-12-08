"""KORVEX Audio Console: mezclador de audio virtual para Linux (PipeWire/PulseAudio).

Organización del paquete (más detalle en docs/ARCHITECTURE.md):

- ``korvex.audio``   motor de audio (hilo propio): canales, salidas, micro…
- ``korvex.apps``    identificación de apps y juegos, e iconos
- ``korvex.ui``      interfaz Qt: ventana, páginas, diálogos y controles
- ``korvex.app``     punto de entrada (``main``)
"""

from korvex.meta import APP_VERSION as __version__

__all__ = ["__version__"]
