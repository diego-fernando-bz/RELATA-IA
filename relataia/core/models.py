from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4


def utc_now_iso() -> str:
    """Devuelve la hora actual en UTC con formato ISO-8601."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    """Genera un identificador local estable y legible."""
    return f"{prefix}_{uuid4().hex[:12]}"


@dataclass
class Scene:
    """Una escena del storyboard y su información asociada."""

    id: str
    order: int
    title: str
    narration: str
    image_prompt: str
    duration_seconds: float = 4.0
    image_path: str | None = None
    audio_path: str | None = None
    subtitles: str = ""
    transition: str = "Fundido"
    music_volume: float = 0.18

    def recalculate_duration_from_text(self, words_per_minute: int = 150) -> float:
        """Estima duración a partir de palabras narradas.

        Es solo una estimación de UI. En fases posteriores se reemplazará
        por la duración real del audio generado.
        """
        words = max(1, len(self.narration.split()))
        seconds = words / max(1, words_per_minute) * 60.0
        self.duration_seconds = round(max(1.5, seconds), 2)
        return self.duration_seconds


@dataclass
class Project:
    """Estado completo de un proyecto de video documental."""

    id: str
    name: str
    idea: str
    style: str = "Documental cinematográfico"
    duration_seconds: int = 45
    aspect_ratio: str = "9:16"
    language: str = "es"
    voice_id: str = "mock-narrator"
    scenes: list[Scene] = field(default_factory=list)
    status: str = "borrador"
    output_path: str = ""
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    @property
    def total_duration_seconds(self) -> float:
        if not self.scenes:
            return 0.0
        return round(sum(scene.duration_seconds for scene in self.scenes), 2)

    def touch(self) -> None:
        self.updated_at = utc_now_iso()
