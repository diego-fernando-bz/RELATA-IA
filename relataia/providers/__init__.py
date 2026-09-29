"""Contratos, registro y proveedores simulados intercambiables."""

from .base import ImageProvider, ScriptProvider, VideoRenderer, VoiceProvider
from .errors import (
    ProviderConfigurationError,
    ProviderError,
    ProviderNotFoundError,
    ProviderUnavailableError,
)
from .gemini_image import DEFAULT_IMAGE_MODEL, GeminiImageProvider
from .gemini_script import DEFAULT_MODEL, GeminiScriptProvider
from .groq_script import GroqScriptProvider
from .mock import (
    MockImageProvider,
    MockScriptProvider,
    MockVideoRenderer,
    MockVoiceProvider,
)
from .registry import (
    ProviderDescriptor,
    ProviderKind,
    ProviderRegistry,
    create_default_registry,
)

__all__ = [
    "DEFAULT_IMAGE_MODEL",
    "DEFAULT_MODEL",
    "GeminiImageProvider",
    "GeminiScriptProvider",
    "GroqScriptProvider",
    "ImageProvider",
    "MockImageProvider",
    "MockScriptProvider",
    "MockVideoRenderer",
    "MockVoiceProvider",
    "ProviderConfigurationError",
    "ProviderDescriptor",
    "ProviderError",
    "ProviderKind",
    "ProviderNotFoundError",
    "ProviderRegistry",
    "ProviderUnavailableError",
    "ScriptProvider",
    "VideoRenderer",
    "VoiceProvider",
    "create_default_registry",
]
