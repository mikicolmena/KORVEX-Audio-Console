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


def test_pro_eq_has_ten_bands():
    from korvex.audio.filters import PRO_FREQS, active_eq, normalize_eq
    eq = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    fx = FilterProcess("musica_master", "korvex_ch_musica", True,
                       {"target.object": "korvex_master"}, 2, eq)
    conf = fx._conf()
    # estéreo: una cadena para cada lado
    assert conf.count("bq_peaking") == 20 and "bq_lowshelf" not in conf
    assert '"Freq" = 31.0' in conf and '"Freq" = 16000.0' in conf
    assert '{ output = "b31_l:Out" input = "b63_l:In" }' in conf
    assert '{ output = "b31_r:Out" input = "b63_r:In" }' in conf
    assert 'inputs = [ "b31_l:In" "b31_r:In" ]' in conf
    assert len(PRO_FREQS) == 10 and normalize_eq(eq) == [float(g) for g in eq]
    # cambiar de modo (3 <-> 10 bandas) obliga a reiniciar el filtro
    simple = FilterProcess("musica_master", "korvex_ch_musica", True,
                           {"target.object": "korvex_master"}, 2, [1, 0, 0])
    assert fx.structure() != simple.structure()
    assert simple.set_params(eq, 0) is False
    assert active_eq("pro", [1, 2, 3], eq) == normalize_eq(eq)
    assert active_eq("simple", [1, 2, 3], eq) == [1.0, 2.0, 3.0]
    assert active_eq("raro", [1, 2, 3], eq) == [1.0, 2.0, 3.0]


def test_pro_eq_with_mic_chain():
    fx = FilterProcess("mic", "src", False, {"node.name": "korvex_mic"}, 1, [0] * 10, 3, noise=5)
    conf = fx._conf()
    assert '{ output = "gate:Output" input = "b31:In" }' in conf
    assert '{ output = "b16000:Out" input = "pitch:Input" }' in conf


def test_eq_math():
    from korvex.audio.eqmath import response_db, simple_to_pro
    from korvex.audio.filters import PRO_FREQS
    flat = response_db([0, 0, 0], [20, 1000, 20000])
    assert all(abs(v) < 1e-6 for v in flat)
    assert abs(response_db([6, 0, 0], [30])[0] - 6) < 0.5      # estantería de graves
    pro = [0] * 10; pro[5] = 6
    assert abs(response_db(pro, [1000])[0] - 6) < 0.01        # campana en 1 kHz
    for eq in ([6, 0, 0], [5, -2, 3], [-3, 2, 5]):
        conv = simple_to_pro(eq)
        # suena igual (dentro de 1 dB) en las 10 bandas
        assert all(abs(a - b) < 1.0 for a, b in
                   zip(response_db(eq, PRO_FREQS), response_db(conv, PRO_FREQS)))
    assert simple_to_pro([0, 0, 0]) == [0.0] * 10


def test_night_mode_and_limiter_are_stereo_linked():
    fx = FilterProcess("musica_master", "korvex_ch_musica", True,
                       {"target.object": "korvex_master"}, 2, [0, 0, 0], comp="night", limiter=True)
    conf = fx._conf()
    assert conf.count("plugin = sc4_1882") == 1 and "sc4m" not in conf   # un solo compresor
    assert '{ output = "high_l:Out" input = "comp:Left input" }' in conf
    assert '{ output = "high_r:Out" input = "comp:Right input" }' in conf
    assert '{ output = "comp:Right output" input = "limit:Input 2" }' in conf
    assert 'outputs = [ "limit:Output 1" "limit:Output 2" ]' in conf
    plain = FilterProcess("musica_master", "korvex_ch_musica", True,
                          {"target.object": "korvex_master"}, 2, [0, 0, 0])
    assert fx.structure() != plain.structure()      # activar el modo noche reinicia


def test_voice_compressor_is_mono_after_eq():
    fx = FilterProcess("mic", "src", False, {"node.name": "korvex_mic"}, 1, [2, 0, 0],
                       0, noise=5, comp="voice")
    conf = fx._conf()
    assert "plugin = sc4m_1916" in conf
    assert '{ output = "high:Out" input = "comp:Input" }' in conf
    assert 'outputs = [ "comp:Output" ]' in conf


def test_output_filter_limiter_and_delay_without_eq():
    fx = FilterProcess("out_main", "korvex_master", True, {"target.object": "alsa_out"}, 2,
                       None, limiter=True, delay_ms=200)
    conf = fx._conf()
    assert "bq_" not in conf and fx.eq == []
    assert '{ output = "limit:Output 1" input = "delay_l:In" }' in conf
    assert '"Delay (s)" = 0.2' in conf and '"max-delay" = 1.0' in conf
    assert fx.set_params(None, 0) is True           # nada que cambiar en directo
    longer = FilterProcess("out_main", "korvex_master", True, {"target.object": "alsa_out"}, 2,
                           None, limiter=True, delay_ms=300)
    assert fx.structure() != longer.structure()


def test_empty_graph_is_a_plain_copy():
    fx = FilterProcess("x", "a", True, {}, 2, None)
    conf = fx._conf()
    assert "label = copy" in conf and 'inputs = [ "copy_l:In" "copy_r:In" ]' in conf
