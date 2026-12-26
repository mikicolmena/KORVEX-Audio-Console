"""Permite arrancar la app con ``python3 -m korvex``."""

import sys

from korvex.ipc import fast_action

# --action con la app ya abierta: sin cargar Qt (ver korvexaudioconsole.py)
if fast_action(sys.argv[1:]):
    sys.exit(0)
if "--install-opendeck-plugin" in sys.argv[1:]:
    from korvex.opendeck import cli_install
    sys.exit(cli_install())
from korvex.app import main
main()
