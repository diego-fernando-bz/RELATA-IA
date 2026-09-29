from __future__ import annotations

from ..core.job_manager import JobExecutionError


class ProviderError(JobExecutionError):
    """Error base de proveedores, con mensaje seguro para el usuario."""

    default_user_message = "No se pudo completar la operación del proveedor."

    def __init__(
        self,
        user_message: str | None = None,
        *,
        technical_detail: str | None = None,
    ) -> None:
        message = user_message or self.default_user_message
        super().__init__(message, technical_detail=technical_detail)
        self.user_message = message
        self.technical_detail = technical_detail


class ProviderNotFoundError(ProviderError):
    """El proveedor solicitado no está registrado."""

    default_user_message = "El proveedor solicitado no está disponible."


class ProviderUnavailableError(ProviderError):
    """El proveedor existe, pero no puede usarse."""

    default_user_message = "El proveedor no está disponible en este momento."


class ProviderConfigurationError(ProviderError):
    """La configuración o la fábrica del proveedor no es válida."""

    default_user_message = "La configuración del proveedor no es válida."
