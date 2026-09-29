from __future__ import annotations

import json
import math
import os
import shutil
import tempfile
from dataclasses import asdict, fields
from pathlib import Path

from .settings import AppSettings

CORRUPT_FILENAME = "settings.corrupt.json"
SUPPORTED_APPEARANCE_MODES = ("Dark", "Light", "System")
SUPPORTED_LANGUAGES = ("es", "en", "pt", "fr", "de", "it")
SUPPORTED_ASPECT_RATIOS = ("9:16", "16:9", "1:1", "4:5")
MIN_DURATION_SECONDS = 5
MAX_DURATION_SECONDS = 3600
MIN_MUSIC_VOLUME = 0.0
MAX_MUSIC_VOLUME = 1.0

_TEXT_FIELDS = {
    "default_style",
    "script_provider",
    "image_provider",
    "voice_provider",
    "video_renderer",
    "ffmpeg_path",
    "output_dir",
    "voice_id",
}


class SettingsStoreError(RuntimeError):
    """Error legible al cargar o guardar preferencias."""


def default_settings() -> AppSettings:
    """Devuelve una configuración nueva con los valores predeterminados."""

    return AppSettings()


def settings_to_dict(settings: AppSettings) -> dict[str, object]:
    """Serializa los 15 campos de ``AppSettings`` a tipos JSON."""

    return asdict(settings)


def _valid_text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or "\x00" in text:
        return None
    return text


def _valid_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    return number


def _validate_field(name: str, value: object, current: object) -> tuple[bool, object]:
    """Valida un campo. Devuelve ``(es_valido, valor_normalizado)``."""

    if name == "appearance_mode":
        if isinstance(value, str):
            for mode in SUPPORTED_APPEARANCE_MODES:
                if value.strip().lower() == mode.lower():
                    return True, mode
        return False, current

    if name == "language":
        if isinstance(value, str):
            language = value.strip().lower()
            if language in SUPPORTED_LANGUAGES:
                return True, language
        return False, current

    if name == "default_aspect_ratio":
        if isinstance(value, str):
            ratio = value.strip()
            if ratio in SUPPORTED_ASPECT_RATIOS:
                return True, ratio
        return False, current

    if name == "default_duration_seconds":
        number = _valid_number(value)
        if number is None or not number.is_integer():
            return False, current
        duration = int(number)
        if MIN_DURATION_SECONDS <= duration <= MAX_DURATION_SECONDS:
            return True, duration
        return False, current

    if name == "music_volume":
        number = _valid_number(value)
        if number is None or not MIN_MUSIC_VOLUME <= number <= MAX_MUSIC_VOLUME:
            return False, current
        return True, number

    if name in {"subtitles_enabled", "music_enabled"}:
        return (True, value) if type(value) is bool else (False, current)

    if name in _TEXT_FIELDS:
        text = _valid_text(value)
        return (True, text) if text is not None else (False, current)

    return False, current


class SettingsStore:
    """Persistencia local de ``AppSettings`` en un archivo JSON.

    - ``load()`` nunca lanza excepciones por datos corruptos: devuelve los
      valores predeterminados y registra avisos en ``warnings``.
    - ``save()`` escribe de forma atómica y lanza ``SettingsStoreError`` si no
      puede guardar.
    - ``reset()`` solo devuelve una configuración nueva; no escribe en disco.
      La persistencia ocurre cuando el usuario pulsa Guardar.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.warnings: list[str] = []
        self.last_backup_path: Path | None = None

    @property
    def corrupt_backup_path(self) -> Path:
        return self.path.with_name(CORRUPT_FILENAME)

    def load(self) -> AppSettings:
        """Carga las preferencias y aplica valores predeterminados por campo."""

        self.warnings = []
        self.last_backup_path = None

        if not self.path.exists():
            return default_settings()

        try:
            text = self.path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            self._backup_corrupt()
            self.warnings.append(
                f"No se pudo leer {self.path.name} ({exc.__class__.__name__}); "
                "se usan valores predeterminados."
            )
            return default_settings()

        text = text.lstrip("\ufeff")
        try:
            data = json.loads(text)
        except (ValueError, TypeError):
            self._backup_corrupt()
            self.warnings.append(
                f"{self.path.name} no contiene JSON válido; "
                "se usan valores predeterminados y se conserva una copia de recuperación."
            )
            return default_settings()

        if not isinstance(data, dict):
            self._backup_corrupt()
            self.warnings.append(
                f"{self.path.name} debe contener un objeto JSON; "
                "se usan valores predeterminados y se conserva una copia de recuperación."
            )
            return default_settings()

        return self._settings_from_mapping(data)

    def save(self, settings: AppSettings) -> Path:
        """Guarda todas las preferencias con reemplazo atómico."""

        try:
            payload = json.dumps(settings_to_dict(settings), ensure_ascii=False, indent=2)
        except (TypeError, ValueError) as exc:
            raise SettingsStoreError(
                f"La configuración contiene valores no serializables: {exc}"
            ) from exc

        temp_path: Path | None = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, temp_name = tempfile.mkstemp(
                prefix="settings.",
                suffix=".tmp",
                dir=str(self.path.parent),
            )
            temp_path = Path(temp_name)
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                    handle.write(payload + "\n")
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temp_path, self.path)
            except BaseException:
                self._remove_temp(temp_path)
                raise
        except OSError as exc:
            self._remove_temp(temp_path)
            raise SettingsStoreError(
                f"No se pudo guardar la configuración en {self.path}: {exc}"
            ) from exc

        self.warnings = []
        return self.path

    def reset(self) -> AppSettings:
        """Devuelve valores predeterminados sin tocar el archivo persistido."""

        self.warnings = []
        return default_settings()

    def _settings_from_mapping(self, data: dict) -> AppSettings:
        result = default_settings()
        for field in fields(AppSettings):
            name = field.name
            if name not in data:
                self.warnings.append(
                    f"Falta el campo '{name}'; se usa su valor predeterminado."
                )
                continue
            valid, value = _validate_field(name, data[name], getattr(result, name))
            if not valid:
                self.warnings.append(
                    f"El campo '{name}' no es válido; se usa su valor predeterminado."
                )
                continue
            setattr(result, name, value)
        # Las claves desconocidas del JSON se ignoran.
        return result

    def _backup_corrupt(self) -> Path | None:
        backup = self.corrupt_backup_path
        if backup.exists():
            return None
        if not self.path.is_file():
            return None
        try:
            shutil.copy2(self.path, backup)
        except OSError:
            return None
        self.last_backup_path = backup
        return backup

    @staticmethod
    def _remove_temp(temp_path: Path | None) -> None:
        if temp_path is None:
            return
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
