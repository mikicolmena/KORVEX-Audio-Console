import importlib
import pathlib
import re
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
MODULES = sorted(".".join(p.relative_to(ROOT).with_suffix("").parts)
                 for p in (ROOT / "korvex").rglob("*.py") if p.name != "__main__.py")


@pytest.mark.parametrize("mod", MODULES)
def test_module_imports(mod):
    importlib.import_module(mod)


def test_version_format():
    from korvex import __version__
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)


def test_build_script_reads_same_version():
    from korvex.meta import APP_VERSION
    out = subprocess.run(["sed", "-n", r's/^APP_VERSION = "\(.*\)"$/\1/p', "korvex/meta.py"],
                         cwd=ROOT, capture_output=True, text=True).stdout.strip()
    assert out == APP_VERSION


def test_launcher_name_kept():
    """Versiones anteriores detectan la app y se actualizan por esta ruta."""
    assert (ROOT / "korvexaudioconsole.py").is_file()
    assert (ROOT / "korvex" / "resources" / "logo.png").is_file()
