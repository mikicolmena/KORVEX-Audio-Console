"""OpenDeck en Flatpak: no ve el socket de KORVEX en XDG_RUNTIME_DIR y entra
por el socket abstracto, que solo deja pasar a tu usuario y al Flatpak de
OpenDeck. La última prueba lo comprueba dentro de un sandbox de verdad
(el mismo runtime que usa OpenDeck en Flathub) si está instalado."""

import asyncio, os, shutil, subprocess, threading, uuid

import pytest

from korvex import ipc
from tests.test_streamdeck import PLUGIN_DIR, load_plugin, pump

RUNTIME = "org.gnome.Platform//50"     # el de me.amankhanna.opendeck


def _abstract():
    return f"korvex-test.{os.getpid()}.{uuid.uuid4().hex[:8]}"


@pytest.fixture
def server(qapp, tmp_path):
    from korvex.control_server import ControlServer
    calls = []
    srv = ControlServer(str(tmp_path / "k.sock"), calls.append, lambda: None, abstract=_abstract())
    assert srv.listen()
    assert srv._abstract is not None
    srv.calls = calls
    yield srv
    srv.close()


def test_peer_allowed_rules(monkeypatch):
    me = os.getuid()
    cases = [((10, me, 0), "", True),                         # tu usuario, sin Flatpak
             ((10, me, 0), "me.amankhanna.opendeck", True),   # OpenDeck en Flatpak
             ((10, me, 0), "org.example.Otra", False),        # otra app en Flatpak
             ((10, me, 0), None, False),                      # no se sabe qué es
             ((10, me + 1, 0), "", False),                    # otro usuario
             ((0, me, 0), "", False)]                         # pid de otro espacio
    for cred, app, ok in cases:
        monkeypatch.setattr(ipc, "peer_cred", lambda fd, c=cred: c)
        monkeypatch.setattr(ipc, "flatpak_app", lambda pid, a=app: a)
        assert ipc.peer_allowed(0) is ok, (cred, app)


def test_flatpak_app_of_this_process():
    assert ipc.flatpak_app(os.getpid()) == ""            # pytest no va en un Flatpak
    assert ipc.flatpak_app(2 ** 22 + 12345) is None       # proceso que no existe


def test_abstract_name_matches_plugin():
    assert load_plugin().korvex_abstract_name() == ipc.abstract_name()


def _run_async(coro_fn):
    out = {}

    def run():
        try: out["ok"] = asyncio.run(coro_fn())
        except Exception as e: out["err"] = e
    t = threading.Thread(target=run); t.start()
    return t, out


def test_plugin_falls_back_to_abstract(qapp, server, tmp_path):
    """Sin el socket de siempre (como dentro del Flatpak), el plugin entra por
    el abstracto, se suscribe y manda órdenes."""
    p = load_plugin()

    async def go():
        r, w = await p.open_korvex(str(tmp_path / "no-existe.sock"), server.abstract)
        w.write(b"subscribe\naction mute:Gaming\n"); await w.drain()
        line = await asyncio.wait_for(r.readline(), 3)
        w.close()
        return line
    t, out = _run_async(go)
    assert pump(qapp, lambda: not t.is_alive(), timeout=5)
    assert out.get("ok", b"").startswith(b"state "), out
    assert pump(qapp, lambda: server.calls == ["mute:Gaming"])


def test_plugin_prefers_normal_socket(qapp, server):
    p = load_plugin()

    async def go():
        r, w = await p.open_korvex(server.path, "nombre-que-no-existe")
        w.write(b"action mute:*\n"); await w.drain(); w.close()
        return True
    t, out = _run_async(go)
    assert pump(qapp, lambda: not t.is_alive(), timeout=5) and out.get("ok"), out
    assert pump(qapp, lambda: server.calls == ["mute:*"])


def test_abstract_rejects_strangers(qapp, server, monkeypatch):
    """Si quien conecta no pasa el filtro, se le cierra sin ejecutar nada."""
    import korvex.control_server as cs
    monkeypatch.setattr(cs, "peer_allowed", lambda fd: False)
    import socket
    s = socket.socket(socket.AF_UNIX); s.settimeout(2)
    s.connect("\0" + server.abstract); s.sendall(b"action mute:*\n")
    pump(qapp, lambda: False, timeout=0.3)
    assert server.calls == [] and not server._clients
    s.close()


def test_plugin_rejects_server_of_other_user(monkeypatch, tmp_path):
    """El nombre abstracto lo podría ocupar otro usuario: el plugin lo nota."""
    p = load_plugin()
    import socket
    name = _abstract()
    srv = socket.socket(socket.AF_UNIX); srv.bind("\0" + name); srv.listen()
    real = os.getuid
    monkeypatch.setattr(p.os, "getuid", lambda: real() + 1)   # «yo» soy otro uid
    with pytest.raises(ConnectionRefusedError):
        asyncio.run(p.open_korvex(str(tmp_path / "x.sock"), name))
    srv.close()


def _sandbox_ready():
    if not shutil.which("flatpak"): return False
    r = subprocess.run(["flatpak", "info", RUNTIME], capture_output=True)
    return r.returncode == 0


@pytest.mark.skipif(not _sandbox_ready(), reason=f"flatpak o {RUNTIME} no instalado")
@pytest.mark.parametrize("allowed", [True, False])
def test_real_flatpak_sandbox(qapp, server, tmp_path, monkeypatch, allowed):
    """El plugin dentro de un sandbox Flatpak real con los permisos de
    OpenDeck (red sí, XDG_RUNTIME_DIR no). Un Flatpak que no sea OpenDeck se
    rechaza; si está en la lista, funciona."""
    if allowed:
        monkeypatch.setattr(ipc, "ALLOWED_FLATPAKS", frozenset({RUNTIME.split("//")[0]}))
    script = tmp_path / "client.py"
    script.write_text(
        "import asyncio, importlib.util, os, sys\n"
        "spec = importlib.util.spec_from_file_location('pl', sys.argv[1] + '/plugin.py')\n"
        "p = importlib.util.module_from_spec(spec); spec.loader.exec_module(p)\n"
        "assert p.IN_FLATPAK\n"
        "async def go():\n"
        "    r, w = await p.open_korvex(p.korvex_socket_path(), sys.argv[2])\n"
        "    w.write(b'subscribe\\naction mute:Gaming\\n'); await w.drain()\n"
        "    line = await asyncio.wait_for(r.readline(), 3)\n"
        "    print('STATE' if line.startswith(b'state ') else 'CLOSED', flush=True)\n"
        "asyncio.run(go())\n")
    cmd = ["flatpak", "run", "--share=network", "--nofilesystem=host",
           f"--filesystem={PLUGIN_DIR}:ro", f"--filesystem={tmp_path}:ro",
           "--command=python3", RUNTIME, str(script), str(PLUGIN_DIR), server.abstract]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    assert pump(qapp, lambda: proc.poll() is not None, timeout=30)
    out, err = proc.communicate()
    if allowed:
        assert "STATE" in out, (out, err)
        assert pump(qapp, lambda: server.calls == ["mute:Gaming"])
    else:
        assert "STATE" not in out, (out, err)
        pump(qapp, lambda: False, timeout=0.3)
        assert server.calls == []
