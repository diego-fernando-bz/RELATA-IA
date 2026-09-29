from __future__ import annotations

import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..core.models import Project, Scene


@dataclass(frozen=True)
class VideoProfile:
    """Perfil de salida del vídeo.

    Define las características técnicas del vídeo a renderizar.
    """

    width: int = 1080
    height: int = 1920
    aspect_ratio: str = "9:16"
    orientation: str = "vertical"
    fps: float = 30.0

    def is_valid(self) -> bool:
        """Devuelve True si el perfil tiene dimensiones y FPS válidos."""
        return (
            self.width > 0
            and self.height > 0
            and self.fps > 0
            and self.aspect_ratio
            and self.orientation
        )


@dataclass(frozen=True)
class CompositionScene:
    """Una escena dentro de la composición del vídeo."""

    id: str
    order: int
    title: str
    narration: str
    image_path: str | None
    audio_path: str | None
    duration_seconds: float
    transition: str
    subtitles: str
    music_volume: float


@dataclass(frozen=True)
class Composition:
    """Composición del vídeo construida a partir de un Project.

    Contiene toda la información necesaria para montar el vídeo final
    sin duplicar datos que ya residen en SQLite.
    """

    project_id: str
    project_name: str
    profile: VideoProfile
    scenes: list[CompositionScene]
    total_duration_seconds: float
    status: str  # "pending", "ready", "error"
    error_message: str | None = None

    @property
    def scene_count(self) -> int:
        return len(self.scenes)

    @property
    def has_scenes(self) -> bool:
        return len(self.scenes) > 0


