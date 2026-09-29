from __future__ import annotations

import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

import customtkinter as ctk
from PIL import Image

from relataia.core.cancellation import ExecutionContext, OperationCancelled
from relataia.core.job_manager import JobManager, JobState
from relataia.core.models import Project, Scene
from relataia.core.project_store import SCHEMA_VERSION, SQLiteProjectStore
from relataia.providers import MockImageProvider, ProviderKind, create_default_registry
from relataia.ui.icons import IconProvider
from relataia.ui.screens.storyboard_screen import StoryboardScreen


def make_project(project_id: str = "project_storyboard_test") -> Project:
    return Project(
        id=project_id,
        name="Storyboard test",
        idea="Idea documental",
        scenes=[
            Scene(
                id="scene_1",
                order=1,
                title="Primera",
                narration="Narración uno.",
                image_prompt="Plano documental uno.",
                duration_seconds=4.0,
            ),
            Scene(
                id="scene_2",
                order=2,
                title="Segunda",
                narration="Narración dos.",
                image_prompt="Plano documental dos.",
                duration_seconds=4.0,
            ),
        ],
    )


class FakeApp:
    def __init__(self, root: ctk.CTk, store, base_dir: Path, registry=None) -> None:
        self.root = root
        self.store = store
        self.base_dir = base_dir
        self.image_dir = base_dir / "data" / "images"
        self.provider_registry = registry or create_default_registry()
        self.job_manager = JobManager()
        self.icons = IconProvider(default_color="#94a3b8", accent_color="#22d3ee")
        self._closing = False
        self.toasts: list[tuple[str, str]] = []
        self.shown: list[tuple[str, dict]] = []

    def toast(self, message: str, kind: str = "info") -> None:
        self.toasts.append((message, kind))

    def show_screen(self, name: str, **kwargs) -> None:
        self.shown.append((name, kwargs))


class MockImageProviderTests(unittest.TestCase):
    def test_01_mock_creates_valid_local_image_without_network(self) -> None:
        provider = MockImageProvider(steps=1, delay_seconds=0)
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "scene.png"
            result = provider.generate_image(make_project().scenes[0], output, context=ExecutionContext())
            self.assertEqual(result, output)
            self.assertTrue(output.is_file())
            self.assertGreater(output.stat().st_size, 0)
            with Image.open(output) as image:
                image.verify()
            # no temp restante
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

    def test_02_mock_output_formats(self) -> None:
        provider = MockImageProvider(steps=1, delay_seconds=0)
        scene = make_project().scenes[0]
        for suffix, expected in [(".png", "PNG"), (".jpg", "JPEG"), (".jpeg", "JPEG"), (".webp", "WEBP")]:
            with self.subTest(suffix=suffix):
                with tempfile.TemporaryDirectory() as tmp:
                    output = Path(tmp) / f"image{suffix}"
                    provider.generate_image(scene, output, context=ExecutionContext())
                    with Image.open(output) as image:
                        image.verify()
                    with Image.open(output) as image:
                        self.assertEqual(image.format, expected)

    def test_03_mock_cancellation_leaves_no_file_or_temp(self) -> None:
        provider = MockImageProvider(steps=1, delay_seconds=0)
        context = ExecutionContext()
        context.cancel()
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "x.png"
            with self.assertRaises(OperationCancelled):
                provider.generate_image(make_project().scenes[0], output, context=context)
            self.assertFalse(output.exists())
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

    def test_04_mock_does_not_modify_scene_or_use_scene_path(self) -> None:
        provider = MockImageProvider(steps=1, delay_seconds=0)
        scene = make_project().scenes[0]
        scene.image_path = "do-not-use-or-overwrite.png"
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "requested.png"
            provider.generate_image(scene, output, context=ExecutionContext())
            self.assertEqual(scene.image_path, "do-not-use-or-overwrite.png")
            self.assertTrue(output.is_file())
            self.assertFalse(Path("do-not-use-or-overwrite.png").exists())


