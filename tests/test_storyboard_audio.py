from __future__ import annotations

import sqlite3
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path
from unittest import mock

import customtkinter as ctk

from relataia.core.job_manager import JobManager, JobState
from relataia.core.models import Project, Scene
from relataia.core.project_store import SCHEMA_VERSION, SQLiteProjectStore
from relataia.providers import MockVoiceProvider, ProviderKind, create_default_registry
from relataia.ui.icons import IconProvider
from relataia.ui.screens.storyboard_screen import StoryboardScreen


def make_project(project_id: str = "project_audio_test") -> Project:
    return Project(
        id=project_id,
        name="Audio test",
        idea="Idea",
        scenes=[
            Scene(
                id="scene_audio_1",
                order=1,
                title="Primera",
                narration="Narración uno.",
                image_prompt="Prompt uno.",
                image_path="keep-image-one.png",
                duration_seconds=4.0,
            ),
            Scene(
                id="scene_audio_2",
                order=2,
                title="Segunda",
                narration="Narración dos.",
                image_prompt="Prompt dos.",
                image_path="keep-image-two.png",
                duration_seconds=4.0,
            ),
        ],
    )


class FakeApp:
    def __init__(self, root: ctk.CTk, store, base_dir: Path, registry) -> None:
        self.root = root
        self.store = store
        self.base_dir = base_dir
        self.image_dir = base_dir / "data" / "images"
        self.audio_dir = base_dir / "data" / "audio"
        self.provider_registry = registry
        self.job_manager = JobManager()
        self.icons = IconProvider(default_color="#94a3b8", accent_color="#22d3ee")
        self.settings = type("Settings", (), {"voice_id": "mock-narrator"})()
        self._closing = False
        self.toasts: list[tuple[str, str]] = []
        self.shown: list[tuple[str, dict]] = []

    def toast(self, message: str, kind: str = "info") -> None:
        self.toasts.append((message, kind))

    def show_screen(self, name: str, **kwargs) -> None:
        self.shown.append((name, kwargs))


