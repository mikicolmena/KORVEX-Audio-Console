#!/usr/bin/env python3
"""Lanzador de KORVEX Audio Console.

El código vive en el paquete ``korvex/``. Este archivo se mantiene con el
mismo nombre y ruta porque de ellos dependen el actualizador de versiones
anteriores, el autostart y la detección de otra instancia abierta.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    # --action con la app ya abierta: se entrega sin cargar Qt (milisegundos
    # en vez de ~0,3 s; importa con las ruedas de una Stream Deck)
    from korvex.ipc import fast_action  # noqa: E402
    if fast_action(sys.argv[1:]):
        sys.exit(0)
    if "--install-opendeck-plugin" in sys.argv[1:]:
        from korvex.opendeck import cli_install  # noqa: E402
        sys.exit(cli_install())
    from korvex.app import main  # noqa: E402
    main()
