from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..core.models import Scene, new_id


@dataclass(frozen=True)
class SubtitleEntry:
    """Un fragmento de subtítulo con información de tiempo y estilo.

    Representa una pieza individual de texto de subtítulo asociada a una
    escena específica de un proyecto.
    """

    id: str
    project_id: str
    scene_id: str
    text: str
    start_time: float  # segundos
    end_time: float    # segundos
    order: int
    # Validación
    is_valid: bool = True
    validation_message: str | None = None
    # Estilo visual
    font_size: int = 24
    font_family: str = "Arial"
    text_color: str = "#FFFFFF"
    background_color: str = "#000000"
    alignment: str = "center"        # left, center, right
    vertical_position: str = "bottom"  # top, center, bottom
    margin_safety: int = 50          # píxeles desde el borde
    max_lines: int = 2


@dataclass(frozen=True)
class SubtitleStyle:
    """Configuración visual de subtítulos."""

    font_size: int = 24
    font_family: str = "Arial"
    text_color: str = "#FFFFFF"
    background_color: str = "#000000"
    alignment: str = "center"
    vertical_position: str = "bottom"
    margin_safety: int = 50
    max_lines: int = 2
    min_duration: float = 1.0
    max_duration: float = 7.0
    max_chars_per_line: int = 40


class SubtitleGenerator:
    """Genera subtítulos automáticamente a partir de la narración de una escena.

    Utiliza una lógica determinística y local sin llamadas externas ni APIs.
    """

    def __init__(self, style: SubtitleStyle | None = None) -> None:
        self.style = style or SubtitleStyle()

    def generate(
        self,
        scene: Scene,
        project_id: str,
        audio_duration: float | None = None,
    ) -> list[SubtitleEntry]:
        """Genera subtítulos a partir de la narración de una escena.

        Args:
            scene: Escena con la narración a convertir en subtítulos.
            project_id: Identificador del proyecto al que pertenece la escena.
            audio_duration: Duración real del archivo de audio en segundos,
                si está disponible. Si no se proporciona, se usa la duración
                de la escena o un valor estimado.

        Returns:
            Lista de entradas de subtítulo ordenadas por orden de aparición.
        """
        narration = scene.narration.strip()
        if not narration:
            return []

        # Segmentar en fragmentos legibles
        fragments = self._segment_text(narration)
        if not fragments:
            return []

        # Calcular duración total disponible
        total_duration = self._resolve_total_duration(
            scene, audio_duration
        )

        # Distribuir tiempo proporcionalmente a la longitud de cada fragmento
        entries = self._distribute_time(
            fragments, project_id, scene.id, total_duration
        )

        return entries

    def _segment_text(self, text: str) -> list[str]:
        """Divide el texto en fragmentos legibles respetando palabras completas.

        Divide primero por puntuación fuerte (puntos, signos de exclamación,
        interrogación) y luego por palabras, asegurando que ningún fragmento
        exceda el límite de caracteres por línea.
        """
        # Dividir por puntuación fuerte seguida de espacio
        raw_sentences = re.split(r'(?<=[.!?¿¡])\s+', text.strip())

        fragments: list[str] = []
        for sentence in raw_sentences:
            sentence = sentence.strip()
            if not sentence:
                continue

            # Si la oración cabe en un fragmento, usarla completa
            if len(sentence) <= self.style.max_chars_per_line:
                fragments.append(sentence)
            else:
                # Dividir por palabras respetando el límite de caracteres
                words = sentence.split()
                current_words: list[str] = []
                current_len = 0

                for word in words:
                    word_len = len(word)
                    if current_len + word_len + (1 if current_words else 0) <= self.style.max_chars_per_line:
                        current_words.append(word)
                        current_len += word_len + (1 if current_words else 0)
                    else:
                        if current_words:
                            fragments.append(' '.join(current_words))
                        current_words = [word]
                        current_len = word_len

                if current_words:
                    fragments.append(' '.join(current_words))

        # Evitar fragmentos de una sola palabra cuando sea posible
        # combinándolos con el fragmento siguiente
        result: list[str] = []
        i = 0
        while i < len(fragments):
            frag = fragments[i]
            words_in_frag = len(frag.split())
            if words_in_frag == 1 and i + 1 < len(fragments):
                # Combinar con el siguiente fragmento
                frag = frag + ' ' + fragments[i + 1]
                i += 2
            else:
                result.append(frag)
                i += 1

        return result

    def _resolve_total_duration(
        self,
        scene: Scene,
        audio_duration: float | None,
    ) -> float:
        """Resuelve la duración total disponible para los subtítulos.

        Prioridad:
        1. Duración real del audio si está disponible y es válida.
        2. Duración de la escena si es mayor que cero.
        3. Duración predeterminada.
        """
        if audio_duration is not None and audio_duration > 0:
            return audio_duration

        if scene.duration_seconds and scene.duration_seconds > 0:
            return scene.duration_seconds

        return self.style.min_duration * 3  # duración estimada mínima

    def _distribute_time(
        self,
        fragments: list[str],
        project_id: str,
        scene_id: str,
        total_duration: float,
    ) -> list[SubtitleEntry]:
        """Distribuye el tiempo total entre los fragmentos proporcionalmente
        a su longitud en caracteres.
        """
        if not fragments:
            return []

        total_chars = sum(len(f) for f in fragments)
        if total_chars == 0:
            return []

        entries: list[SubtitleEntry] = []
        current_time = 0.0

        for i, fragment in enumerate(fragments):
            # Calcular duración proporcional a la longitud del fragmento
            char_ratio = len(fragment) / total_chars
            fragment_duration = total_duration * char_ratio
            # Aplicar límites mínimo y máximo
            fragment_duration = max(
                self.style.min_duration,
                min(fragment_duration, self.style.max_duration),
            )

            start_time = current_time
            end_time = start_time + fragment_duration

            entry = SubtitleEntry(
                id=new_id("subtitle"),
                project_id=project_id,
                scene_id=scene_id,
                text=fragment,
                start_time=start_time,
                end_time=end_time,
                order=i,
                font_size=self.style.font_size,
                font_family=self.style.font_family,
                text_color=self.style.text_color,
                background_color=self.style.background_color,
                alignment=self.style.alignment,
                vertical_position=self.style.vertical_position,
                margin_safety=self.style.margin_safety,
                max_lines=self.style.max_lines,
            )
            entries.append(entry)
            current_time = end_time

        return entries

    def validate(
        self,
        entry: SubtitleEntry,
        audio_duration: float | None = None,
        scene_duration: float = 0.0,
    ) -> list[str]:
        """Valida una entrada de subtítulo individual.

        Devuelve una lista de mensajes de error. Lista vacía si es válida.
        """
        errors: list[str] = []

        if not entry.id:
            errors.append("El subtítulo no tiene identificador.")

        if not entry.text.strip():
            errors.append(f"Subtítulo {entry.order}: el texto no puede estar vacío.")

        if entry.start_time < 0:
            errors.append(
                f"Subtítulo {entry.order}: el tiempo inicial no puede ser negativo."
            )

        if entry.end_time <= entry.start_time:
            errors.append(
                f"Subtítulo {entry.order}: el tiempo final debe ser mayor "
                f"que el inicial."
            )

        # Validar contra duración de audio
        if audio_duration is not None and audio_duration > 0:
            if entry.end_time > audio_duration:
                errors.append(
                    f"Subtítulo {entry.order}: el tiempo final excede la "
                    f"duración del audio ({audio_duration:.1f}s)."
                )

        # Validar contra duración de escena
        if scene_duration > 0 and entry.end_time > scene_duration:
            errors.append(
                f"Subtítulo {entry.order}: el tiempo final excede la "
                f"duración de la escena ({scene_duration:.1f}s)."
            )

        return errors


