from __future__ import annotations

import logging
import os
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)

CREDENTIAL_USERNAME = "api-key"
PROVIDERS: dict[str, str] = {
    "gemini": "RelataIA.Gemini",
    "groq": "RelataIA.Groq",
}
PROVIDER_LABELS: dict[str, str] = {
    "gemini": "Google Gemini",
    "groq": "Groq",
}

_SECURE_BACKEND_MODULE = "keyring.backends.windows"
_SECURE_BACKEND_NAME = "WinVaultKeyring"


class CredentialStatus(str, Enum):
    """Estado público de una credencial; nunca incluye la clave."""

    CONFIGURED = "configured"
    NOT_CONFIGURED = "not_configured"
    UNAVAILABLE = "unavailable"


class CredentialError(RuntimeError):
    """Error genérico y seguro de credenciales."""


class CredentialStoreUnavailableError(CredentialError):
    """El almacén seguro no está disponible o no pudo verificarse."""


class InvalidCredentialError(CredentialError):
    """La clave o el proveedor no son válidos."""


class UnknownProviderError(CredentialError):
    """Proveedor de credenciales no soportado."""


def is_secure_backend(backend: object) -> bool:
    """Indica si el backend es exactamente Windows Credential Manager.

    No se aceptan backends nulos, de archivo, de texto plano, encadenados ni
    desconocidos. Solo ``keyring.backends.Windows.WinVaultKeyring``.
    """

    backend_type = type(backend)
    module = backend_type.__module__.lower()
    name = backend_type.__name__
    return module == _SECURE_BACKEND_MODULE and name == _SECURE_BACKEND_NAME


def _is_missing_credential_error(exc: BaseException) -> bool:
    """Reconoce el error de keyring para una credencial inexistente."""

    return type(exc).__name__ == "PasswordDeleteError"


class CredentialStore:
    """Gestiona claves API mediante keyring.

    La clase no conoce ``AppSettings`` ni ``SettingsStore``. Nunca escribe una
    clave en archivos o logs. La interfaz usa :meth:`get_status`; solo un
    proveedor interno que la necesite recibe la clave mediante
    :meth:`get_api_key`.
    """

    def __init__(self, keyring_module: Any | None = None) -> None:
        self._keyring = keyring_module
        self._keyring_loaded = keyring_module is not None

    def is_available(self) -> bool:
        """Devuelve ``True`` solo si el backend seguro fue verificado."""

        if os.name != "nt":
            return False
        module = self._get_keyring()
        if module is None:
            return False
        try:
            backend = module.get_keyring()
        except Exception as exc:  # noqa: BLE001 - se descarta el detalle sensible
            logger.warning(
                "No se pudo consultar el backend de credenciales (%s).",
                type(exc).__name__,
            )
            return False
        return is_secure_backend(backend)

    def save(self, provider: str, api_key: str) -> None:
        """Guarda una clave. La clave no se registra ni se devuelve."""

        service = self._service_for(provider)
        if not isinstance(api_key, str) or not api_key.strip():
            raise InvalidCredentialError("La clave API no puede estar vacía.")
        self._require_available()
        module = self._get_keyring()
        if module is None:
            raise CredentialStoreUnavailableError(
                "El almacén seguro de credenciales no está disponible."
            )

        key = api_key.strip()
        failed = False
        try:
            module.set_password(service, CREDENTIAL_USERNAME, key)
        except Exception as exc:  # noqa: BLE001 - nunca se propaga el detalle
            logger.warning(
                "Fallo al guardar la credencial de %s (%s).",
                provider,
                type(exc).__name__,
            )
            failed = True
        finally:
            del key
        if failed:
            # Se lanza fuera del bloque ``except`` para no encadenar la
            # excepción original, que podría contener la clave.
            raise CredentialError(
                "No se pudo guardar la credencial de forma segura."
            )

    def get_status(self, provider: str) -> CredentialStatus:
        """Devuelve solo el estado; nunca el contenido de la clave."""

        service = self._service_for(provider)
        if not self.is_available():
            return CredentialStatus.UNAVAILABLE
        module = self._get_keyring()
        if module is None:
            return CredentialStatus.UNAVAILABLE
        try:
            configured = module.get_password(service, CREDENTIAL_USERNAME) is not None
        except Exception as exc:  # noqa: BLE001 - se descarta el detalle sensible
            logger.warning(
                "Fallo al consultar la credencial de %s (%s).",
                provider,
                type(exc).__name__,
            )
            return CredentialStatus.UNAVAILABLE
        return (
            CredentialStatus.CONFIGURED
            if configured
            else CredentialStatus.NOT_CONFIGURED
        )

    def get_api_key(self, provider: str) -> str | None:
        """Lee una clave para un proveedor interno, sin exponerla en logs.

        Este método no forma parte de la API de la pantalla. Las pantallas
        siguen usando :meth:`get_status`, que nunca devuelve el contenido.
        La clave se devuelve únicamente al proveedor que la necesita para
        autenticar su solicitud. Un backend no disponible o un fallo de
        keyring se convierte en un error controlado sin encadenar secretos.
        """

        service = self._service_for(provider)
        self._require_available()
        module = self._get_keyring()
        if module is None:
            raise CredentialStoreUnavailableError(
                "El almacén seguro de credenciales no está disponible."
            )
        try:
            key = module.get_password(service, CREDENTIAL_USERNAME)
        except Exception as exc:  # noqa: BLE001 - no se propaga el detalle
            logger.warning(
                "Fallo al leer la credencial de %s (%s).",
                provider,
                type(exc).__name__,
            )
            raise CredentialError(
                "No se pudo leer la credencial de forma segura."
            ) from None
        if not isinstance(key, str):
            return None
        key = key.strip()
        return key or None

    def delete(self, provider: str) -> bool:
        """Elimina una credencial. Devuelve si existía y fue eliminada."""

        service = self._service_for(provider)
        self._require_available()
        module = self._get_keyring()
        if module is None:
            raise CredentialStoreUnavailableError(
                "El almacén seguro de credenciales no está disponible."
            )
        failed = False
        try:
            module.delete_password(service, CREDENTIAL_USERNAME)
        except Exception as exc:  # noqa: BLE001 - nunca se propaga el detalle
            if _is_missing_credential_error(exc):
                return False
            logger.warning(
                "Fallo al eliminar la credencial de %s (%s).",
                provider,
                type(exc).__name__,
            )
            failed = True
        if failed:
            # Igual que en ``save``: sin encadenar la excepción original.
            raise CredentialError(
                "No se pudo eliminar la credencial de forma segura."
            )
        return True

    def _get_keyring(self) -> Any | None:
        if not self._keyring_loaded:
            try:
                import keyring
            except Exception:  # noqa: BLE001 - keyring es opcional al arrancar
                keyring = None
            self._keyring = keyring
            self._keyring_loaded = True
        return self._keyring

    def _require_available(self) -> None:
        if not self.is_available():
            raise CredentialStoreUnavailableError(
                "El almacén seguro de credenciales no está disponible."
            )

    @staticmethod
    def _service_for(provider: str) -> str:
        if not isinstance(provider, str):
            raise UnknownProviderError(
                "Proveedor de credenciales no soportado."
            )
        service = PROVIDERS.get(provider.strip().lower())
        if service is None:
            raise UnknownProviderError(
                "Proveedor de credenciales no soportado."
            )
        return service
