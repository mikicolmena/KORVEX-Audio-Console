"""Configuración común de las pruebas.

Ninguna prueba toca el audio real: no se conecta a PipeWire/PulseAudio, Qt
corre sin pantalla (offscreen) y HOME apunta a una carpeta temporal para que
config, cachés y registro no pisen los del usuario."""

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_STATE_HOME", str(home / ".local/state"))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    return home


@pytest.fixture(scope="session")
def qapp():
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def worker(qapp, tmp_path):
    """AudioWorker sin arrancar (sin conexión de audio)."""
    from korvex.audio.worker import AudioWorker
    return AudioWorker(str(tmp_path / "cfg"))
