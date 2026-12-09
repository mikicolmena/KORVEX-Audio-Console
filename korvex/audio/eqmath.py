"""Respuesta en frecuencia de los ecualizadores (para dibujar la curva y para
pasar del ecualizador simple al profesional sin que cambie el sonido).

Son las mismas fórmulas de los filtros bq_* de PipeWire (las del «Audio EQ
Cookbook», con el Q tal cual también en las estanterías). Comprobado midiendo
tonos a través del filtro real en PipeWire 1.6: coincide a 0,1 dB."""

import cmath, math
from typing import List, Sequence

from korvex.audio.filters import EQ_MAX_DB, PRO_FREQS, bands_for, clean_eq

SAMPLE_RATE = 48000.0


def _coeffs(label: str, freq: float, q: float, gain: float):
    a = 10 ** (gain / 40.0)
    w0 = 2 * math.pi * freq / SAMPLE_RATE
    cw, sw = math.cos(w0), math.sin(w0)
    alpha = sw / (2 * q)
    if label == "bq_peaking":
        return ((1 + alpha * a, -2 * cw, 1 - alpha * a),
                (1 + alpha / a, -2 * cw, 1 - alpha / a))
    k = 2 * math.sqrt(a) * alpha
    if label == "bq_lowshelf":
        return ((a * ((a + 1) - (a - 1) * cw + k), 2 * a * ((a - 1) - (a + 1) * cw),
                 a * ((a + 1) - (a - 1) * cw - k)),
                ((a + 1) + (a - 1) * cw + k, -2 * ((a - 1) + (a + 1) * cw),
                 (a + 1) + (a - 1) * cw - k))
    # bq_highshelf
    return ((a * ((a + 1) + (a - 1) * cw + k), -2 * a * ((a - 1) + (a + 1) * cw),
             a * ((a + 1) + (a - 1) * cw - k)),
            ((a + 1) - (a - 1) * cw + k, 2 * ((a - 1) - (a + 1) * cw),
             (a + 1) - (a - 1) * cw - k))


def band_db(label: str, freq: float, q: float, gain: float, f: float) -> float:
    """Ganancia (dB) de una banda a la frecuencia f."""
    if abs(gain) < 0.01: return 0.0
    (b0, b1, b2), (a0, a1, a2) = _coeffs(label, freq, q, gain)
    z = cmath.exp(-1j * 2 * math.pi * f / SAMPLE_RATE)
    h = (b0 + b1 * z + b2 * z * z) / (a0 + a1 * z + a2 * z * z)
    return 20 * math.log10(max(abs(h), 1e-9))


def response_db(eq: Sequence[float], freqs: Sequence[float]) -> List[float]:
    """Respuesta total (dB) del ecualizador (3 o 10 ganancias) en esas frecuencias.
    Los filtros van en serie: sus dB se suman."""
    bands = bands_for(list(eq))
    return [sum(band_db(lbl, fr, q, g, f) for (_n, lbl, fr, q), g in zip(bands, eq))
            for f in freqs]


def log_freqs(n: int = 160, lo: float = 20.0, hi: float = 20000.0) -> List[float]:
    return [lo * (hi / lo) ** (i / (n - 1)) for i in range(n)]


def simple_to_pro(eq) -> List[float]:
    """Las 10 bandas que suenan como esos graves/medios/agudos. Las bandas se
    solapan, así que se ajustan unas pasadas hasta que la curva coincide."""
    target = response_db(clean_eq(eq), PRO_FREQS)
    gains = list(target)
    for _ in range(12):
        got = response_db(gains, PRO_FREQS)
        gains = [max(-EQ_MAX_DB, min(EQ_MAX_DB, g + 0.7 * (t - r)))
                 for g, t, r in zip(gains, target, got)]
    return [float(round(g)) for g in gains]
