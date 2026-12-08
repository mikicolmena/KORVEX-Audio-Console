#!/usr/bin/env python3
"""Lanzador de KORVEX Audio Console.

El código vive en el paquete ``korvex/``. Este archivo se mantiene con el
mismo nombre y ruta porque de ellos dependen el actualizador de versiones
anteriores, el autostart y la detección de otra instancia abierta.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from korvex.app import main  # noqa: E402

if __name__ == "__main__":
    main()