class CompositionError(Exception):
    """Error durante la construcción o validación de una composición."""

    def __init__(self, message: str, scene_id: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.scene_id = scene_id


class CompositionBuilder:
    """Construye una Composition a partir de un Project.

    Lee los datos existentes del proyecto y sus escenas, calcula
    duraciones (usando audio cuando está disponible) y no modifica
    los objetos originales.
    """

    DEFAULT_SCENE_DURATION_SECONDS = 4.0

    def __init__(self, default_scene_duration: float | None = None) -> None:
        self.default_scene_duration = (
            default_scene_duration if default_scene_duration is not None else self.DEFAULT_SCENE_DURATION_SECONDS
        )

    def build(self, project: Project, profile: VideoProfile | None = None) -> Composition:
        """Construye una Composition válida a partir de un Project.

        No modifica el objeto Project ni sus escenas.
        """
        if profile is None:
            profile = VideoProfile()

        if not profile.is_valid():
            raise CompositionError("Perfil de salida inválido.")

        project_id = project.id or ""
        if not project_id:
            raise CompositionError("El proyecto no tiene identificador válido.")

        scenes: list[CompositionScene] = []
        total_duration = 0.0

        # Ordenar escenas por su campo order (ya existente en el modelo)
        sorted_scenes = sorted(project.scenes, key=lambda s: s.order)

        for scene in sorted_scenes:
            duration = self._compute_scene_duration(scene, project)
            scenes.append(
                CompositionScene(
                    id=scene.id,
                    order=scene.order,
                    title=scene.title,
                    narration=scene.narration,
                    image_path=scene.image_path,
                    audio_path=scene.audio_path,
                    duration_seconds=duration,
                    transition=scene.transition,
                    subtitles=scene.subtitles,
                    music_volume=scene.music_volume,
                )
            )
            total_duration += duration

        return Composition(
            project_id=project_id,
            project_name=project.name,
            profile=profile,
            scenes=scenes,
            total_duration_seconds=round(total_duration, 2),
            status="ready",
            error_message=None,
        )

    def _compute_scene_duration(self, scene: Scene, project: Project) -> float:
        """Calcula la duración de una escena.

        Prioridad:
        1. Si hay un archivo de audio válido, usar su duración real.
        2. Si la escena tiene duración_seconds > 0, usarla.
        3. Calcular a partir del duration_seconds del proyecto dividido
           entre el número de escenas.
        4. Usar el valor predeterminado DEFAULT_SCENE_DURATION_SECONDS.
        """
        # 1. Intentar usar la duración del archivo de audio
        if scene.audio_path:
            audio_duration = self._get_audio_duration(Path(scene.audio_path))
            if audio_duration is not None and audio_duration > 0:
                return audio_duration

        # 2. Usar la duración de la escena si está definida
        if scene.duration_seconds and scene.duration_seconds > 0:
            return scene.duration_seconds

        # 3. Calcular a partir del duration_seconds del proyecto
        if project.duration_seconds and project.duration_seconds > 0:
            num_scenes = len(project.scenes) if project.scenes else 1
            if num_scenes > 0:
                return project.duration_seconds / num_scenes

        # 4. Valor predeterminado
        return self.default_scene_duration

    @staticmethod
    def _get_audio_duration(audio_path: Path) -> float | None:
        """Obtiene la duración de un archivo WAV sin cargarlo en memoria.

        Usa solo la cabecera del archivo para evitar leer todo el contenido.
        """
        try:
            with wave.open(str(audio_path), "rb") as wav:
                frames = wav.getnframes()
                rate = wav.getframerate()
                if frames > 0 and rate > 0:
                    return frames / rate
        except (wave.Error, OSError, ValueError):
            return None
        return None


class CompositionValidator:
    """Valida una Composition y devuelve lista de mensajes de error."""

    def __init__(self, builder: CompositionBuilder | None = None) -> None:
        self.builder = builder or CompositionBuilder()

    def validate(self, composition: Composition) -> list[str]:
        """Devuelve lista de mensajes de error. Lista vacía si es válida."""
        errors: list[str] = []

        if not composition.project_id:
            errors.append("El proyecto no tiene identificador válido.")

        if not composition.project_name:
            errors.append("El proyecto no tiene nombre válido.")

        if not composition.scenes:
            errors.append("La composición no tiene escenas.")
            return errors

        # Validar perfil
        if not composition.profile.is_valid():
            errors.append("El perfil de salida no es válido.")

        # Validar cada escena
        seen_orders: set[int] = set()
        for scene in composition.scenes:
            scene_errors = self._validate_scene(scene, composition.project_id)
            errors.extend(scene_errors)

            if scene.order in seen_orders:
                errors.append(f"Escena {scene.order} ({scene.title}): número de orden duplicado.")
            seen_orders.add(scene.order)

        return errors

    def _validate_scene(self, scene: CompositionScene, project_id: str) -> list[str]:
        errors: list[str] = []

        if not scene.id:
            errors.append(f"Escena {scene.order} no tiene identificador válido.")
            return errors  # No tiene sentido validar más si no hay ID

        if not scene.title:
            errors.append(f"Escena {scene.order} (id={scene.id}) no tiene título.")

        # Validar imagen
        if scene.image_path:
            image_path = Path(scene.image_path)
            if not image_path.is_file():
                errors.append(
                    f"Escena {scene.order} ({scene.title}): la imagen no existe ({image_path})."
                )
            else:
                try:
                    from PIL import Image

                    with Image.open(image_path) as img:
                        img.verify()
                except Exception:
                    errors.append(
                        f"Escena {scene.order} ({scene.title}): la imagen no es válida ({image_path})."
                    )

        # Validar audio
        if scene.audio_path:
            audio_path = Path(scene.audio_path)
            if not audio_path.is_file():
                errors.append(f"Escena {scene.order} ({scene.title}): el audio no existe ({audio_path}).")
            else:
                try:
                    duration = self.builder._get_audio_duration(audio_path)
                    if duration is None or duration <= 0:
                        errors.append(
                            f"Escena {scene.order} ({scene.title}): el audio no es válido ({audio_path})."
                        )
                except Exception:
                    errors.append(f"Escena {scene.order} ({scene.title}): el audio no se puede leer ({audio_path}).")

        # Validar duración
        if scene.duration_seconds <= 0:
            errors.append(f"Escena {scene.order} ({scene.title}): duración inválida ({scene.duration_seconds}).")

        return errors


def build_composition(project: Project, profile: VideoProfile | None = None) -> Composition:
    """Función de conveniencia para construir una composición."""
    builder = CompositionBuilder()
    return builder.build(project, profile)


def validate_composition(composition: Composition) -> list[str]:
    """Función de conveniencia para validar una composición."""
    validator = CompositionValidator()
    return validator.validate(composition)
