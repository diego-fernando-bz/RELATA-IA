from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum
from typing import Callable

from ..core.settings import AppSettings
from ..security import CredentialStore
from .errors import (
    ProviderConfigurationError,
    ProviderNotFoundError,
    ProviderUnavailableError,
)
from .gemini_image import GeminiImageProvider
from .gemini_script import GeminiScriptProvider
from .groq_script import GroqScriptProvider
from .mock import (
    MockImageProvider,
    MockScriptProvider,
    MockVideoRenderer,
    MockVoiceProvider,
)

logger = logging.getLogger(__name__)


class ProviderKind(str, Enum):
    SCRIPT = "script"
    IMAGE = "image"
    VOICE = "voice"
    VIDEO = "video"


@dataclass(frozen=True)
class ProviderDescriptor:
    kind: ProviderKind
    provider_id: str
    display_name: str


@dataclass
class _Entry:
    descriptor: ProviderDescriptor
    factory: Callable[[], object]
    availability: Callable[[], bool] | None = None


def _normalize_kind(kind: ProviderKind | str) -> ProviderKind:
    if isinstance(kind, ProviderKind):
        return kind
    try:
        return ProviderKind(str(kind).strip().lower())
    except ValueError:
        raise ProviderNotFoundError(
            "El tipo de proveedor no está soportado."
        ) from None


class ProviderRegistry:
    """Registro centralizado de fábricas de proveedores."""

    def __init__(self) -> None:
        self._entries: dict[tuple[ProviderKind, str], _Entry] = {}
        self._defaults: dict[ProviderKind, str] = {}

    def register(
        self,
        kind: ProviderKind | str,
        provider_id: str,
        factory: Callable[[], object],
        *,
        display_name: str | None = None,
        availability: Callable[[], bool] | None = None,
        replace: bool = False,
        default: bool = False,
    ) -> ProviderDescriptor:
        normalized_kind = _normalize_kind(kind)
        normalized_id = str(provider_id).strip()
        if not normalized_id:
            raise ProviderConfigurationError("El proveedor necesita un identificador.")
        if not callable(factory):
            raise ProviderConfigurationError("La fábrica del proveedor no es válida.")
        if availability is not None and not callable(availability):
            raise ProviderConfigurationError(
                "La comprobación de disponibilidad no es válida."
            )

        key = (normalized_kind, normalized_id)
        if key in self._entries and not replace:
            raise ProviderConfigurationError(
                "Ya existe un proveedor con ese tipo e identificador."
            )

        descriptor = ProviderDescriptor(
            kind=normalized_kind,
            provider_id=normalized_id,
            display_name=(display_name or normalized_id).strip() or normalized_id,
        )
        self._entries[key] = _Entry(
            descriptor=descriptor,
            factory=factory,
            availability=availability,
        )
        if default:
            self._defaults[normalized_kind] = normalized_id
        return descriptor

    def unregister(self, kind: ProviderKind | str, provider_id: str) -> bool:
        key = (_normalize_kind(kind), str(provider_id).strip())
        removed = self._entries.pop(key, None) is not None
        if self._defaults.get(key[0]) == key[1]:
            self._defaults.pop(key[0], None)
        return removed

    def get(self, kind: ProviderKind | str, provider_id: str) -> object:
        normalized_kind = _normalize_kind(kind)
        normalized_id = str(provider_id).strip()
        entry = self._entries.get((normalized_kind, normalized_id))
        if entry is None:
            raise ProviderNotFoundError(
                "El proveedor solicitado no está registrado."
            )
        if not self._entry_available(entry):
            raise ProviderUnavailableError(
                "El proveedor no está disponible en este momento."
            )
        try:
            return entry.factory()
        except Exception as exc:  # noqa: BLE001 - no se expone el detalle
            logger.error(
                "No se pudo crear el proveedor %s/%s (%s).",
                normalized_kind.value,
                normalized_id,
                type(exc).__name__,
            )
            raise ProviderConfigurationError(
                "No se pudo crear el proveedor."
            ) from None

    def get_default(self, kind: ProviderKind | str) -> object:
        """Devuelve el primer proveedor disponible de un tipo.

        La interfaz no necesita conocer el identificador concreto del
        proveedor simulado o real que esté registrado.
        """

        normalized_kind = _normalize_kind(kind)
        default_id = self._defaults.get(normalized_kind)
        if default_id is not None and self.is_available(normalized_kind, default_id):
            return self.get(normalized_kind, default_id)
        for descriptor in self.list_providers(normalized_kind):
            if self.is_available(descriptor.kind, descriptor.provider_id):
                return self.get(descriptor.kind, descriptor.provider_id)
        raise ProviderUnavailableError(
            "No hay proveedores disponibles para este tipo de operación."
        )

    def get_descriptor(
        self, kind: ProviderKind | str, provider_id: str
    ) -> ProviderDescriptor:
        normalized_kind = _normalize_kind(kind)
        normalized_id = str(provider_id).strip()
        entry = self._entries.get((normalized_kind, normalized_id))
        if entry is None:
            raise ProviderNotFoundError(
                "El proveedor solicitado no está registrado."
            )
        return entry.descriptor

    def is_available(self, kind: ProviderKind | str, provider_id: str) -> bool:
        entry = self._entries.get(
            (_normalize_kind(kind), str(provider_id).strip())
        )
        if entry is None:
            return False
        return self._entry_available(entry)

    def list_providers(
        self, kind: ProviderKind | str | None = None
    ) -> list[ProviderDescriptor]:
        normalized_kind = None if kind is None else _normalize_kind(kind)
        descriptors = [
            entry.descriptor
            for key, entry in self._entries.items()
            if normalized_kind is None or key[0] == normalized_kind
        ]
        return sorted(
            descriptors,
            key=lambda descriptor: (
                descriptor.kind.value,
                descriptor.provider_id,
            ),
        )

    def kinds(self) -> list[ProviderKind]:
        return sorted({kind for kind, _ in self._entries}, key=lambda kind: kind.value)

    @staticmethod
    def _entry_available(entry: _Entry) -> bool:
        if entry.availability is None:
            return True
        try:
            return bool(entry.availability())
        except Exception as exc:  # noqa: BLE001 - no se expone el detalle
            logger.warning(
                "Falló la comprobación de disponibilidad del proveedor %s/%s (%s).",
                entry.descriptor.kind.value,
                entry.descriptor.provider_id,
                type(exc).__name__,
            )
            return False


