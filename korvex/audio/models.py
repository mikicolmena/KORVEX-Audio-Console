"""Estructuras de datos que el hilo de audio envía a la interfaz."""

from typing import Dict, List
from dataclasses import dataclass, field


@dataclass
class ChannelInfo:
    sink_name: str; name: str; sink_index: int
    volume: int = 100; mute: bool = False; peak: float = 0.0; is_system: bool = False
    route: str = "both"     # con segunda salida: "both", "main" o "second"
    eq: list = field(default_factory=lambda: [0.0, 0.0, 0.0])   # graves, medios, agudos (dB)
    eq_pro: list = field(default_factory=lambda: [0.0] * 10)    # 31 Hz … 16 kHz (dB)
    eq_mode: str = "simple"                                      # cuál suena: "simple" o "pro"
    eq_failed: bool = False   # el filtro falló varias veces: suena sin ecualizar
    eq_bypass: bool = False   # «Comparar»: EQ quitado un momento (no se guarda)
    night: bool = False       # modo noche: compresor + limitador

    def active_eq(self) -> list:
        return list(self.eq_pro) if self.eq_mode == "pro" else list(self.eq)

@dataclass
class ProcessInfo:
    """Una aplicación en la tabla. Si abre varios flujos de audio (los juegos
    suelen abrir 2-5), se agrupan aquí y `index` es el del flujo principal."""
    index: int; name: str; binary: str; icon_name: str
    current_channel_sink_name: str; volume: int = 100; mute: bool = False
    app_key: str = ""; icon_path: str = ""
    stream_count: int = 1; mixed_channels: bool = False
    icon_hints: tuple = ()   # otros nombres con los que buscar su icono (exe de Wine, app-id…)

@dataclass
class AppState:
    channels: Dict[str, ChannelInfo] = field(default_factory=dict)
    channel_order: List[str] = field(default_factory=list)   # orden elegido (System primero)
    volume_cap: int = 0                  # tope de volumen de seguridad (0 = sin tope)
    second_output: dict = field(default_factory=dict)   # ver AudioWorker._second_cfg
    main_delay_ms: int = 0
    delay_supported: bool = False        # retardo solo con PipeWire (pw-loopback)
    sources: List[Dict[str, str]] = field(default_factory=list)   # micros físicos
    mic: dict = field(default_factory=dict)          # ver AudioWorker._mic_cfg
    ducking: dict = field(default_factory=dict)      # ver AudioWorker._duck_cfg
    auto_assign: dict = field(default_factory=dict)  # ver AudioWorker._auto_assign_cfg
    fx_supported: bool = False                       # filtros (EQ/micro) disponibles
    pitch_supported: bool = False                    # plugin rubberband instalado
    noise_supported: bool = False                    # puerta de ruido (swh-plugins) instalada
    dynamics_supported: bool = False                 # compresores/limitador (swh-plugins)
    limiter: dict = field(default_factory=dict)      # {"enabled", "active", "failed"}
    processes: List[ProcessInfo] = field(default_factory=list)
    physical_sinks: List[Dict[str, str]] = field(default_factory=list)
    current_output_sink: str = ""        # salida que suena AHORA
    preferred_output_sink: str = ""      # la elegida por el usuario (puede no estar conectada)
    preferred_output_desc: str = ""
    system_channel_sink_name: str = ""
    assignments: Dict[str, str] = field(default_factory=dict)
