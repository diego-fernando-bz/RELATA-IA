from __future__ import annotations

import threading
import time
import unittest
from unittest import mock

from relataia.core.job_manager import (
    JobEventType,
    JobExecutionError,
    JobManager,
    JobManagerClosedError,
    JobNotFoundError,
    JobState,
    JobStateError,
)


def wait_for_state(
    manager: JobManager,
    job_id: str,
    state: JobState,
    timeout: float = 2.0,
) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if manager.get_job(job_id).state == state:
            return
        time.sleep(0.005)
    raise AssertionError(
        f"El trabajo no llegÃ³ a {state.value}: {manager.get_job(job_id).state.value}"
    )


class JobManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.manager = JobManager()

    def tearDown(self) -> None:
        self.manager.shutdown(timeout=1.0)

    def test_01_create_job(self) -> None:
        release = threading.Event()
        job_id = self.manager.submit("bloqueo", lambda context: release.wait(10))
        snapshot = self.manager.get_job(job_id)

        self.assertTrue(snapshot.id.startswith("job_"))
        self.assertEqual(snapshot.operation, "bloqueo")
        self.assertIn(snapshot.state, {JobState.PENDING, JobState.RUNNING})
        self.assertIsNotNone(snapshot.created_at)
        self.assertIsNone(snapshot.finished_at)

        release.set()
        self.manager.wait(job_id, timeout=2)

    def test_02_execute_job_and_get_result(self) -> None:
        job_id = self.manager.submit("suma", lambda context: 6 * 7)
        snapshot = self.manager.wait(job_id, timeout=2)

        self.assertEqual(snapshot.state, JobState.SUCCEEDED)
        self.assertEqual(snapshot.result, 42)
        self.assertEqual(snapshot.progress, 1.0)
        self.assertIsNotNone(snapshot.started_at)
        self.assertIsNotNone(snapshot.finished_at)

    def test_03_query_state(self) -> None:
        job_id = self.manager.submit("estado", lambda context: "ok")
        snapshot = self.manager.wait(job_id, timeout=2)

        self.assertEqual(snapshot.state, JobState.SUCCEEDED)
        self.assertEqual(snapshot.message, "Completado")
        with self.assertRaises(JobNotFoundError):
            self.manager.get_job("job_inexistente")

    def test_04_progress_updates(self) -> None:
        def operation(context):
            context.report_progress(0.25, "Cuarto")
            context.report_progress(0.75, "Tres cuartos")
            return "fin"

        job_id = self.manager.submit("progreso", operation)
        self.manager.wait(job_id, timeout=2)
        events = self.manager.poll_events(100)

        progress_events = [
            event
            for event in events
            if event.job_id == job_id and event.type == JobEventType.PROGRESS
        ]
        self.assertEqual([event.progress for event in progress_events], [0.25, 0.75])
        self.assertEqual(progress_events[-1].message, "Tres cuartos")

    def test_05_capture_error_safely(self) -> None:
        secret = "clave-secreta-que-no-debe-filtrarse"

        def operation(context):
            raise RuntimeError(f"fallo con {secret}")

        with self.assertLogs("relataia.core.job_manager", level="ERROR") as logs:
            job_id = self.manager.submit("error", operation)
            snapshot = self.manager.wait(job_id, timeout=2)

        self.assertEqual(snapshot.state, JobState.FAILED)
        self.assertIsNone(snapshot.result)
        self.assertNotIn(secret, snapshot.error or "")
        self.assertNotIn(secret, snapshot.error_detail or "")
        self.assertEqual(snapshot.error_detail, "RuntimeError")
        self.assertNotIn(secret, "\n".join(logs.output))
        failed_event = next(
            event
            for event in self.manager.poll_events(100)
            if event.job_id == job_id and event.type == JobEventType.FAILED
        )
        self.assertNotIn(secret, failed_event.error or "")

    def test_06_execution_error_has_safe_user_message(self) -> None:
        def operation(context):
            raise JobExecutionError(
                "El proveedor simulado no pudo completar la tarea.",
                technical_detail="mock_failure",
            )

        job_id = self.manager.submit("error_controlado", operation)
        snapshot = self.manager.wait(job_id, timeout=2)

        self.assertEqual(snapshot.state, JobState.FAILED)
        self.assertEqual(snapshot.error, "El proveedor simulado no pudo completar la tarea.")
        self.assertEqual(snapshot.error_detail, "mock_failure")

    def test_07_cancel_pending_job_without_running(self) -> None:
        release = threading.Event()
        started = threading.Event()

        def blocker(context):
            started.set()
            release.wait(10)
            return "bloqueo"

        blocker_id = self.manager.submit("bloqueo", blocker)
        self.assertTrue(started.wait(2))

        executed = threading.Event()
        pending_id = self.manager.submit("pendiente", lambda context: executed.set())
        self.assertEqual(self.manager.get_job(pending_id).state, JobState.PENDING)

        self.assertTrue(self.manager.cancel(pending_id))
        pending = self.manager.get_job(pending_id)
        self.assertEqual(pending.state, JobState.CANCELLED)
        self.assertFalse(executed.is_set())
        self.assertIsNone(pending.result)

        release.set()
        self.manager.wait(blocker_id, timeout=2)

    def test_08_cancel_running_job_cooperatively(self) -> None:
        started = threading.Event()

        def operation(context):
            started.set()
            while True:
                context.check_cancelled()
                time.sleep(0.002)

        job_id = self.manager.submit("cancelable", operation)
        self.assertTrue(started.wait(2))

        self.assertTrue(self.manager.cancel(job_id))
        self.assertEqual(self.manager.get_job(job_id).state, JobState.CANCELLING)
        snapshot = self.manager.wait(job_id, timeout=2)

        self.assertEqual(snapshot.state, JobState.CANCELLED)
        self.assertIsNone(snapshot.result)
        self.assertIsNone(snapshot.error)

    def test_09_reject_cancellation_of_finished_job(self) -> None:
        job_id = self.manager.submit("terminado", lambda context: "listo")
        self.manager.wait(job_id, timeout=2)

        with self.assertRaises(JobStateError):
            self.manager.cancel(job_id)
        self.assertEqual(self.manager.get_job(job_id).state, JobState.SUCCEEDED)

    def test_10_events_arrive_through_queue(self) -> None:
        def operation(context):
            context.report_progress(0.5, "Mitad")
            return "resultado"

        job_id = self.manager.submit("eventos", operation)
        self.manager.wait(job_id, timeout=2)
        events = self.manager.poll_events(100)
        event_types = [event.type for event in events if event.job_id == job_id]

        self.assertEqual(event_types[0], JobEventType.CREATED)
        self.assertIn(JobEventType.STARTED, event_types)
        self.assertIn(JobEventType.PROGRESS, event_types)
        self.assertEqual(event_types[-1], JobEventType.SUCCEEDED)
        success = next(
            event for event in events if event.type == JobEventType.SUCCEEDED
        )
        self.assertEqual(success.result, "resultado")
        self.assertEqual(self.manager.poll_events(100), [])

    def test_11_multiple_jobs_do_not_block_main_thread(self) -> None:
        release = threading.Event()
        started = threading.Event()

        def blocker(context):
            started.set()
            release.wait(10)
            return "bloqueo"

        blocker_id = self.manager.submit("bloqueo", blocker)
        self.assertTrue(started.wait(2))

        job_ids = [
            self.manager.submit(f"trabajo_{index}", lambda context, index=index: index)
            for index in range(5)
        ]
        for job_id in job_ids:
            self.assertEqual(self.manager.get_job(job_id).state, JobState.PENDING)

        release.set()
        results = [
            self.manager.wait(job_id, timeout=2).result for job_id in job_ids
        ]
        self.assertEqual(results, [0, 1, 2, 3, 4])
        self.manager.wait(blocker_id, timeout=2)

    def test_12_shutdown_is_ordered_and_rejects_new_jobs(self) -> None:
        started = threading.Event()

        def cooperative(context):
            started.set()
            while True:
                context.check_cancelled()
                time.sleep(0.002)

        job_id = self.manager.submit("cooperativo", cooperative)
        self.assertTrue(started.wait(2))

        self.manager.shutdown(timeout=2.0)
        snapshot = self.manager.get_job(job_id)

        self.assertTrue(self.manager.is_closed)
        self.assertFalse(self.manager.is_worker_alive)
        self.assertIn(snapshot.state, {JobState.CANCELLING, JobState.CANCELLED})
        with self.assertRaises(JobManagerClosedError):
            self.manager.submit("nuevo", lambda context: None)

    def test_13_no_widget_access_from_worker_thread(self) -> None:
        main_thread = threading.current_thread()
        worker_threads: list[str] = []
        widget = mock.Mock()

        def widget_configure(*args, **kwargs):
            if threading.current_thread() is not main_thread:
                raise AssertionError("Widget modificado desde un hilo secundario")
            return None

        widget.configure.side_effect = widget_configure

        def operation(context):
            worker_threads.append(threading.current_thread().name)
            context.report_progress(0.5, "Trabajando")
            return "ok"

        job_id = self.manager.submit("sin_widgets", operation)
        self.manager.wait(job_id, timeout=2)

        # La interfaz consume los eventos en el hilo principal.
        for event in self.manager.poll_events(100):
            if event.job_id == job_id:
                widget.configure(text=event.message)

        self.assertTrue(worker_threads)
        self.assertNotEqual(worker_threads[0], main_thread.name)
        self.assertTrue(widget.configure.called)

    def test_14_cancelling_pending_job_emits_events(self) -> None:
        release = threading.Event()
        started = threading.Event()

        def blocker(context):
            started.set()
            release.wait(10)

        blocker_id = self.manager.submit("bloqueo", blocker)
        self.assertTrue(started.wait(2))
        pending_id = self.manager.submit("pendiente", lambda context: "no")
        self.manager.cancel(pending_id)

        events = self.manager.poll_events(100)
        pending_types = [
            event.type for event in events if event.job_id == pending_id
        ]
        self.assertIn(JobEventType.CANCELLATION_REQUESTED, pending_types)
        self.assertEqual(pending_types[-1], JobEventType.CANCELLED)

        release.set()
        self.manager.wait(blocker_id, timeout=2)

    def test_15_per_job_polling_does_not_consume_other_events(self) -> None:
        first_id = self.manager.submit("primero", lambda context: "uno")
        second_id = self.manager.submit("segundo", lambda context: "dos")
        self.manager.wait(first_id, timeout=2)
        self.manager.wait(second_id, timeout=2)

        first_events = self.manager.poll_events_for(first_id)
        second_events = self.manager.poll_events_for(second_id)

        self.assertTrue(first_events)
        self.assertTrue(second_events)
        self.assertTrue(all(event.job_id == first_id for event in first_events))
        self.assertTrue(all(event.job_id == second_id for event in second_events))
        self.assertEqual(first_events[-1].type, JobEventType.SUCCEEDED)
        self.assertEqual(second_events[-1].type, JobEventType.SUCCEEDED)
        self.assertEqual(self.manager.poll_events(100), [])


if __name__ == "__main__":
    unittest.main()
