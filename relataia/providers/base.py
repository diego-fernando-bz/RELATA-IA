"""Contratos de proveedores intercambiables.

Las operaciones largas pueden lanzar ``OperationCancelled`` cuando el
``ExecutionContext`` recibe una cancelación y ``ProviderError`` (o una de sus
subclases) ante un fallo controlado. Los mensajes de esos errores deben ser
aptos para mostrarse al usuario y no deben contener credenciales.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from ..core.cancellation import ExecutionContext
from ..core.models import Project, Scene


class ScriptProvider(Protocol):
    """Genera o mejora guiones.

    Implementaciones futuras: Gemini, Groq u otros proveedores gratuitos.
    Los métodos aceptan un ``ExecutionContext`` opcional para notificar
    progreso y cancelación cooperativa.
    """

    provider_id: str
    display_name: str

    def generate_script(
        self,
        project: Project,
        *,
        context: ExecutionContext | None = None,
    ) -> list[Scene]: ...

    def improve_scene(
        self,
        scene: Scene,
        instruction: str,
        *,
        context: ExecutionContext | None = None,
    ) -> Scene: ...


class ImageProvider(Protocol):
    """Genera imágenes ilustrativas.

    Implementaciones futuras: Pollinations u otros proveedores gratuitos.
    """

    provider_id: str
    display_name: str

    def generate_image(
        self,
        scene: Scene,
        output_path: Path,
        *,
        context: ExecutionContext | None = None,
    ) -> Path: ...


class VoiceProvider(Protocol):
    """Genera voz narrativa.

    Implementaciones futuras: Edge TTS u otros proveedores gratuitos.
    """

    provider_id: str
    display_name: str

    def list_voices(self, language: str) -> list[str]: ...

    def synthesize(
        self,
        text: str,
        voice_id: str,
        output_path: Path,
        *,
        context: ExecutionContext | None = None,
    ) -> Path: ...


class VideoRenderer(Protocol):
    """Monta el video final.

    Implementaciones futuras: FFmpeg.
    """

    renderer_id: str
    display_name: str

    def render(
        self,
        project: Project,
        output_path: Path,
        *,
        context: ExecutionContext | None = None,
    ) -> Path: ...
