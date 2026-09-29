from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Callable


class OperationCancelled(Exception):
    """Se lanza cuando una operación reconoce una cancelación solicitada."""


class CancellationToken:
    """Token cooperativo basado en ``threading.Event``."""

    def __init__(self) -> None:
        self._event = threading.Event()

    @property
    def is_cancelled(self) -> bool:
        return self._event.is_set()

    def cancel(self) -> None:
        self._event.set()

    def reset(self) -> None:
        self._event.clear()

    def check_cancelled(self) -> None:
        if self._event.is_set():
            raise OperationCancelled("Operación cancelada.")


ProgressCallback = Callable[[float, str], None]


@dataclass
class ExecutionContext:
    """Contexto que recibe una operación larga.

    No contiene widgets ni credenciales. Solo permite consultar la cancelación
    y notificar progreso de forma segura.
    """

    cancellation: CancellationToken = field(default_factory=CancellationToken)
    progress_callback: ProgressCallback | None = None
    last_message: str = ""

    @property
    def is_cancelled(self) -> bool:
        return self.cancellation.is_cancelled

    def cancel(self) -> None:
        self.cancellation.cancel()

    def check_cancelled(self) -> None:
        self.cancellation.check_cancelled()

    def report_progress(self, fraction: float, message: str = "") -> None:
        try:
            value = float(fraction)
        except (TypeError, ValueError):
            value = 0.0
        value = max(0.0, min(1.0, value))
        self.last_message = message or self.last_message
        if self.progress_callback is not None:
            self.progress_callback(value, self.last_message)
