"""Lógica del motor sin conexión de audio (con objetos de mentira)."""
import pytest


class Alive:
    connected = True
    def server_info(self): return object()


class Dead:
    connected = False
    def server_info(self): raise RuntimeError("desconectado")


@pytest.fixture
def polling(worker):
    calls = []
    worker._running = True
    worker._handle_pulse_disconnect = lambda: calls.append("reconnect")
    return worker, calls


@pytest.mark.parametrize("exc", [FileNotFoundError("/proc/1"), RuntimeError("CallError"),
                                 KeyError("x")])
def test_error_with_live_server_does_not_reconnect(polling, exc):
    w, calls = polling
    w.pulse = Alive()
    def boom(): raise exc
    w._collect_state = boom
    w._poll_loop()
    assert calls == []
    assert w._ops_lock.acquire(blocking=False)   # el cerrojo quedó libre
    w._ops_lock.release()


def test_error_with_dead_server_reconnects(polling):
    w, calls = polling
    w.pulse = Dead()
    def boom(): raise RuntimeError("x")
    w._collect_state = boom
    w._poll_loop()
    assert calls == ["reconnect"]


def test_stop_without_connection_stops_processes(worker):
    stopped = []
    class P:
        def __init__(self, n): self.n = n
        def stop(self): stopped.append(self.n)
    worker.pulse = None
    worker._links = {"main": P("link")}
    worker._fx = {"mic": P("fx")}
    worker.stop()
    assert sorted(stopped) == ["fx", "link"]


def test_effective_volume_with_ducking(worker):
    worker._channel_volumes = {"korvex_ch_music": 80, "korvex_ch_discord": 100}
    worker.config["ducking"] = {"enabled": True, "trigger": "korvex_ch_discord",
                                "targets": ["korvex_ch_music"], "level": 30}
    assert worker._effective_volume("korvex_ch_music") == 80
    worker._duck_factor = 0.5
    assert worker._effective_volume("korvex_ch_music") == 40
    assert worker._effective_volume("korvex_ch_discord") == 100


def test_channel_order_system_first(worker):
    worker.config["channels"] = [{"name": "System", "sink_name": "korvex_ch_system"},
                                 {"name": "B", "sink_name": "korvex_ch_b"},
                                 {"name": "A", "sink_name": "korvex_ch_a"}]
    order = worker._channel_order(["korvex_ch_a", "korvex_ch_z", "korvex_ch_system", "korvex_ch_b"])
    assert order == ["korvex_ch_system", "korvex_ch_b", "korvex_ch_a", "korvex_ch_z"]


SLOTS = ["set_volume(QString,int)", "toggle_mute(QString)", "set_app_volume(QString,int)",
         "toggle_app_mute(QString)", "move_app(QString,QString)", "add_channel(QString)",
         "remove_channel(QString)", "rename_channel(QString,QString)", "set_output_sink(QString)",
         "set_second_output(bool,QString)", "set_second_volume(int)",
         "set_output_delay(QString,int)", "set_channel_route(QString,QString)",
         "set_mic(PyQt_PyObject)", "set_channel_eq_settings(QString,PyQt_PyObject)",
         "set_ducking(PyQt_PyObject)", "set_volume_cap(int)", "reorder_channels(QVariantList)",
         "channel_action(QString,QString,int)", "set_meter_mode(QString)", "start()", "stop()",
         "toggle_mic_mute()", "set_auto_assign(PyQt_PyObject)", "set_eq_bypass(QString,bool)",
         "set_limiter(bool)", "global_action(QString)"]


@pytest.mark.parametrize("sig", SLOTS)
def test_slots_registered(worker, sig):
    """Los slots viven en mixins: tienen que seguir registrados en Qt para que
    las llamadas desde la interfaz se ejecuten en el hilo de audio."""
    assert worker.metaObject().indexOfSlot(sig) >= 0, sig


def test_slots_run_in_worker_thread(qapp, tmp_path):
    import threading, time
    from PyQt6.QtCore import QObject, QThread, pyqtSignal
    from korvex.audio.worker import AudioWorker
    seen = []

    class W(AudioWorker):
        def _try_lock(self, timeout=2.0):
            seen.append(threading.current_thread() is not threading.main_thread())
            return False

    class S(QObject):
        sig = pyqtSignal(str, int)

    th = QThread()
    w = W(str(tmp_path / "cfg"))
    w.moveToThread(th); th.start()
    s = S(); s.sig.connect(w.set_volume); s.sig.emit("x", 1)
    t = time.time()
    while not seen and time.time() - t < 3:
        qapp.processEvents(); time.sleep(0.01)
    th.quit(); th.wait()
    assert seen == [True]
