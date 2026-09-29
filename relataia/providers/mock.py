from __future__ import annotations

import math
import os
import struct
import tempfile
import time
import wave
from dataclasses import replace
from pathlib import Path

from PIL import Image, ImageDraw

from ..core.cancellation import ExecutionContext, OperationCancelled
from ..core.mock_data import mock_scenes
from ..core.models import Project, Scene
from .errors import ProviderConfigurationError, ProviderError

MOCK_VOICES = [
    "mock-narrator",
    "mock-male",
    "mock-female",
    "mock-neutral",
    "mock-storyteller",
]


class _MockProvider:
    provider_id = "mock"
    display_name = "Simulado"

    def __init__(self, *, steps: int = 6, delay_seconds: float = 0.02) -> None:
        self.steps = max(1, int(steps))
        self.delay_seconds = max(0.0, float(delay_seconds))

    def _simulate(self, context: ExecutionContext | None, stage: str) -> None:
        active = context or ExecutionContext()
        for step in range(1, self.steps + 1):
            active.check_cancelled()
            active.report_progress(step / self.steps, f"{stage} {step}/{self.steps}")
            if self.delay_seconds:
                time.sleep(self.delay_seconds)
        active.check_cancelled()


class MockScriptProvider(_MockProvider):
    """Proveedor de guiones simulado y cooperativo."""

    def generate_script(
        self,
        project: Project,
        *,
        context: ExecutionContext | None = None,
    ) -> list[Scene]:
        self._simulate(context, "Generando escenas")
        return mock_scenes(project)

    def improve_scene(
        self,
        scene: Scene,
        instruction: str,
        *,
        context: ExecutionContext | None = None,
    ) -> Scene:
        self._simulate(context, "Mejorando escena")
        detail = instruction.strip()
        narration = scene.narration
        if detail:
            narration = f"{narration} {detail}".strip()
        return replace(
            scene,
            narration=narration,
            subtitles=scene.subtitles or narration,
        )


class MockImageProvider(_MockProvider):
    """Proveedor simulado que crea imágenes locales válidas, no IA real.

    No realiza red ni usa credenciales. Marca claramente ``MOCK``. Para una
    ruta de imagen soportada escribe una imagen atómicamente; no modifica
    ``scene``. Se conserva compatibilidad con llamadas que no piden una imagen
    histórica (p. ej. `.bin`) devolviendo la ruta sin crear archivo.
    """

    def generate_image(
        self,
        scene: Scene,
        output_path: Path,
        *,
        context: ExecutionContext | None = None,
    ) -> Path:
        self._simulate(context, f"Generando imagen {scene.order:02d}")
        output_path = Path(output_path)
        if output_path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
            _write_mock_image(scene, output_path, context)
        return output_path


class MockVoiceProvider(_MockProvider):
    """Voz Mock que genera un WAV técnico local; no es voz humana ni TTS real."""

    def list_voices(self, language: str) -> list[str]:
        return list(MOCK_VOICES)

    def synthesize(
        self,
        text: str,
        voice_id: str,
        output_path: Path,
        *,
        context: ExecutionContext | None = None,
    ) -> Path:
        active = context or ExecutionContext()
        active.check_cancelled()

        if not isinstance(text, str) or not text.strip():
            raise ProviderConfigurationError(
                "El texto narrativo no puede estar vacío.",
                technical_detail="empty_text",
            )
        if not isinstance(voice_id, str) or not voice_id.strip():
            raise ProviderConfigurationError(
                "La voz Mock no puede estar vacía.",
                technical_detail="empty_voice_id",
            )

        output_path = Path(output_path)
        active.check_cancelled()
        self._simulate(context, f"Preparando voz Mock · {voice_id.strip()}")
        active.check_cancelled()

        # Compatibilidad histórica para llamadas que no piden WAV. El contrato
        # actual usa output_path; no se inventa otra ruta. RelataIA usará .wav.
        if output_path.suffix.lower() != ".wav":
            return output_path

        _write_mock_wav(output_path, active)
        active.check_cancelled()
        return output_path


class MockVideoRenderer(_MockProvider):
    """Renderizador simulado; no crea vídeo real."""

    renderer_id = "mock"

    def render(
        self,
        project: Project,
        output_path: Path,
        *,
        context: ExecutionContext | None = None,
    ) -> Path:
        self._simulate(context, "Montando vídeo simulado")
        return output_path