class SubtitleValidator:
    """Validador de listas de subtítulos."""

    def __init__(self, generator: SubtitleGenerator | None = None) -> None:
        self.generator = generator or SubtitleGenerator()

    def validate(
        self,
        entries: list[SubtitleEntry],
        audio_duration: float | None = None,
        scene_duration: float = 0.0,
    ) -> list[str]:
        """Valida una lista de entradas de subtítulo.

        Devuelve una lista de mensajes de error. Lista vacía si es válida.
        """
        errors: list[str] = []

        if not entries:
            errors.append("No hay subtítulos para validar.")
            return errors

        # Verificar orden secuencial
        for i, entry in enumerate(entries):
            if entry.order != i:
                errors.append(
                    f"Subtítulo {entry.order}: el orden debe ser secuencial "
                    f"(esperado {i})."
                )

        # Verificar solapamientos
        sorted_entries = sorted(entries, key=lambda e: e.start_time)
        for i in range(len(sorted_entries) - 1):
            current = sorted_entries[i]
            next_entry = sorted_entries[i + 1]
            if current.end_time > next_entry.start_time:
                errors.append(
                    f"Subtítulos {current.order} y {next_entry.order}: "
                    f"los tiempos se solapan."
                )

        # Validar cada entrada individualmente
        for entry in entries:
            entry_errors = self.generator.validate(
                entry, audio_duration, scene_duration
            )
            errors.extend(entry_errors)

        return errors


def build_subtitle_entries(
    project_id: str,
    scene_id: str,
    narration: str,
    audio_duration: float | None = None,
    style: SubtitleStyle | None = None,
) -> list[SubtitleEntry]:
    """Función de conveniencia para generar subtítulos de una escena.

    Args:
        project_id: Identificador del proyecto.
        scene_id: Identificador de la escena.
        narration: Texto de narración a convertir en subtítulos.
        audio_duration: Duración del audio en segundos, si está disponible.
        style: Estilo visual de los subtítulos.

    Returns:
        Lista de entradas de subtítulo generadas.
    """
    scene = Scene(
        id=scene_id,
        order=0,
        title="",
        narration=narration,
        image_prompt="",
    )
    generator = SubtitleGenerator(style)
    return generator.generate(scene, project_id, audio_duration)


def text_to_subtitle_entries(
    text: str,
    project_id: str,
    scene_id: str,
    style: SubtitleStyle | None = None,
) -> list[SubtitleEntry]:
    """Convierte texto plano con saltos de línea en entradas de subtítulo."""
    generator = SubtitleGenerator(style)
    scene = Scene(
        id=scene_id,
        order=0,
        title="",
        narration=text,
        image_prompt="",
    )
    return generator.generate(scene, project_id)


def subtitle_entries_to_text(entries: list[SubtitleEntry]) -> str:
    """Convierte una lista de entradas de subtítulo en texto plano."""
    return "\n".join(e.text for e in entries)


def parse_subtitle_blocks(
    text: str,
    project_id: str,
    scene_id: str,
    style: SubtitleStyle | None = None,
) -> list[SubtitleEntry]:
    """Parse texto con bloques separados por líneas vacías en entradas de subtítulo."""
    blocks = [b.strip() for b in text.split("\n\n") if b.strip()]
    generator = SubtitleGenerator(style)
    scene = Scene(
        id=scene_id,
        order=0,
        title="",
        narration="\n".join(blocks),
        image_prompt="",
    )
    return generator.generate(scene, project_id)
