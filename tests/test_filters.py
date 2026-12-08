from korvex.audio.filters import EQ_MAX_DB, FilterProcess, clean_eq, eq_is_flat


def test_clean_eq():
    assert clean_eq([1, 2, 3]) == [1.0, 2.0, 3.0]
    assert clean_eq([99, -99, 0.04]) == [EQ_MAX_DB, -EQ_MAX_DB, 0.0]
    assert clean_eq(None) == [0.0, 0.0, 0.0]
    assert clean_eq(["x"]) == [0.0, 0.0, 0.0]
    assert clean_eq([1]) == [1.0, 0.0, 0.0]


def test_eq_is_flat():
    assert eq_is_flat([0, 0.01, -0.02])
    assert eq_is_flat([])
    assert not eq_is_flat([0, 1, 0])


def test_filter_conf_eq_only():
    fx = FilterProcess("musica_master", "korvex_ch_musica", True,
                       {"target.object": "korvex_master"}, 2, [3, 0, -2])
    conf = fx._conf()
    assert "bq_lowshelf" in conf and "bq_peaking" in conf and "bq_highshelf" in conf
    assert "rubberband" not in conf
    assert 'node.name = "korvex_fx_musica_master_in"' in conf
    assert "stream.capture.sink = true" in conf


def test_filter_conf_with_pitch_and_quotes():
    fx = FilterProcess("mic", 'fuente"rara', False, {"node.name": "korvex_mic"}, 1, [0, 0, 0], 3)
    conf = fx._conf()
    assert "rubberband-live-pitchshifter-mono" in conf
    assert '"fuenterara"' in conf                 # las comillas no rompen la config
    assert "[ MONO ]" in conf


def test_structure_changes_with_pitch():
    a = FilterProcess("mic", "src", False, {}, 1, [0, 0, 0], 0)
    b = FilterProcess("mic", "src", False, {}, 1, [5, 0, 0], 0)
    c = FilterProcess("mic", "src", False, {}, 1, [0, 0, 0], 2)
    assert a.structure() == b.structure()         # el EQ va en directo
    assert a.structure() != c.structure()         # activar el tono obliga a reiniciar


def test_filter_conf_with_noise_reduction():
    from korvex.audio.filters import GATE_OUTPUT_SELECT, noise_gate_threshold_db
    fx = FilterProcess("mic", "src", False, {"node.name": "korvex_mic"}, 1, [2, 0, 0], 0, noise=5)
    conf = fx._conf()
    assert "bq_highpass" in conf and "plugin = gate_1410" in conf
    assert '"Threshold (dB)" = -44.0' in conf and GATE_OUTPUT_SELECT in conf
    # orden: paso alto -> puerta -> ecualizador
    assert '{ output = "hp:Out" input = "gate:Input" }' in conf
    assert '{ output = "gate:Output" input = "low:In" }' in conf
    assert "noisegate" not in conf                 # la de PipeWire 1.6 no funciona
    assert noise_gate_threshold_db(1) == -60.0 and noise_gate_threshold_db(10) == -24.0
    assert noise_gate_threshold_db(99) == -24.0


def test_noise_toggle_needs_restart():
    off = FilterProcess("mic", "src", False, {}, 1, [0, 0, 0], 0, noise=0)
    on = FilterProcess("mic", "src", False, {}, 1, [0, 0, 0], 0, noise=3)
    on7 = FilterProcess("mic", "src", False, {}, 1, [0, 0, 0], 0, noise=7)
    assert off.structure() != on.structure()       # activar/quitar: reinicio
    assert on.structure() == on7.structure()       # cambiar intensidad: en directo
    assert off.set_params([0, 0, 0], 0, 5) is False