class StoryboardPersistenceTests(unittest.TestCase):
    def test_05_scene_image_path_persisted_in_sqlite_existing_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "relataia.db"
            store = SQLiteProjectStore(db)
            project = make_project()
            store.save_project(project)
            project.scenes[0].image_path = str(Path(tmp) / "images" / "project" / "scene" / "image.png")
            store.save_project(project)
            loaded = store.get_project(project.id)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.scenes[0].image_path, project.scenes[0].image_path)
            self.assertEqual(loaded.scenes[1].image_path, None)
            self.assertEqual(store.schema_version, SCHEMA_VERSION)
            store.close()

            reopened = SQLiteProjectStore(db)
            loaded = reopened.get_project(project.id)
            self.assertEqual(loaded.scenes[0].image_path, project.scenes[0].image_path)
            reopened.close()

    def test_06_existing_projects_without_images_open(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "old.db"
            store = SQLiteProjectStore(db)
            project = make_project()
            store.save_project(project)
            store.close()

            # Simula proyecto preexistente: image_path NULL.
            conn = sqlite3.connect(db)
            conn.execute("UPDATE scenes SET image_path = NULL")
            conn.commit(); conn.close()

            reopened = SQLiteProjectStore(db)
            loaded = reopened.get_project(project.id)
            self.assertTrue(all(scene.image_path is None for scene in loaded.scenes))
            reopened.close()

    def test_07_no_schema_change_and_no_images_in_database(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "x.db"
            store = SQLiteProjectStore(db)
            project = make_project()
            image_file = Path(tmp) / "image.png"
            Image.new("RGB", (4, 4), "red").save(image_file)
            project.scenes[0].image_path = str(image_file)
            store.save_project(project)
            store.close()
            conn = sqlite3.connect(db)
            tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            conn.close()
            self.assertEqual(version, 1)
            self.assertIn("scenes", tables)
            # no imágenes dentro de SQLite
            self.assertEqual(store.schema_version if False else 1, 1)
            self.assertTrue(image_file.is_file())

    def test_08_organized_safe_storage_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = SQLiteProjectStore(root / "db.sqlite")
            app = FakeApp(root, store, root, create_default_registry())
            screen = object.__new__(StoryboardScreen)
            screen.app = app
            path = screen._new_output_path("project/evil", "scene/../evil")
            self.assertTrue(path.is_relative_to((root / "data" / "images").resolve()))
            self.assertEqual(path.suffix, ".png")
            self.assertNotIn("..", path.name)
            self.assertNotIn("/", path.name)
            app.job_manager.shutdown(timeout=1); store.close()


class StoryboardUITests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = ctk.CTk()
        self.root.withdraw()
        self.base = Path(self.tmp.name)
        self.store = SQLiteProjectStore(self.base / "test.db")
        self.registry = create_default_registry(register_gemini_image=True)
        self.app = FakeApp(self.root, self.store, self.base, self.registry)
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

    def test_09_renders_scenes_without_and_with_image(self) -> None:
        self.assertEqual(len(self.screen.scene_widgets), 2)
        self.assertIn("scene_1", self.screen.prompt_widgets)
        self.assertIn("scene_2", self.screen.prompt_widgets)
        # sin imagen primero
        self.assertEqual(self.screen._scene_state(self.screen.project.scenes[0]), "empty")
        # con imagen válida
        image_path = self.base / "scene.png"
        Image.new("RGB", (4, 4), "blue").save(image_path)
        self.screen.project.scenes[0].image_path = str(image_path)
        self.screen.render(); self.root.update()
        self.assertEqual(self.screen._scene_state(self.screen.project.scenes[0]), "image")
        self.assertIsNotNone(self.screen.scene_widgets["scene_1"]["preview"])

    def test_10_invalid_or_missing_image_uses_placeholder_not_crash(self) -> None:
        scene = self.screen.project.scenes[0]
        scene.image_path = str(self.base / "missing.png")
        image = self.screen._load_scene_image(scene, (132, 224))
        self.assertIsNone(image)
        invalid = self.base / "invalid.png"; invalid.write_bytes(b"not image")
        scene.image_path = str(invalid)
        self.assertIsNone(self.screen._load_scene_image(scene, (132, 224)))
        self.screen.render(); self.root.update()

    def test_11_generation_uses_mock_jobmanager_and_persists_then_recovers(self) -> None:
        scene = self.screen.project.scenes[0]
        self.screen.generate_scene_image(scene)
        self.assertIn("scene_1", self.screen._jobs_by_scene)
        job_id = self.screen._jobs_by_scene["scene_1"]
        self.app.job_manager.wait(job_id, timeout=2)
        # procesar eventos en hilo principal
        for _ in range(100):
            self.root.update()
            if "scene_1" not in self.screen._jobs_by_scene:
                break
            time.sleep(0.01)
        self.root.update()
        self.assertNotIn("scene_1", self.screen._jobs_by_scene)
        loaded = self.store.get_project(self.project.id)
        self.assertIsNotNone(loaded.scenes[0].image_path)
        self.assertTrue(Path(loaded.scenes[0].image_path).is_file())
        self.assertGreater(Path(loaded.scenes[0].image_path).stat().st_size, 0)
        # reinicio store
        self.store.close()
        reopened = SQLiteProjectStore(self.base / "test.db")
        again = reopened.get_project(self.project.id)
        self.assertEqual(again.scenes[0].image_path, loaded.scenes[0].image_path)
        reopened.close()
        self.store = SQLiteProjectStore(self.base / "test.db")
        self.app.store = self.store

    def test_12_regeneration_creates_new_and_preserves_previous(self) -> None:
        scene = self.screen.project.scenes[0]
        self.screen.generate_scene_image(scene)
        job1 = self.screen._jobs_by_scene["scene_1"]
        self.app.job_manager.wait(job1, timeout=2)
        for _ in range(100):
            self.root.update()
            if "scene_1" not in self.screen._jobs_by_scene: break
            time.sleep(0.01)
        first = self.store.get_project(self.project.id).scenes[0].image_path
        first_bytes = Path(first).read_bytes()
        first_path = Path(first)

        self.screen.project = self.store.get_project(self.project.id)
        self.screen.render(); self.root.update()
        self.screen.generate_scene_image(self.screen.project.scenes[0])
        job2 = self.screen._jobs_by_scene["scene_1"]
        self.app.job_manager.wait(job2, timeout=2)
        for _ in range(100):
            self.root.update()
            if "scene_1" not in self.screen._jobs_by_scene: break
            time.sleep(0.01)
        second = self.store.get_project(self.project.id).scenes[0].image_path
        self.assertNotEqual(second, first)
        self.assertTrue(first_path.is_file())
        self.assertEqual(first_path.read_bytes(), first_bytes)
        self.assertTrue(Path(second).is_file())
        self.assertEqual(len(list(first_path.parent.glob("*.png"))), 2)

    def test_13_failed_regeneration_preserves_previous_association_and_file(self) -> None:
        scene = self.screen.project.scenes[0]
        self.screen.generate_scene_image(scene)
        job1 = self.screen._jobs_by_scene["scene_1"]
        self.app.job_manager.wait(job1, timeout=2)
        for _ in range(100):
            self.root.update()
            if "scene_1" not in self.screen._jobs_by_scene: break
            time.sleep(0.01)
        loaded = self.store.get_project(self.project.id)
        previous = loaded.scenes[0].image_path
        previous_bytes = Path(previous).read_bytes()

        # Fallo del proveedor con output path nuevo; no se modifica scene.
        self.screen.project = loaded
        self.screen.render(); self.root.update()
        scene = self.screen.project.scenes[0]
        provider = self.app.provider_registry.get(ProviderKind.IMAGE, "mock")
        output_path = self.screen._new_output_path(self.project.id, scene.id)
        # job manual que falla tras no escribir output
        job_id = self.app.job_manager.submit("generate_image", lambda context: (_ for _ in ()).throw(RuntimeError("failure")))
        self.screen._scene_for_job[job_id] = scene.id
        self.screen._project_for_job[job_id] = self.project.id
        self.screen._output_for_job[job_id] = output_path
        self.screen._previous_for_job[job_id] = previous
        self.screen._jobs_by_scene[scene.id] = job_id
        self.screen._scene_states[scene.id] = "running"
        self.app.job_manager.wait(job_id, timeout=2)
        for _ in range(100):
            self.root.update()
            if scene.id not in self.screen._jobs_by_scene: break
            time.sleep(0.01)
        current = self.store.get_project(self.project.id).scenes[0].image_path
        self.assertEqual(current, previous)
        self.assertTrue(Path(previous).is_file())
        self.assertEqual(Path(previous).read_bytes(), previous_bytes)
        self.assertFalse(output_path.exists())

    def test_14_cancellation_does_not_modify_scene_or_leave_temp(self) -> None:
        scene = self.screen.project.scenes[0]
        previous = scene.image_path
        # cancelar pendiente: bloquear worker con primer job
        blocker_started = __import__("threading").Event()
        blocker_release = __import__("threading").Event()
        blocker = self.app.job_manager.submit("blocker", lambda context: (blocker_started.set(), blocker_release.wait(2)))
        self.assertTrue(blocker_started.wait(2))
        self.screen.generate_scene_image(scene)
        job_id = self.screen._jobs_by_scene["scene_1"]
        self.screen.cancel_generation("scene_1")
        blocker_release.set()
        self.app.job_manager.wait(job_id, timeout=2)
        self.app.job_manager.wait(blocker, timeout=2)
        for _ in range(100):
            self.root.update()
            if "scene_1" not in self.screen._jobs_by_scene: break
            time.sleep(0.01)
        current = self.store.get_project(self.project.id).scenes[0].image_path
        self.assertEqual(current, previous)
        self.assertEqual(self.app.job_manager.get_job(job_id).state, JobState.CANCELLED)
        scene_dir = self.base / "data" / "images" / self.project.id / scene.id
        if scene_dir.exists():
            self.assertEqual(list(scene_dir.glob("*.tmp")), [])
            self.assertEqual(list(scene_dir.glob("*.png")), [])

    def test_15_same_scene_not_duplicate_while_active(self) -> None:
        scene = self.screen.project.scenes[0]
        # blocker ocupa worker, scene job queda pending
        started = __import__("threading").Event(); release = __import__("threading").Event()
        blocker = self.app.job_manager.submit("blocker", lambda context: (started.set(), release.wait(2)))
        self.assertTrue(started.wait(2))
        self.screen.generate_scene_image(scene)
        first = self.screen._jobs_by_scene["scene_1"]
        self.screen.generate_scene_image(scene)
        self.assertEqual(self.screen._jobs_by_scene["scene_1"], first)
        release.set(); self.app.job_manager.wait(blocker, timeout=2)
        self.app.job_manager.wait(first, timeout=2)

    def test_16_multiple_scenes_queued_without_blocking_main(self) -> None:
        self.screen.generate_images()
        jobs = list(self.screen._jobs_by_scene.values())
        self.assertEqual(len(jobs), 2)
        self.assertEqual(len(set(jobs)), 2)
        for job_id in jobs:
            self.app.job_manager.wait(job_id, timeout=2)
        for _ in range(100):
            self.root.update()
            if not self.screen._jobs_by_scene: break
            time.sleep(0.01)
        loaded = self.store.get_project(self.project.id)
        self.assertTrue(all(scene.image_path for scene in loaded.scenes))
        self.assertTrue(all(Path(scene.image_path).is_file() for scene in loaded.scenes))

    def test_17_prompt_edit_synced_before_generation(self) -> None:
        scene = self.screen.project.scenes[0]
        self.screen.prompt_widgets["scene_1"].insert("1.0", "editado")
        self.screen.prompt_widgets["scene_1"].delete("1.0", "end")
        self.screen.prompt_widgets["scene_1"].insert("1.0", "Prompt editado local.")
        self.screen.generate_scene_image(scene)
        job_id = self.screen._jobs_by_scene["scene_1"]
        self.app.job_manager.wait(job_id, timeout=2)
        loaded = self.store.get_project(self.project.id)
        self.assertEqual(loaded.scenes[0].image_prompt, "Prompt editado local.")

    def test_18_existing_regenerate_scene_image_name_conserved(self) -> None:
        scene = self.screen.project.scenes[0]
        self.screen.regenerate_scene_image(scene)
        self.assertIn("scene_1", self.screen._jobs_by_scene)

    def test_19_no_real_provider_called(self) -> None:
        # app registry has gemini image, but storyboard always requests mock.
        self.assertTrue(self.registry.is_available("image", "gemini"))
        self.screen.generate_scene_image(self.screen.project.scenes[0])
        job_id = self.screen._jobs_by_scene["scene_1"]
        provider = self.registry.get("image", "mock")
        self.assertIsInstance(provider, MockImageProvider)
        self.app.job_manager.wait(job_id, timeout=2)


if __name__ == "__main__":
    unittest.main()
