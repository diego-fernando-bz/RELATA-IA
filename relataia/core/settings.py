from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class AppSettings:
    """Configuración de aplicación persistida por ``SettingsStore``."""

    appearance_mode: str = "Dark"
    language: str = "es"
    default_style: str = "Documental cinematográfico"
    default_aspect_ratio: str = "9:16"
    default_duration_seconds: int = 45
    script_provider: str = "Simulado"
    image_provider: str = "Simulado"
    voice_provider: str = "Simulado"
    video_renderer: str = "Simulado"
    ffmpeg_path: str = "ffmpeg"
    output_dir: str = str(Path.home() / "Videos" / "RelataIA")
    voice_id: str = "mock-narrator"
    subtitles_enabled: bool = True
    music_enabled: bool = True
    music_volume: float = 0.18
