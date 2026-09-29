from __future__ import annotations

import json
import math
from typing import Any

from ..core.models import Scene, new_id
from .errors import ProviderError

KNOWN_TRANSITIONS = [
    "Fundido",
    "Corte",
    "Deslizar",
    "Zoom",
    "Desenfoque",
]

MAX_SCENES = 30
MAX_TITLE_CHARS = 120
MAX_NARRATION_CHARS = 4000
MAX_IMAGE_PROMPT_CHARS = 2000
MAX_SUBTITLES_CHARS = 1000
MIN_SCENE_SECONDS = 0.5
MAX_SCENE_SECONDS = 120.0

GENERATED_SCENE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "scenes": {
            "type": "array",
            "minItems": 1,
            "maxItems": MAX_SCENES,
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "maxLength": MAX_TITLE_CHARS},
                    "narration": {"type": "string", "maxLength": MAX_NARRATION_CHARS},
                    "image_prompt": {
                        "type": "string",
                        "maxLength": MAX_IMAGE_PROMPT_CHARS,
                    },
                    "duration_seconds": {
                        "type": "number",
                        "minimum": MIN_SCENE_SECONDS,
                        "maximum": MAX_SCENE_SECONDS,
                    },
                    "subtitles": {
                        "type": "string",
                        "maxLength": MAX_SUBTITLES_CHARS,
                    },
                    "transition": {
                        "type": "string",
                        "enum": KNOWN_TRANSITIONS,
                    },
                    "music_volume": {
                        "type": "number",
                        "minimum": 0.0,
                        "maximum": 1.0,
                    },
                },
                "required": [
                    "title",
                    "narration",
                    "image_prompt",
                    "duration_seconds",
                    "subtitles",
                    "transition",
                    "music_volume",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["scenes"],
    "additionalProperties": False,
}

_REQUIRED_KEYS = {
    "title",
    "narration",
    "image_prompt",
    "duration_seconds",
    "subtitles",
    "transition",
    "music_volume",
}


def parse_generated_scenes(
    output_text: str,
    *,
    provider_name: str = "Proveedor",
) -> list[Scene]:
    """Valida salida estructurada no confiable y construye ``Scene`` completas."""

    try:
        payload = json.loads(
            output_text,
            parse_constant=_reject_json_constant,
            object_pairs_hook=_reject_duplicate_keys,
        )
    except (json.JSONDecodeError, ValueError, TypeError):
        raise ProviderError(
            f"{provider_name} devolvió JSON inválido. No se guardaron cambios.",
            technical_detail="invalid_json",
        ) from None

    if not isinstance(payload, dict) or set(payload.keys()) != {"scenes"}:
        raise ProviderError(
            f"{provider_name} devolvió una estructura incompatible. No se guardaron cambios.",
            technical_detail="invalid_root",
        )

    raw_scenes = payload["scenes"]
    if not isinstance(raw_scenes, list) or not raw_scenes:
        raise ProviderError(
            f"{provider_name} devolvió una lista de escenas vacía. No se guardaron cambios.",
            technical_detail="empty_scenes",
        )
    if len(raw_scenes) > MAX_SCENES:
        raise ProviderError(
            f"{provider_name} devolvió demasiadas escenas. No se guardaron cambios.",
            technical_detail="too_many_scenes",
        )

    scenes: list[Scene] = []
    for index, raw in enumerate(raw_scenes, start=1):
        if not isinstance(raw, dict):
            _invalid_scene(provider_name, index, "scene_not_object")
        keys = set(raw.keys())
        if keys != _REQUIRED_KEYS:
            _invalid_scene(provider_name, index, "scene_keys")

        title = _required_text(provider_name, raw, "title", index, MAX_TITLE_CHARS)
        narration = _required_text(
            provider_name, raw, "narration", index, MAX_NARRATION_CHARS
        )
        image_prompt = _required_text(
            provider_name, raw, "image_prompt", index, MAX_IMAGE_PROMPT_CHARS
        )
        subtitles = _required_text(
            provider_name, raw, "subtitles", index, MAX_SUBTITLES_CHARS
        )

        duration = _finite_number(provider_name, raw, "duration_seconds", index)
        if duration < MIN_SCENE_SECONDS or duration > MAX_SCENE_SECONDS:
            _invalid_scene(provider_name, index, "duration_seconds")

        music_volume = _finite_number(provider_name, raw, "music_volume", index)
        if music_volume < 0.0 or music_volume > 1.0:
            _invalid_scene(provider_name, index, "music_volume")

        transition_value = raw["transition"]
        if (
            not isinstance(transition_value, str)
            or transition_value not in KNOWN_TRANSITIONS
        ):
            _invalid_scene(provider_name, index, "transition")

        scenes.append(
            Scene(
                id=new_id("scene"),
                order=index,
                title=title,
                narration=narration,
                image_prompt=image_prompt,
                duration_seconds=duration,
                image_path=None,
                audio_path=None,
                subtitles=subtitles,
                transition=transition_value,
                music_volume=music_volume,
            )
        )

    return scenes


def _invalid_scene(provider_name: str, index: int, detail: str) -> None:
    raise ProviderError(
        f"{provider_name} devolvió una escena incompleta o incompatible "
        f"(escena {index}). No se guardaron cambios.",
        technical_detail=f"scene_{index}_{detail}",
    )


def _required_text(
    provider_name: str,
    raw: dict[str, Any],
    key: str,
    index: int,
    max_chars: int,
) -> str:
    value = raw.get(key)
    if not isinstance(value, str):
        _invalid_scene(provider_name, index, key)
    text = value.strip()
    if not text:
        _invalid_scene(provider_name, index, key)
    if len(text) > max_chars:
        _invalid_scene(provider_name, index, f"{key}_too_long")
    return text


def _finite_number(
    provider_name: str, raw: dict[str, Any], key: str, index: int
) -> float:
    value = raw.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _invalid_scene(provider_name, index, key)
    number = float(value)
    if not math.isfinite(number):
        _invalid_scene(provider_name, index, key)
    return number


def _reject_json_constant(value: str) -> Any:
    raise ValueError(f"Constante JSON no válida: {value}")


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Clave JSON duplicada: {key}")
        result[key] = value
    return result