def create_default_registry(
    *,
    app_settings: AppSettings | None = None,
    credential_store: CredentialStore | None = None,
    register_gemini: bool = False,
    register_groq: bool = False,
    register_gemini_image: bool = False,
) -> ProviderRegistry:
    """Registro con proveedores simulados y reales opcionales.

    Sin flags reales se conserva el registro de Fase 2C. Los proveedores
    simulados siguen siendo predeterminados; añadir proveedores reales no los
    sustituye silenciosamente. Las fábricas no guardan claves API.
    """

    registry = ProviderRegistry()
    registry.register(
        ProviderKind.SCRIPT,
        "mock",
        MockScriptProvider,
        display_name="Simulado",
        default=True,
    )
    registry.register(
        ProviderKind.IMAGE,
        "mock",
        MockImageProvider,
        display_name="Simulado",
        default=True,
    )
    if register_gemini_image:
        registry.register(
            ProviderKind.IMAGE,
            "gemini",
            lambda: GeminiImageProvider(credential_store=store),
            display_name="Gemini",
        )

    registry.register(
        ProviderKind.VOICE,
        "mock",
        MockVoiceProvider,
        display_name="Simulado",
        default=True,
    )
    registry.register(
        ProviderKind.VIDEO,
        "mock",
        MockVideoRenderer,
        display_name="Simulado",
        default=True,
    )

    store: CredentialStore | None = None
    if register_gemini or register_groq or register_gemini_image:
        store = credential_store if credential_store is not None else CredentialStore()

    if register_gemini:
        registry.register(
            ProviderKind.SCRIPT,
            "gemini",
            lambda: GeminiScriptProvider(
                credential_store=store,
                app_settings=app_settings,
            ),
            display_name="Gemini",
        )

    if register_groq:
        registry.register(
            ProviderKind.SCRIPT,
            "groq",
            lambda: GroqScriptProvider(
                credential_store=store,
                app_settings=app_settings,
            ),
            display_name="Groq",
        )

    return registry