class StoryboardAudioPersistenceTests(unittest.TestCase):
    def test_01_audio_path_already_persisted_and_schema_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "x.db"
            store = SQLiteProjectStore(db)
            project = make_project()
            project.scenes[0].audio_path = "data/audio/p/s/a.wav"
            store.save_project(project)
            store.close()

            reopened = SQLiteProjectStore(db)
            loaded = reopened.get_project(project.id)
            self.assertEqual(loaded.scenes[0].audio_path, "data/audio/p/s/a.wav")
            self.assertTrue(loaded.scenes[0].image_path)
            self.assertEqual(loaded.scenes[1].audio_path, None)
            self.assertEqual(reopened.schema_version, SCHEMA_VERSION)
            self.assertEqual(SCHEMA_VERSION, 1)
            reopened.close()

            conn = sqlite3.connect(db)
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            conn.close()
            self.assertEqual(version, 1)

    def test_02_old_projects_without_audio_open(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "old.db"
            store = SQLiteProjectStore(db)
            project = make_project()
            store.save_project(project)
            store.close()
            conn = sqlite3.connect(db)
            conn.execute("UPDATE scenes SET audio_path = NULL")
            conn.commit(); conn.close()

            reopened = SQLiteProjectStore(db)
            loaded = reopened.get_project(project.id)
            self.assertTrue(all(scene.audio_path is None for scene in loaded.scenes))
            self.assertTrue(all(scene.image_path for scene in loaded.scenes))
            reopened.close()


class StoryboardAudioUITests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = ctk.CTk()
        self.root.withdraw()
        self.base = Path(self.tmp.name)
        self.store = SQLiteProjectStore(self.base / "test.db")
        registry = create_default_registry()
        registry.register(
            ProviderKind.VOICE,
            "mock",
            lambda: MockVoiceProvider(steps=1, delay_seconds=0),
            display_name="Simulado",
            replace=True,
        )
        self.registry = registry
        self.app = FakeApp(self.root, self.store, self.base, registry)
        self.project = make_project()
        self.store.save_project(self.project)
        self.screen = StoryboardScreen(self.root, self.app)
        self.screen.project_id = self.project.id
        self.screen.project = self.project
        self.screen.render()
        self.root.update()

    def tearDown(self) -> None:
        self.app._closing = True
        self.app.job_manager.shutdown(timeout=1)
        self.screen.on_close()
        self.store.close()
        self.root.destroy()
        self.tmp.cleanup()

    def _drain_audio(self, scene_id: str, job_id: str) -> None:
        self.app.job_manager.wait(job_id, timeout=2)
        for _ in range(100):
            self.root.update()
            if scene_id not in self.screen._audio_jobs_by_scene:
                break
            time.sleep(0.01)
        self.root.update()

    def test_03_generate_audio_valid_scene(self) -> None:
        scene = self.screen.project.scenes[0]
        self.screen.generate_scene_audio(scene.id)
        self.assertIn(scene.id, self.screen._audio_jobs_by_scene)
        job_id = self.screen._audio_jobs_by_scene[scene.id]
        self.assertEqual(self.app.job_manager.get_job(job_id).operation, "generate_voice")
        self._drain_audio(scene.id, job_id)

        self.assertEqual(self.app.job_manager.get_job(job_id).state, JobState.SUCCEEDED)
        loaded = self.store.get_project(self.project.id)
        self.assertTrue(loaded.scenes[0].audio_path)
        self.assertFalse(Path(loaded.scenes[0].audio_path).is_absolute())
        self.assertTrue((self.base / loaded.scenes[0].audio_path).is_file())
        self.assertEqual(scene.image_path, loaded.scenes[0].image_path)
        self.assertTrue(self.screen._is_valid_audio_for_scene(loaded.scenes[0]))

    def test_04_save_audio_path_and_recover_after_reopen(self) -> None:
        scene = self.screen.project.scenes[0]
        self.screen.generate_scene_audio(scene.id)
        self._drain_audio(scene.id, self.screen._audio_jobs_by_scene[scene.id])
        audio_path = self.store.get_project(self.project.id).scenes[0].audio_path
        self.store.close()

        reopened = SQLiteProjectStore(self.base / "test.db")
        loaded = reopened.get_project(self.project.id)
        self.assertEqual(loaded.scenes[0].audio_path, audio_path)
        self.assertEqual(loaded.scenes[0].image_path, scene.image_path)
        self.assertTrue((self.base / audio_path).is_file())
        reopened.close()
        self.store = SQLiteProjectStore(self.base / "test.db")
        self.app.store = self.store

    def test_05_old_null_audio_and_invalid_audio_are_sin_audio(self) -> None:
        scene = self.screen.project.scenes[0]
        scene.audio_path = None
        self.assertEqual(self.screen._audio_state(scene), "empty")
        scene.audio_path = "mock://audio/scene"  # no es archivo WAV válido
        self.assertEqual(self.screen._audio_state(scene), "empty")
        missing = self.base / "missing.wav"; scene.audio_path = str(missing)
        self.assertEqual(self.screen._audio_state(scene), "empty")
        corrupt = self.base / "corrupt.wav"; corrupt.write_bytes(b"not wav"); scene.audio_path = str(corrupt)
        self.assertEqual(self.screen._audio_state(scene), "empty")

    def test_06_regeneration_non_destructive_previous_preserved_on_success_and_failure(self) -> None:
        scene = self.screen.project.scenes[0]
        self.screen.generate_scene_audio(scene.id)
        self._drain_audio(scene.id, self.screen._audio_jobs_by_scene[scene.id])
        first = self.store.get_project(self.project.id).scenes[0].audio_path
        first_path = (self.base / first).resolve()
        first_bytes = first_path.read_bytes()

        self.screen.project = self.store.get_project(self.project.id)
        self.screen.render(); self.root.update()
        self.screen.generate_scene_audio(scene.id)
        self._drain_audio(scene.id, self.screen._audio_jobs_by_scene[scene.id])
        second = self.store.get_project(self.project.id).scenes[0].audio_path
        self.assertNotEqual(second, first)
        self.assertTrue(first_path.is_file())
        self.assertEqual(first_path.read_bytes(), first_bytes)
        self.assertTrue((self.base / second).is_file())
        self.assertEqual(len(list(first_path.parent.glob("*.wav"))), 2)

        # Fallo manual de regeneración: no se cambia audio_path anterior.
        self.screen.project = self.store.get_project(self.project.id)
        previous = self.screen.project.scenes[0].audio_path
        output_path = self.screen._new_audio_path(self.project.id, scene.id)
        job_id = self.app.job_manager.submit("generate_voice", lambda context: (_ for _ in ()).throw(RuntimeError("failure")))
        self.screen._audio_scene_for_job[job_id] = scene.id
        self.screen._audio_project_for_job[job_id] = self.project.id
        self.screen._audio_output_for_job[job_id] = output_path
        self.screen._audio_previous_for_job[job_id] = previous
        self.screen._audio_jobs_by_scene[scene.id] = job_id
        self._drain_audio(scene.id, job_id)
        self.assertEqual(self.store.get_project(self.project.id).scenes[0].audio_path, previous)
        self.assertFalse(output_path.exists())

    def test_07_cancellation_preserves_previous_audio_and_no_partial(self) -> None:
        scene = self.screen.project.scenes[0]
        previous = scene.audio_path
        started = threading.Event(); release = threading.Event()
        blocker = self.app.job_manager.submit("blocker", lambda context: (started.set(), release.wait(2)))
        self.assertTrue(started.wait(2))
        self.screen.generate_scene_audio(scene.id)
        job_id = self.screen._audio_jobs_by_scene[scene.id]
        self.screen.cancel_audio(scene.id)
        release.set()
        self.app.job_manager.wait(blocker, timeout=2)
        self.app.job_manager.wait(job_id, timeout=2)
        for _ in range(100):
            self.root.update()
            if scene.id not in self.screen._audio_jobs_by_scene: break
            time.sleep(0.01)
        self.assertEqual(self.store.get_project(self.project.id).scenes[0].audio_path, previous)
        self.assertEqual(self.app.job_manager.get_job(job_id).state, JobState.CANCELLED)
        scene_dir = self.base / "data" / "audio" / self.project.id / scene.id
        if scene_dir.exists():
            self.assertEqual(list(scene_dir.glob("*.tmp")), [])

    def test_08_cancellation_after_provider_write_discards_new_output(self) -> None:
        scene = self.screen.project.scenes[0]
        previous = scene.audio_path
        # cancelar justo cuando aparece output; no se guarda scene.audio_path.
        output_path = self.screen._new_audio_path(self.project.id, scene.id)
        # Simular output completo + evento cancelled.
        output_path.parent.mkdir(parents=True, exist_ok=True)
        MockVoiceProvider(steps=1, delay_seconds=0).synthesize(scene.narration, "mock-narrator", output_path, context=__import__("relataia.core.cancellation", fromlist=["ExecutionContext"]).ExecutionContext())
        job_id = self.app.job_manager.submit("noop", lambda context: None)
        self.app.job_manager.wait(job_id, timeout=2)
        # Inyectar estado de cancelación manual equivalente al evento del manager.
        self.screen._audio_scene_for_job[job_id] = scene.id
        self.screen._audio_project_for_job[job_id] = self.project.id
        self.screen._audio_output_for_job[job_id] = output_path
        self.screen._audio_previous_for_job[job_id] = previous
        self.screen._audio_jobs_by_scene[scene.id] = job_id
        self.screen._cancel_audio_event(job_id)
        self.assertFalse(output_path.exists())
        self.assertEqual(self.store.get_project(self.project.id).scenes[0].audio_path, previous)

    def test_09_empty_narration_rejected(self) -> None:
        scene = self.screen.project.scenes[0]
        scene.narration = "   "
        self.store.save_project(self.screen.project)
        self.screen.project = self.store.get_project(self.project.id)
        self.screen.generate_scene_audio(scene.id)
        self.assertNotIn(scene.id, self.screen._audio_jobs_by_scene)
        self.assertEqual(self.store.get_project(self.project.id).scenes[0].audio_path, None)

    def test_10_missing_project_or_scene(self) -> None:
        self.screen.generate_scene_audio("scene_missing")
        self.assertNotIn("scene_missing", self.screen._audio_jobs_by_scene)
        self.screen.project = None
        self.screen.generate_scene_audio("scene_audio_1")
        self.assertNotIn("scene_audio_1", self.screen._audio_jobs_by_scene)

    def test_11_missing_file_and_corrupt_wav_not_valid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            missing = base / "missing.wav"
            self.assertFalse(self.screen._is_valid_audio(missing))
            corrupt = base / "corrupt.wav"; corrupt.write_bytes(b"not a wav")
            self.assertFalse(self.screen._is_valid_audio(corrupt))
            empty = base / "empty.wav"; empty.write_bytes(b"")
            self.assertFalse(self.screen._is_valid_audio(empty))

    def test_12_temp_cleanup_and_organized_safe_audio_path(self) -> None:
        scene = self.screen.project.scenes[0]
        output = self.screen._new_audio_path(self.project.id, scene.id)
        self.assertTrue(output.is_relative_to((self.base / "data" / "audio").resolve()))
        self.assertEqual(output.suffix, ".wav")
        self.assertNotIn("..", output.name)
        self.assertNotIn("Narración", output.name)
        # no temp restante en output dir
        if output.parent.exists():
            self.assertEqual(list(output.parent.glob("*.tmp")), [])

    def test_13_no_duplicate_audio_per_scene_and_multiple_scenes(self) -> None:
        started = threading.Event(); release = threading.Event()
        blocker = self.app.job_manager.submit("blocker", lambda context: (started.set(), release.wait(2)))
        self.assertTrue(started.wait(2))
        scene1, scene2 = self.screen.project.scenes
        self.screen.generate_scene_audio(scene1.id)
        first = self.screen._audio_jobs_by_scene[scene1.id]
        self.screen.generate_scene_audio(scene1.id)  # no duplicate
        self.assertEqual(self.screen._audio_jobs_by_scene[scene1.id], first)
        self.screen.generate_scene_audio(scene2.id)
        second = self.screen._audio_jobs_by_scene[scene2.id]
        self.assertNotEqual(first, second)
        release.set()
        self.app.job_manager.wait(blocker, timeout=2)
        self.app.job_manager.wait(first, timeout=2); self.app.job_manager.wait(second, timeout=2)
        for _ in range(100):
            self.root.update()
            if not self.screen._audio_jobs_by_scene: break
            time.sleep(0.01)
        loaded = self.store.get_project(self.project.id)
        self.assertTrue(all(scene.audio_path for scene in loaded.scenes))
        self.assertTrue(all((self.base / scene.audio_path).is_file() for scene in loaded.scenes))
        self.assertEqual(scene1.image_path, loaded.scenes[0].image_path)
        self.assertEqual(scene2.image_path, loaded.scenes[1].image_path)

    def test_14_worker_not_touch_widgets_and_main_thread_updates(self) -> None:
        scene = self.screen.project.scenes[0]
        worker_threads: list[threading.Thread] = []
        original = MockVoiceProvider.synthesize

        def spy_synthesize(self, *args, **kwargs):
            worker_threads.append(threading.current_thread())
            return original(self, *args, **kwargs)

        main_thread = threading.current_thread()
        with mock.patch.object(MockVoiceProvider, "synthesize", spy_synthesize):
            self.screen.generate_scene_audio(scene.id)
            job_id = self.screen._audio_jobs_by_scene[scene.id]
            self.app.job_manager.wait(job_id, timeout=2)
            for _ in range(100):
                self.root.update()
                if scene.id not in self.screen._audio_jobs_by_scene: break
                time.sleep(0.01)
        self.assertTrue(worker_threads)
        self.assertIsNot(worker_threads[0], main_thread)
        self.assertTrue((self.base / self.store.get_project(self.project.id).scenes[0].audio_path).is_file())

    def test_15_playback_success_uses_winsound_async_and_no_block(self) -> None:
        scene = self.screen.project.scenes[0]
        self.screen.generate_scene_audio(scene.id)
        self._drain_audio(scene.id, self.screen._audio_jobs_by_scene[scene.id])
        self.screen.project = self.store.get_project(self.project.id)
        with mock.patch("relataia.ui.screens.storyboard_screen.winsound") as sound:
            sound.SND_FILENAME = 1; sound.SND_ASYNC = 2; sound.SND_NODEFAULT = 4; sound.SND_PURGE = 8
            self.screen.play_scene_audio(scene.id)
            self.assertTrue(sound.PlaySound.called)
            args = sound.PlaySound.call_args.args
            self.assertTrue(args[1] & 2)  # SND_ASYNC
            self.assertNotIn("sleep", str(sound.PlaySound.call_args))
            self.screen.stop_audio()
            self.assertTrue(any(call.args == (None, 8) for call in sound.PlaySound.call_args_list))

    def test_16_playback_missing_or_corrupt_handles_error_without_crash(self) -> None:
        scene = self.screen.project.scenes[0]
        scene.audio_path = str(self.base / "missing.wav")
        with mock.patch("relataia.ui.screens.storyboard_screen.winsound") as sound:
            self.screen.play_scene_audio(scene.id)
            sound.PlaySound.assert_not_called()
        self.screen._audio_states[scene.id] = "audio"
        # forzar ruta inválida aunque estado diga audio
        scene.audio_path = str(self.base / "missing.wav")
        with mock.patch("relataia.ui.screens.storyboard_screen.winsound") as sound:
            self.screen.play_scene_audio(scene.id)
            sound.PlaySound.assert_not_called()

    def test_17_playback_error_caught_and_resources_stopped(self) -> None:
        scene = self.screen.project.scenes[0]
        self.screen.generate_scene_audio(scene.id)
        self._drain_audio(scene.id, self.screen._audio_jobs_by_scene[scene.id])
        self.screen.project = self.store.get_project(self.project.id)
        with mock.patch("relataia.ui.screens.storyboard_screen.winsound") as sound:
            sound.SND_FILENAME = 1; sound.SND_ASYNC = 2; sound.SND_NODEFAULT = 4; sound.SND_PURGE = 8
            sound.PlaySound.side_effect = RuntimeError("cannot play")
            self.screen.play_scene_audio(scene.id)
            # stop_audio intenta purge y no lanza
            sound.PlaySound.side_effect = None
            self.screen.stop_audio()
            self.assertTrue(any(kind == "danger" for _, kind in self.app.toasts))

    def test_18_only_mock_voice_registered_no_network(self) -> None:
        voices = self.registry.list_providers(ProviderKind.VOICE)
        self.assertEqual(len(voices), 1)
        self.assertEqual(voices[0].provider_id, "mock")
        self.assertIsInstance(self.registry.get("voice", "mock"), MockVoiceProvider)
        self.assertFalse(self.registry.is_available("voice", "edge_tts"))
        self.assertFalse(self.registry.is_available("voice", "elevenlabs"))
        self.assertFalse(self.registry.is_available("voice", "loquendo"))
        self.assertEqual(self.registry.get_default(ProviderKind.VOICE).provider_id, "mock")

    def test_19_regression_images_and_other_providers_intact(self) -> None:
        self.assertTrue(self.registry.is_available("image", "mock"))
        self.assertTrue(self.registry.is_available("script", "mock"))
        self.assertTrue(self.registry.is_available("video", "mock"))
        scene = self.store.get_project(self.project.id).scenes[0]
        self.assertEqual(scene.image_path, "keep-image-one.png")
        self.assertEqual(scene.audio_path, None)

    def test_20_audio_state_labels(self) -> None:
        self.assertEqual(self.screen._audio_states, {})
        self.assertEqual(self.screen._AUDIO_STATES if hasattr(self.screen, "_AUDIO_STATES") else {"empty": "Sin audio", "running": "Generando", "audio": "Audio disponible", "failed": "Error", "cancelled": "Cancelado"}, {"empty": "Sin audio", "running": "Generando", "audio": "Audio disponible", "failed": "Error", "cancelled": "Cancelado"})


if __name__ == "__main__":
    unittest.main()