def _write_mock_image(
    scene: Scene,
    output_path: Path,
    context: ExecutionContext | None,
) -> None:
    """Crea una imagen de demostración con Pillow sin red ni IA real."""

    active = context or ExecutionContext()
    active.check_cancelled()

    suffix = output_path.suffix.lower()
    image_format = {
        ".png": "PNG",
        ".jpg": "JPEG",
        ".jpeg": "JPEG",
        ".webp": "WEBP",
    }[suffix]

    width, height = 720, 1280
    image = Image.new("RGB", (width, height), "#101827")
    draw = ImageDraw.Draw(image)
    for y in range(height):
        ratio = y / max(1, height - 1)
        draw.line(
            [(0, y), (width, y)],
            fill=(8 + int(4 * ratio), 14 + int(12 * ratio), 28 + int(30 * ratio)),
        )
    accent = (0, 229, 255)
    muted = (154, 169, 188)
    draw.rectangle((24, 24, width - 24, height - 24), outline=(34, 50, 74), width=2)
    draw.ellipse((width // 2 - 80, 160, width // 2 + 80, 320), outline=accent, width=4)
    draw.polygon(
        [
            (width // 2 - 26, 238),
            (width // 2 + 42, 280),
            (width // 2 - 26, 322),
        ],
        fill=accent,
    )
    draw.text((44, 58), f"MOCK · SCENE {scene.order:02d}", fill=accent)
    draw.text((44, 92), "NOT AI-GENERATED", fill=muted)
    title = scene.title.strip() or "Escena sin título"
    draw.text((44, height - 150), title[:80], fill=(220, 226, 235))
    draw.text((44, height - 108), "MOCK IMAGE", fill=muted)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path: Path | None = None
    try:
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{output_path.name}.",
            suffix=".tmp",
            dir=str(output_path.parent),
        )
        os.close(fd)
        temp_path = Path(temp_name)
        image.save(temp_path, format=image_format)
        if not temp_path.is_file() or temp_path.stat().st_size <= 0:
            raise OSError("temporary mock image is empty")
        active.check_cancelled()
        os.replace(temp_path, output_path)
        temp_path = None
        with Image.open(output_path) as saved:
            saved.verify()
        with Image.open(output_path) as saved:
            saved.load()
    finally:
        image.close()
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass


def _write_mock_wav(output_path: Path, context: ExecutionContext) -> None:
    """Crea un WAV mono PCM16 reproducible; no voz humana ni TTS real."""

    sample_rate = 8000
    duration_seconds = 0.75
    amplitude = 0.2
    sample_count = int(sample_rate * duration_seconds)
    frames = bytearray(sample_count * 2)

    try:
        for index in range(sample_count):
            if index % 64 == 0:
                context.check_cancelled()
            # Dos tonos cortos: señal técnica claramente no narrativa.
            frequency = 440.0 if index < sample_count // 2 else 660.0
            value = int(
                32767
                * amplitude
                * math.sin(2.0 * math.pi * frequency * index / sample_rate)
            )
            struct.pack_into("<h", frames, index * 2, max(-32768, min(32767, value)))

        context.check_cancelled()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        context.check_cancelled()

        temp_path: Path | None = None
        replaced = False
        try:
            fd, temp_name = tempfile.mkstemp(
                prefix=f".{output_path.name}.",
                suffix=".tmp",
                dir=str(output_path.parent),
            )
            os.close(fd)
            temp_path = Path(temp_name)

            with wave.open(str(temp_path), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(sample_rate)
                wav.writeframes(frames)

            with wave.open(str(temp_path), "rb") as wav:
                if (
                    wav.getnchannels() != 1
                    or wav.getsampwidth() != 2
                    or wav.getframerate() != sample_rate
                    or wav.getnframes() != sample_count
                    or not wav.readframes(sample_count)
                ):
                    raise wave.Error("WAV inválido")

            if not temp_path.is_file() or temp_path.stat().st_size <= 44:
                raise OSError("WAV temporal vacío")

            context.check_cancelled()
            os.replace(temp_path, output_path)
            temp_path = None
            replaced = True

            # Cancelación después de escribir: no se informa éxito ni se deja
            # un archivo nuevo incompleto. (No hay imagen/asociación que usar.)
            context.check_cancelled()
        except OperationCancelled:
            if replaced and output_path.is_file():
                try:
                    output_path.unlink(missing_ok=True)
                except OSError:
                    pass
            raise
        finally:
            if temp_path is not None:
                try:
                    temp_path.unlink(missing_ok=True)
                except OSError:
                    pass
    except OperationCancelled:
        raise
    except (OSError, ValueError, wave.Error, struct.error) as exc:
        raise ProviderError(
            "No se pudo crear el archivo WAV Mock. No se informó éxito.",
            technical_detail=type(exc).__name__,
        ) from None
