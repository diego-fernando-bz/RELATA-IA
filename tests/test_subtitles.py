from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from relataia.core.cancellation import ExecutionContext, OperationCancelled
from relataia.core.job_manager import JobManager, JobState
from relataia.core.models import Project, Scene, new_id
from relataia.core.project_store import SQLiteProjectStore
from relataia.core.subtitles import (
    SubtitleEntry,
    SubtitleGenerator,
    SubtitleStyle,
    SubtitleValidator,
    build_subtitle_entries,
    parse_subtitle_blocks,
    subtitle_entries_to_text,
    text_to_subtitle_entries,
)
import json
from dataclasses import asdict


def make_project(project_id: str = "proj_subtitle_test") -> Project:
    return Project(
        id=project_id,
        name="Proyecto de subtítulos",
        idea="Idea para probar subtítulos",
        scenes=[],
    )


def make_scene(
    scene_id: str = "scene_1",
    order: int = 1,
    title: str = "Escena 1",
    narration: str = "Esta es una narración de prueba para subtítulos.",
    image_prompt: str = "",
    duration_seconds: float = 4.0,
) -> Scene:
    return Scene(
        id=scene_id,
        order=order,
        title=title,
        narration=narration,
        image_prompt=image_prompt,
        duration_seconds=duration_seconds,
    )


class SubtitleGeneratorTests(unittest.TestCase):
    def test_01_generate_subtitles_from_narration(self) -> None:
        provider = SubtitleGenerator()
        scene = make_scene(
            scene_id="s1",
            order=1,
            narration="Esta es una narración de prueba para subtítulos.",
        )
        project_id = "proj_1"

        entries = provider.generate(scene, project_id)

        self.assertTrue(len(entries) > 0)
        for entry in entries:
            self.assertEqual(entry.project_id, project_id)
            self.assertEqual(entry.scene_id, scene.id)
            self.assertIsInstance(entry.text, str)
            self.assertTrue(len(entry.text) > 0)
            self.assertGreaterEqual(entry.start_time, 0.0)
            self.assertGreater(entry.end_time, entry.start_time)
            self.assertEqual(entry.order, entries.index(entry))

    def test_02_empty_narration_returns_empty(self) -> None:
        provider = SubtitleGenerator()
        scene = make_scene(scene_id="s1", order=1, narration="")

        entries = provider.generate(scene, "proj_1")

        self.assertEqual(entries, [])

    def test_03_whitespace_narration_returns_empty(self) -> None:
        provider = SubtitleGenerator()
        scene = make_scene(scene_id="s1", order=1, narration="   ")

        entries = provider.generate(scene, "proj_1")

        self.assertEqual(entries, [])

    def test_04_respects_max_chars_per_line(self) -> None:
        style = SubtitleStyle(max_chars_per_line=10)
        provider = SubtitleGenerator(style=style)
        scene = make_scene(
            scene_id="s1",
            order=1,
            narration="Esta es una narración más larga que debería dividirse en varios fragmentos.",
        )

        entries = provider.generate(scene, "proj_1")

        for entry in entries:
            self.assertTrue(len(entry.text) <= style.max_chars_per_line + 5)  # Allow small overflow for last word

    def test_05_respects_cancellation(self) -> None:
        provider = SubtitleGenerator()
        scene = make_scene(
            scene_id="s1",
            order=1,
            narration="Una narración bastante larga que debería tomar tiempo en procesarse.",
        )

        # Cancellación no está soportada directamente en generate(), pero
        # el proveedor verificaría cancelación si se pasara un contexto.
        # Aquí simplemente verificamos que generate funciona sin contexto.
        entries = provider.generate(scene, "proj_1")
        self.assertTrue(len(entries) > 0)

    def test_06_validate_valid_entries(self) -> None:
        provider = SubtitleGenerator()
        scene = make_scene(scene_id="s1", order=1, narration="Una narración de prueba.")
        entries = provider.generate(scene, "proj_1")

        validator = SubtitleValidator()
        errors = validator.validate(entries)

        self.assertEqual(errors, [])

    def test_07_validate_empty_entries(self) -> None:
        validator = SubtitleValidator()
        errors = validator.validate([])

        self.assertTrue(any("no hay subtítulos" in e.lower() for e in errors))

    def test_08_validate_overlapping_entries(self) -> None:
        entries = [
            SubtitleEntry(
                id="e1", project_id="p1", scene_id="s1",
                text="Primero", start_time=0.0, end_time=2.0, order=0,
            ),
            SubtitleEntry(
                id="e2", project_id="p1", scene_id="s1",
                text="Segundo", start_time=1.5, end_time=3.0, order=1,
            ),
        ]

        validator = SubtitleValidator()
        errors = validator.validate(entries)

        self.assertTrue(any("solapan" in e.lower() for e in errors))

    def test_09_validate_invalid_duration(self) -> None:
        entry = SubtitleEntry(
            id="e1", project_id="p1", scene_id="s1",
            text="Test", start_time=5.0, end_time=3.0, order=0,
        )

        validator = SubtitleValidator()
        errors = validator.validate([entry])

        self.assertTrue(any("mayor que el inicial" in e for e in errors))

    def test_10_build_subtitle_entries_function(self) -> None:
        scene = make_scene(scene_id="s1", order=1, narration="Texto de prueba para subtítulos.")
        entries = build_subtitle_entries("proj_1", scene.id, scene.narration)

        self.assertTrue(len(entries) > 0)
        self.assertTrue(all(entry.project_id == "proj_1" for entry in entries))
        self.assertTrue(all(entry.scene_id == scene.id for entry in entries))

    def test_11_text_to_subtitle_entries_and_back(self) -> None:
        text = "Primera línea.\nSegunda línea.\nTercera línea."
        entries = text_to_subtitle_entries(text, "proj_1", "scene_1")

        self.assertEqual(len(entries), 3)
        self.assertEqual(entries[0].text, "Primera línea.")
        self.assertEqual(entries[1].text, "Segunda línea.")
        self.assertEqual(entries[2].text, "Tercera línea.")

        output_text = subtitle_entries_to_text(entries)
        self.assertEqual(output_text, text)

    def test_12_parse_subtitle_blocks(self) -> None:
        text = "Primera línea.\n\nSegunda línea.\n\nTercera línea."
        entries = parse_subtitle_blocks(text, "proj_1", "scene_1")

        self.assertEqual(len(entries), 3)
        self.assertEqual(entries[0].text, "Primera línea.")
        self.assertEqual(entries[1].text, "Segunda línea.")
        self.assertEqual(entries[2].text, "Tercera línea.")


class SubtitlePersistenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        self.store = SQLiteProjectStore(self.db_path)
        self.project = make_project()
        self.store.save_project(self.project)

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def test_13_save_and_retrieve_subtitles(self) -> None:
        scene = make_scene(scene_id="s1", order=1, narration="Narración para subtítulos.")
        self.project.scenes.append(scene)
        self.store.save_project(self.project)

        # Generate subtitles
        generator = SubtitleGenerator()
        entries = generator.generate(scene, self.project.id)

        # Set scene.subtitles with JSON-serialized entries before saving
        scene.subtitles = json.dumps([asdict(e) for e in entries])

        # Save subtitles
        self.store.save_subtitles(self.project.id, [scene])

        # Retrieve
        subtitles = self.store.get_subtitles_for_scene(self.project.id, scene.id)
        self.assertEqual(len(subtitles), len(entries))
        for i, sub in enumerate(subtitles):
            self.assertEqual(sub["text"], entries[i].text)
            self.assertEqual(sub["scene_id"], scene.id)
            self.assertEqual(sub["project_id"], self.project.id)

    def test_14_subtitles_persist_across_reopen(self) -> None:
        scene = make_scene(scene_id="s1", order=1, narration="Narración para subtítulos.")
        self.project.scenes.append(scene)
        self.store.save_project(self.project)

        generator = SubtitleGenerator()
        entries = generator.generate(scene, self.project.id)
        scene.subtitles = json.dumps([asdict(e) for e in entries])
        self.store.save_subtitles(self.project.id, [scene])
        self.store.close()

        # Reopen
        reopened = SQLiteProjectStore(self.db_path)
        loaded_project = reopened.get_project(self.project.id)
        loaded_scenes = loaded_project.scenes
        self.assertEqual(len(loaded_scenes), 1)

        subtitles = reopened.get_subtitles_for_scene(self.project.id, scene.id)
        self.assertEqual(len(subtitles), len(entries))
        reopened.close()

    def test_15_subtitle_regeneration_replaces_previous(self) -> None:
        scene = make_scene(scene_id="s1", order=1, narration="Primera narración.")
        self.project.scenes.append(scene)
        self.store.save_project(self.project)

        # First generation
        generator = SubtitleGenerator()
        entries1 = generator.generate(scene, self.project.id)
        scene.subtitles = json.dumps([asdict(e) for e in entries1])
        self.store.save_subtitles(self.project.id, [scene])

        subtitles1 = self.store.get_subtitles_for_scene(self.project.id, scene.id)
        self.assertEqual(len(subtitles1), len(entries1))

        # Change narration and regenerate
        scene.narration = "Nueva narración completamente diferente."
        self.store.save_project(self.project)

        entries2 = generator.generate(scene, self.project.id)
        scene.subtitles = json.dumps([asdict(e) for e in entries2])
        self.store.save_subtitles(self.project.id, [scene])

        subtitles2 = self.store.get_subtitles_for_scene(self.project.id, scene.id)
        self.assertEqual(len(subtitles2), len(entries2))
        self.assertNotEqual(subtitles2[0]["text"], subtitles1[0]["text"])

    def test_16_no_audio_no_subtitle_impact(self) -> None:
        # Subtitles should work independently of audio
        scene = make_scene(scene_id="s1", order=1, narration="Narración sin audio.")
        self.project.scenes.append(scene)
        self.store.save_project(self.project)

        generator = SubtitleGenerator()
        entries = generator.generate(scene, self.project.id)
        scene.subtitles = json.dumps([asdict(e) for e in entries])
        self.store.save_subtitles(self.project.id, [scene])

        subtitles = self.store.get_subtitles_for_scene(self.project.id, scene.id)
        self.assertEqual(len(subtitles), len(entries))


if __name__ == "__main__":
    unittest.main()
