from __future__ import annotations

import logging
import queue
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable
from uuid import uuid4

from .cancellation import ExecutionContext, OperationCancelled

logger = logging.getLogger(__name__)


class JobState(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLING = "cancelling"
    CANCELLED = "cancelled"


TERMINAL_STATES = frozenset(
    {JobState.SUCCEEDED, JobState.FAILED, JobState.CANCELLED}
)
_ACTIVE_STATES = frozenset({JobState.PENDING, JobState.RUNNING, JobState.CANCELLING})
_ALLOWED_TRANSITIONS: dict[JobState, frozenset[JobState]] = {
    JobState.PENDING: frozenset({JobState.RUNNING, JobState.CANCELLED}),
    JobState.RUNNING: frozenset(
        {
            JobState.SUCCEEDED,
            JobState.FAILED,
            JobState.CANCELLING,
            JobState.CANCELLED,
        }
    ),
    JobState.CANCELLING: frozenset({JobState.CANCELLED}),
}


class JobEventType(str, Enum):
    CREATED = "created"
    STARTED = "started"
    PROGRESS = "progress"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLATION_REQUESTED = "cancellation_requested"
    CANCELLED = "cancelled"


class JobError(RuntimeError):
    """Error base seguro del sistema de trabajos."""


class JobNotFoundError(JobError):
    """El trabajo solicitado no existe."""


class JobStateError(JobError):
    """La operación no es válida para el estado actual."""


class JobManagerClosedError(JobError):
    """El gestor ya fue cerrado y no acepta nuevos trabajos."""


class JobTimeoutError(JobError):
    """Se agotó el tiempo de espera de un trabajo."""


class JobExecutionError(JobError):
    """Error controlado de ejecución con mensaje apto para el usuario."""

    def __init__(
        self,
        user_message: str = "La operación no pudo completarse.",
        *,
        technical_detail: str | None = None,
    ) -> None:
        super().__init__(user_message)
        self.user_message = user_message
        self.technical_detail = technical_detail


@dataclass(frozen=True)
class JobSnapshot:
    id: str
    operation: str
    state: JobState
    progress: float
    message: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    result: Any = None
    error: str | None = None
    error_detail: str | None = None


@dataclass(frozen=True)
class JobEvent:
    type: JobEventType
    job_id: str
    operation: str
    state: JobState
    progress: float
    message: str
    timestamp: datetime
    result: Any = None
    error: str | None = None


@dataclass
class _Job:
    id: str
    operation: str
    func: Callable[[ExecutionContext], Any]
    created_at: datetime
    state: JobState = JobState.PENDING
    progress: float = 0.0
    message: str = "En cola"
    started_at: datetime | None = None
    finished_at: datetime | None = None
    result: Any = None
    error: str | None = None
    error_detail: str | None = None
    context: ExecutionContext | None = None
    done: threading.Event = field(default_factory=threading.Event)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class JobManager:
    """Ejecuta operaciones en un hilo trabajador y publica eventos tipados.

    El hilo principal nunca debe ser bloqueado: envía trabajos, consulta
    instantáneas y consume eventos mediante ``poll_events``. El hilo
    trabajador solo modifica registros internos y colas, nunca widgets.
    """

    def __init__(self, *, worker_name: str = "relataia-job-worker") -> None:
        self._lock = threading.RLock()
        self._jobs: dict[str, _Job] = {}
        self._work_queue: queue.Queue[str | None] = queue.Queue()
        self._events: queue.Queue[JobEvent] = queue.Queue()
        self._buffered_events: list[JobEvent] = []
        self._closed = False
        self._worker = threading.Thread(
            target=self._worker_loop,
            name=worker_name,
            daemon=True,
        )
        self._worker.start()

    @property
    def is_closed(self) -> bool:
        with self._lock:
            return self._closed

    @property
    def is_worker_alive(self) -> bool:
        return self._worker.is_alive()

    def submit(
        self,
        operation: str,
        func: Callable[[ExecutionContext], Any],
    ) -> str:
        """Encola un trabajo y devuelve su ID sin bloquear el hilo actual."""

        if not isinstance(operation, str) or not operation.strip():
            raise ValueError("La operación debe tener un nombre.")
        if not callable(func):
            raise TypeError("El trabajo debe ser una función ejecutable.")

        with self._lock:
            if self._closed:
                raise JobManagerClosedError(
                    "El gestor de trabajos está cerrado."
                )
            job_id = f"job_{uuid4().hex[:12]}"
            job = _Job(
                id=job_id,
                operation=operation.strip(),
                func=func,
                created_at=_utc_now(),
            )
            job.context = ExecutionContext(
                progress_callback=lambda fraction, message, job_id=job_id: self._report_progress(
                    job_id, fraction, message
                )
            )
            self._jobs[job_id] = job
            self._emit_locked(job, JobEventType.CREATED)
            self._work_queue.put(job_id)
            return job_id

    def get_job(self, job_id: str) -> JobSnapshot:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise JobNotFoundError("El trabajo no existe.")
            return self._snapshot_locked(job)

    def get_job_or_none(self, job_id: str) -> JobSnapshot | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return None if job is None else self._snapshot_locked(job)

    def list_jobs(self) -> list[JobSnapshot]:
        with self._lock:
            return [self._snapshot_locked(job) for job in self._jobs.values()]

    def cancel(self, job_id: str) -> bool:
        """Solicita cancelación. Devuelve si la solicitud fue aceptada.

        Un trabajo pendiente pasa directamente a ``CANCELLED``. Uno en
        ejecución pasa a ``CANCELLING`` y el token se activa. El trabajo debe
        llamar a ``check_cancelled`` para finalizar como cancelado.
        """

        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise JobNotFoundError("El trabajo no existe.")
            if job.state in TERMINAL_STATES:
                raise JobStateError("El trabajo ya terminó y no se puede cancelar.")
            if job.state == JobState.CANCELLING:
                return True

            if job.context is not None:
                job.context.cancellation.cancel()
            job.message = "Cancelación solicitada"
            self._emit_locked(job, JobEventType.CANCELLATION_REQUESTED)

            if job.state == JobState.PENDING:
                self._finish_locked(job, JobState.CANCELLED)
            else:
                self._transition_locked(job, JobState.CANCELLING)
            return True

    def wait(self, job_id: str, timeout: float | None = None) -> JobSnapshot:
        """Espera a que un trabajo termine. Útil para tests y cierre."""

        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise JobNotFoundError("El trabajo no existe.")
            done = job.done
        if not done.wait(timeout):
            raise JobTimeoutError("El trabajo no terminó dentro del tiempo límite.")
        return self.get_job(job_id)

    def poll_events(self, max_events: int = 100) -> list[JobEvent]:
        """Extrae eventos de la cola sin bloquear."""

        limit = max(0, int(max_events))
        with self._lock:
            events = self._buffered_events[:limit]
            self._buffered_events = self._buffered_events[limit:]
            while len(events) < limit:
                try:
                    events.append(self._events.get_nowait())
                except queue.Empty:
                    break
            return events

    def poll_events_for(
        self, job_id: str, max_events: int = 100
    ) -> list[JobEvent]:
        """Extrae solo los eventos de un trabajo.

        Los eventos de otros trabajos quedan en un búfer interno para que
        varias pantallas puedan consumir la misma cola sin robarse eventos.
        """

        limit = max(0, int(max_events))
        events: list[JobEvent] = []
        with self._lock:
            remaining: list[JobEvent] = []
            for event in self._buffered_events:
                if len(events) < limit and event.job_id == job_id:
                    events.append(event)
                else:
                    remaining.append(event)
            self._buffered_events = remaining

            while len(events) < limit:
                try:
                    event = self._events.get_nowait()
                except queue.Empty:
                    break
                if event.job_id == job_id:
                    events.append(event)
                else:
                    self._buffered_events.append(event)
        return events

    def shutdown(self, timeout: float = 2.0) -> None:
        """Cancela trabajos activos y detiene el hilo dentro de un límite."""

        with self._lock:
            if self._closed:
                return
            self._closed = True
            active_ids = [
                job.id
                for job in self._jobs.values()
                if job.state in _ACTIVE_STATES
            ]

        for job_id in active_ids:
            try:
                self.cancel(job_id)
            except JobStateError:
                continue

        self._work_queue.put(None)
        self._worker.join(timeout=max(0.0, float(timeout)))

    def close(self) -> None:
        self.shutdown()

    def _worker_loop(self) -> None:
        while True:
            job_id = self._work_queue.get()
            if job_id is None:
                return

            with self._lock:
                job = self._jobs.get(job_id)
                if job is None or job.state in TERMINAL_STATES:
                    continue
                if job.state != JobState.PENDING:
                    continue
                self._transition_locked(job, JobState.RUNNING)
                job.started_at = _utc_now()
                job.message = "Ejecutando"
                self._emit_locked(job, JobEventType.STARTED)
                context = job.context
                func = job.func

            try:
                result = func(context) if context is not None else func(ExecutionContext())
            except OperationCancelled:
                self._finish_cancelled(job_id)
            except Exception as exc:  # noqa: BLE001 - se convierte en estado FAILED
                self._finish_failed(job_id, exc)
            else:
                self._finish_success(job_id, result)

    def _report_progress(self, job_id: str, fraction: float, message: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job.state in TERMINAL_STATES:
                return
            job.progress = max(0.0, min(1.0, fraction))
            if message:
                job.message = message
            self._emit_locked(job, JobEventType.PROGRESS)

    def _finish_success(self, job_id: str, result: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job.state in TERMINAL_STATES:
                return
            if job.state == JobState.CANCELLING or (
                job.context is not None and job.context.is_cancelled
            ):
                # La cancelación tiene prioridad: se descarta el resultado para
                # no reportar como exitoso un trabajo cancelado.
                self._finish_locked(job, JobState.CANCELLED)
                return
            job.result = result
            job.progress = 1.0
            self._finish_locked(job, JobState.SUCCEEDED)

    def _finish_cancelled(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job.state in TERMINAL_STATES:
                return
            self._finish_locked(job, JobState.CANCELLED)

    def _finish_failed(self, job_id: str, exc: Exception) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job.state in TERMINAL_STATES:
                return
            cancelled = job.state == JobState.CANCELLING or (
                job.context is not None and job.context.is_cancelled
            )
            if cancelled:
                self._finish_locked(job, JobState.CANCELLED)
                return

            if isinstance(exc, JobExecutionError):
                user_message = exc.user_message
                detail = exc.technical_detail or type(exc).__name__
            else:
                user_message = "La operación falló. Revisa la configuración e inténtalo de nuevo."
                detail = type(exc).__name__

            job.error = user_message
            job.error_detail = detail
            logger.error(
                "Trabajo %s (%s) falló: %s.",
                job.id,
                job.operation,
                type(exc).__name__,
            )
            self._finish_locked(job, JobState.FAILED)

    def _finish_locked(self, job: _Job, state: JobState) -> None:
        if job.state in TERMINAL_STATES:
            return
        if state not in _ALLOWED_TRANSITIONS.get(job.state, frozenset()):
            logger.warning(
                "Transición no permitida para el trabajo %s: %s -> %s.",
                job.id,
                job.state.value,
                state.value,
            )
            return

        job.state = state
        job.finished_at = _utc_now()
        if state == JobState.SUCCEEDED:
            job.message = "Completado"
            job.progress = 1.0
        elif state == JobState.CANCELLED:
            job.message = "Cancelado"
            job.result = None
            job.progress = min(job.progress, 1.0)
        elif state == JobState.FAILED:
            job.message = job.error or "Error"
        job.done.set()
        self._emit_locked(job, self._terminal_event_type(state))

    def _transition_locked(self, job: _Job, state: JobState) -> None:
        if state not in _ALLOWED_TRANSITIONS.get(job.state, frozenset()):
            raise JobStateError(
                f"Transición no permitida: {job.state.value} -> {state.value}."
            )
        job.state = state

    def _snapshot_locked(self, job: _Job) -> JobSnapshot:
        return JobSnapshot(
            id=job.id,
            operation=job.operation,
            state=job.state,
            progress=job.progress,
            message=job.message,
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
            result=job.result,
            error=job.error,
            error_detail=job.error_detail,
        )

    def _emit_locked(self, job: _Job, event_type: JobEventType) -> None:
        self._events.put(
            JobEvent(
                type=event_type,
                job_id=job.id,
                operation=job.operation,
                state=job.state,
                progress=job.progress,
                message=job.message,
                timestamp=_utc_now(),
                result=job.result,
                error=job.error,
            )
        )

    @staticmethod
    def _terminal_event_type(state: JobState) -> JobEventType:
        if state == JobState.SUCCEEDED:
            return JobEventType.SUCCEEDED
        if state == JobState.FAILED:
            return JobEventType.FAILED
        return JobEventType.CANCELLED
