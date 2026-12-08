"""Flujos de vibración de los mandos (DualSense en chiaki-ng, Steam...).

chiaki-ng abre dos salidas con el mismo nombre de app: el audio del juego y la
vibración háptica, dirigida al altavoz del mando. KORVEX no debe meter la
vibración en un canal: se oiría como un zumbido en los cascos."""
from types import SimpleNamespace as NS

import pytest

DS = "alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_Controller-00.HiFi__Speaker__sink"


def stream(index, sink, target="", mute=False):
    props = {"application.name": "chiaki-ng", "node.name": "chiaki-ng"}
    if target: props["target.object"] = target
    return NS(index=index, sink=sink, mute=mute, proplist=props, name="chiaki-ng")


class FakePulse:
    def __init__(self): self.calls = []
    def sink_input_move(self, idx, sink_idx): self.calls.append(("move", idx, sink_idx))
    def sink_input_mute(self, idx, mute): self.calls.append(("mute", idx, mute))


@pytest.fixture
def setup(worker):
    worker.pulse = FakePulse()
    sinks = {1: NS(index=1, name="korvex_ch_juegos"), 2: NS(index=2, name=DS)}
    return worker, sinks


def by_name(sinks): return {s.name: s for s in sinks.values()}


def test_haptics_stream_is_ignored(worker):
    assert worker._should_ignore_sink_input(stream(10, 1, DS))
    assert not worker._should_ignore_sink_input(stream(11, 1, "korvex_ch_system"))
    assert not worker._should_ignore_sink_input(stream(12, 1))


def test_haptics_on_channel_goes_back_to_controller(setup):
    w, sinks = setup
    w._guard_controller_streams([stream(10, 1, DS)], sinks, by_name(sinks), 100.0)
    assert w.pulse.calls == [("move", 10, 2)]


def test_haptics_on_controller_is_left_alone(setup):
    w, sinks = setup
    w._guard_controller_streams([stream(10, 2, DS), stream(11, 1, "korvex_ch_system")],
                                sinks, by_name(sinks), 100.0)
    assert w.pulse.calls == []


def test_haptics_muted_while_controller_missing_then_restored(setup):
    w, sinks = setup
    del sinks[2]
    w._guard_controller_streams([stream(10, 1, DS)], sinks, by_name(sinks), 100.0)
    assert w.pulse.calls == [("mute", 10, True)]
    # no se repite en el siguiente sondeo
    w._guard_controller_streams([stream(10, 1, DS, mute=True)], sinks, by_name(sinks), 101.0)
    assert len(w.pulse.calls) == 1
    # vuelve el mando y el flujo está ya en él: se le devuelve el sonido
    sinks[2] = NS(index=2, name=DS)
    w._guard_controller_streams([stream(10, 2, DS, mute=True)], sinks, by_name(sinks), 102.0)
    assert w.pulse.calls[-1] == ("mute", 10, False)
    assert w._muted_controller_streams == set()


def test_move_retries_are_limited(setup):
    w, sinks = setup
    for t in range(100):
        w._guard_controller_streams([stream(10, 1, DS)], sinks, by_name(sinks), float(t))
    assert sum(1 for c in w.pulse.calls if c[0] == "move") == 5
