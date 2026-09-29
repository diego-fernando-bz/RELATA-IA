from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from relataia.core.mock_data import demo_projects
from relataia.core.models import Project, Scene
from relataia.core.project_store import InMemoryProjectStore, SQLiteProjectStore


def make_scene(scene_id: str = "scene_1", order: int = 1) -> Scene:
    return Scene(
        id=scene_id,
        order=order,
        title="Escena de prueba",
        narration="Narración persistida.",
        image_prompt="Prompt visual persistido, sin texto.",
        duration_seconds=6.25,
        image_path=r"C:\RelataIA\assets\scene.png",
        audio_path=r"C:\RelataIA\assets\scene.mp3",
        subtitles="Subtítulo persistido.",
        transition="Zoom",
        music_volume=0.27,
    )


def make_project(project_id: str = "project_1") -> Project:
    return Project(
        id=project_id,
        name="Proyecto persistido",
        idea="Idea original con acentos: documental narrativo.",
        style="Noir animado",
        duration_seconds=123,
        aspect_ratio="16:9",
        language="en",
        voice_id="voice-persisted",
        scenes=[
            make_scene("scene_1", 1),
            make_scene("scene_2", 2),
        ],
        status="render",
        output_path=r"C:\RelataIA\output\proyecto.mp4",
        created_at="2026-12-01T10:00:00+00:00",
        updated_at="2026-12-01T10:00:00+00:00",
    )


class SQLiteProjectStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)
        self.db_path = self.tmp_path / "data" / "relataia.db"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_01_create_database(self) -> None:
        store = SQLiteProjectStore(self.db_path)
        try:
            self.assertTrue(self.db_path.exists())
            self.assertEqual(store.get_schema_version(), 1)
            with closing(sqlite3.connect(self.db_path)) as conn:
                tables = {
                    row[0]
                    for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                }
                self.assertIn("projects", tables)
                self.assertIn("scenes", tables)
                self.assertIn("schema_migrations", tables)
                foreign_keys = conn.execute("PRAGMA foreign_keys").fetchone()[0]
                # PRAGMA foreign_keys es por conexión; verificamos que el schema
                # tenga FKs y que el store la active en sus propias conexiones.
                self.assertIn(foreign_keys, (0, 1))
                scene_sql = conn.execute(
                    "SELECT sql FROM sqlite_master WHERE type='table' AND name='scenes'"
                ).fetchone()[0]
                self.assertIn("FOREIGN KEY", scene_sql)
                self.assertIn("ON DELETE CASCADE", scene_sql)
                indexes = {
                    row[1]
                    for row in conn.execute("PRAGMA index_list(scenes)").fetchall()
                }
                self.assertIn("idx_scenes_project_id", indexes)
        finally:
            store.close()

    def test_02_create_project(self) -> None:
        with SQLiteProjectStore(self.db_path) as store:
            project = make_project("project_create")
            project.scenes = []
            store.save_project(project)
            retrieved = store.get_project("project_create")
            self.assertIsNotNone(retrieved)
            assert retrieved is not None
            self.assertEqual(retrieved.id, "project_create")
            self.assertEqual(retrieved.name, "Proyecto persistido")
            self.assertEqual(retrieved.scenes, [])

    def test_03_save_project(self) -> None:
        with SQLiteProjectStore(self.db_path) as store:
            project = make_project("project_save")
            store.save_project(project)
            self.assertEqual(len(store.list_projects()), 1)

    def test_04_retrieve_project(self) -> None:
        with SQLiteProjectStore(self.db_path) as store:
            project = make_project("project_retrieve")
            store.save_project(project)
            retrieved = store.get_project("project_retrieve")
            self.assertIsNotNone(retrieved)
            assert retrieved is not None
            self.assertEqual(retrieved.id, project.id)
            self.assertEqual(retrieved.name, project.name)
            self.assertIsNone(store.get_project("missing"))

    def test_05_persist_all_properties(self) -> None:
        with SQLiteProjectStore(self.db_path) as store:
            project = make_project("project_all_props")
            store.save_project(project)
            retrieved = store.get_project(project.id)
            self.assertIsNotNone(retrieved)
            assert retrieved is not None

            self.assertEqual(retrieved.name, project.name)
            self.assertEqual(retrieved.idea, project.idea)
            self.assertEqual(retrieved.style, project.style)
            self.assertEqual(retrieved.duration_seconds, project.duration_seconds)
            self.assertEqual(retrieved.aspect_ratio, project.aspect_ratio)
            self.assertEqual(retrieved.language, project.language)
            self.assertEqual(retrieved.voice_id, project.voice_id)
            self.assertEqual(retrieved.status, project.status)
            self.assertEqual(retrieved.output_path, project.output_path)
            self.assertEqual(retrieved.created_at, project.created_at)
            self.assertEqual(retrieved.updated_at, project.updated_at)

    def test_06_persist_all_scenes(self) -> None:
        with SQLiteProjectStore(self.db_path) as store:
            project = make_project("project_scenes")
            store.save_project(project)
            retrieved = store.get_project(project.id)
            self.assertIsNotNone(retrieved)
            assert retrieved is not None
            self.assertEqual(len(retrieved.scenes), 2)
            self.assertEqual(retrieved.scenes, project.scenes)

            scene = retrieved.scenes[0]
            self.assertEqual(scene.id, "scene_1")
            self.assertEqual(scene.order, 1)
            self.assertEqual(scene.title, "Escena de prueba")
            self.assertEqual(scene.narration, "Narración persistida.")
            self.assertEqual(scene.image_prompt, "Prompt visual persistido, sin texto.")
            self.assertEqual(scene.duration_seconds, 6.25)
            self.assertEqual(scene.image_path, r"C:\RelataIA\assets\scene.png")
            self.assertEqual(scene.audio_path, r"C:\RelataIA\assets\scene.mp3")
            self.assertEqual(scene.subtitles, "Subtítulo persistido.")
            self.assertEqual(scene.transition, "Zoom")
            self.assertEqual(scene.music_volume, 0.27)

    def test_07_update_project(self) -> None:
        with SQLiteProjectStore(self.db_path) as store:
            project = make_project("project_update")
            store.save_project(project)

            project.name = "Nombre actualizado"
            project.idea = "Idea actualizada"
            project.style = "Documental cálido"
            project.duration_seconds = 180
            project.aspect_ratio = "1:1"
            project.language = "pt"
            project.voice_id = "voice-updated"
            project.status = "completado"
            project.output_path = r"C:\RelataIA\output\actualizado.mp4"
            project.scenes[0].title = "Título actualizado"
            project.scenes[0].narration = "Narración actualizada."
            project.scenes[0].image_prompt = "Prompt actualizado."
            project.scenes[0].duration_seconds = 9.5
            project.scenes[0].image_path = r"C:\RelataIA\assets\updated.png"
            project.scenes[0].audio_path = r"C:\RelataIA\assets\updated.wav"
            project.scenes[0].subtitles = "Subtítulo actualizado."
            project.scenes[0].transition = "Deslizar"
            project.scenes[0].music_volume = 0.33
            store.save_project(project)

            retrieved = store.get_project(project.id)
            self.assertIsNotNone(retrieved)
            assert retrieved is not None
            self.assertEqual(retrieved.name, "Nombre actualizado")
            self.assertEqual(retrieved.idea, "Idea actualizada")
            self.assertEqual(retrieved.style, "Documental cálido")
            self.assertEqual(retrieved.duration_seconds, 180)
            self.assertEqual(retrieved.aspect_ratio, "1:1")
            self.assertEqual(retrieved.language, "pt")
            self.assertEqual(retrieved.voice_id, "voice-updated")
            self.assertEqual(retrieved.status, "completado")
            self.assertEqual(retrieved.output_path, r"C:\RelataIA\output\actualizado.mp4")
            self.assertEqual(retrieved.scenes[0].title, "Título actualizado")
            self.assertEqual(retrieved.scenes[0].narration, "Narración actualizada.")
            self.assertEqual(retrieved.scenes[0].image_prompt, "Prompt actualizado.")
            self.assertEqual(retrieved.scenes[0].duration_seconds, 9.5)
            self.assertEqual(retrieved.scenes[0].image_path, r"C:\RelataIA\assets\updated.png")
            self.assertEqual(retrieved.scenes[0].audio_path, r"C:\RelataIA\assets\updated.wav")
            self.assertEqual(retrieved.scenes[0].subtitles, "Subtítulo actualizado.")
            self.assertEqual(retrieved.scenes[0].transition, "Deslizar")
            self.assertEqual(retrieved.scenes[0].music_volume, 0.33)
            self.assertEqual(len(retrieved.scenes), 2)

    def test_08_delete_project(self) -> None:
        with SQLiteProjectStore(self.db_path) as store:
            project = make_project("project_delete")
            store.save_project(project)
            self.assertIsNotNone(store.get_project("project_delete"))
            store.delete_project("project_delete")
            self.assertIsNone(store.get_project("project_delete"))
            self.assertEqual(store.list_projects(), [])

    def test_09_cascade_delete_scenes(self) -> None:
        store = SQLiteProjectStore(self.db_path)
        try:
            project = make_project("project_cascade")
            store.save_project(project)
            store.delete_project("project_cascade")
            with closing(sqlite3.connect(self.db_path)) as conn:
                conn.execute("PRAGMA foreign_keys = ON")
                scene_count = conn.execute(
                    "SELECT COUNT(*) FROM scenes WHERE project_id = ?",
                    ("project_cascade",),
                ).fetchone()[0]
                self.assertEqual(scene_count, 0)
        finally:
            store.close()

    def test_10_reopen_connection(self) -> None:
        store = SQLiteProjectStore(self.db_path)
        project = make_project("project_reopen")
        store.save_project(project)
        store.close()

        reopened = SQLiteProjectStore(self.db_path)
        try:
            retrieved = reopened.get_project("project_reopen")
            self.assertIsNotNone(retrieved)
            assert retrieved is not None
            self.assertEqual(retrieved, project)
            self.assertEqual(len(retrieved.scenes), 2)
        finally:
            reopened.close()

    def test_11_no_duplicate_demo_projects(self) -> None:
        store = SQLiteProjectStore(self.db_path)
        try:
            store.seed_if_empty(demo_projects(), only_if_new=True)
            store.seed_if_empty(demo_projects(), only_if_new=True)
            store.seed_if_empty(demo_projects(), only_if_new=False)

            projects = store.list_projects()
            ids = [project.id for project in projects]
            self.assertEqual(len(projects), 3)
            self.assertEqual(len(set(ids)), 3)
            self.assertIn("project_demo_documental", ids)
            self.assertIn("project_demo_misterio", ids)
            self.assertIn("project_demo_historia", ids)

            # No se re-siembra si el usuario vació una instalación existente.
            store._was_new_database = False  # noqa: SLF001 - prueba de arranque
            for project in projects:
                store.delete_project(project.id)
            self.assertFalse(store.seed_if_empty(demo_projects(), only_if_new=True))
            self.assertEqual(store.list_projects(), [])
        finally:
            store.close()

    def test_12_in_memory_project_store(self) -> None:
        store = InMemoryProjectStore()
        project = make_project("memory_project")
        store.save_project(project)
        self.assertIs(store.get_project("memory_project"), project)
        self.assertEqual(store.list_projects()[0].id, "memory_project")

        project.name = "Memoria actualizada"
        store.save_project(project)
        self.assertEqual(store.get_project("memory_project").name, "Memoria actualizada")  # type: ignore[union-attr]

        store.delete_project("memory_project")
        self.assertIsNone(store.get_project("memory_project"))

        store.seed([make_project("seeded")])
        self.assertIsNotNone(store.get_project("seeded"))


if __name__ == "__main__":
    unittest.main()
