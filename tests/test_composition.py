from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from relataia.core.composition import (
    Composition,
    CompositionBuilder,
    CompositionError,
    CompositionValidator,
    VideoProfile,
    build_composition,
    validate_composition,
)
from relataia.core.models import Project, Scene


def make_scene(
    scene_id: str = "scene_1",
    order: int = 1,
    title: str = "Escena 1",
    narration: str = "Narración de prueba.",
    image_prompt: str = "Imagen de prueba.",
    duration_seconds: float = 4.0,
    image_path: str | None = None,
    audio_path: str | None = None,
    subtitles: str = "Subtítulo.",
    transition: str = "Fundido",
    music_volume: float = 0.18,
) -> Scene:
    return Scene(
        id=scene_id,
        order=order,
        title=title,
        narration=narration,
        image_prompt=image_prompt,
        duration_seconds=duration_seconds,
        image_path=image_path,
        audio_path=audio_path,
        subtitles=subtitles,
        transition=transition,
        music_volume=music_volume,
    )


def make_project(
    project_id: str = "proj_1",
    name: str = "Proyecto de prueba",
    idea: str = "Idea de prueba.",
    scenes: list[Scene] | None = None,
    duration_seconds: int = 45,
) -> Project:
    return Project(
        id=project_id,
        name=name,
        idea=idea,
        scenes=scenes or [],
        duration_seconds=duration_seconds,
    )


class CompositionBuilderTests(unittest.TestCase):
    def test_01_build_composition_from_project(self) -> None:
        scene1 = make_scene(scene_id="s1", order=1, title="Escena 1", duration_seconds=4.0)
        scene2 = make_scene(scene_id="s2", order=2, title="Escena 2", duration_seconds=5.0)
        project = make_project(scenes=[scene1, scene2], duration_seconds=45)

        builder = CompositionBuilder()
        composition = builder.build(project)

        self.assertEqual(composition.project_id, project.id)
        self.assertEqual(composition.project_name, project.name)
        self.assertEqual(len(composition.scenes), 2)
        self.assertEqual(composition.scenes[0].order, 1)
        self.assertEqual(composition.scenes[1].order, 2)
        self.assertEqual(composition.total_duration_seconds, 9.0)
        self.assertEqual(composition.status, "ready")
        self.assertIsNone(composition.error_message)
        self.assertEqual(composition.profile.width, 1080)
        self.assertEqual(composition.profile.height, 1920)
        self.assertEqual(composition.profile.aspect_ratio, "9:16")
        self.assertEqual(composition.profile.fps, 30.0)

    def test_02_build_uses_audio_duration_when_available(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            audio_file = Path(tmp) / "audio.wav"
            import wave

            with wave.open(str(audio_file), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(8000)
                wav.writeframes(b"\x00\x00" * 8000)  # 1 second of silence

            scene = make_scene(scene_id="s1", order=1, title="Con audio", audio_path=str(audio_file))
            project = make_project(scenes=[scene], duration_seconds=45)

            builder = CompositionBuilder()
            composition = builder.build(project)

            self.assertEqual(composition.scenes[0].duration_seconds, 1.0)
            self.assertEqual(composition.total_duration_seconds, 1.0)

    def test_03_build_uses_project_duration_when_no_audio(self) -> None:
        scene = make_scene(scene_id="s1", order=1, title="Sin audio", duration_seconds=0.0)
        project = make_project(scenes=[scene], duration_seconds=30)

        builder = CompositionBuilder()
        composition = builder.build(project)

        # 30 seconds / 1 scene = 30 seconds
        self.assertEqual(composition.scenes[0].duration_seconds, 30.0)
        self.assertEqual(composition.total_duration_seconds, 30.0)

    def test_04_build_uses_default_duration_when_no_audio_or_project_duration(self) -> None:
        scene = make_scene(scene_id="s1", order=1, title="Sin nada", duration_seconds=0.0)
        project = make_project(scenes=[scene], duration_seconds=0)

        builder = CompositionBuilder()
        composition = builder.build(project)

        self.assertEqual(composition.scenes[0].duration_seconds, 4.0)

    def test_05_build_with_custom_profile(self) -> None:
        project = make_project(scenes=[make_scene()])
        profile = VideoProfile(width=1920, height=1080, aspect_ratio="16:9", orientation="horizontal", fps=60.0)

        builder = CompositionBuilder()
        composition = builder.build(project, profile=profile)

        self.assertEqual(composition.profile.width, 1920)
        self.assertEqual(composition.profile.height, 1080)
        self.assertEqual(composition.profile.aspect_ratio, "16:9")
        self.assertEqual(composition.profile.orientation, "horizontal")
        self.assertEqual(composition.profile.fps, 60.0)

    def test_06_build_preserves_scene_order(self) -> None:
        scenes = [
            make_scene(scene_id="s3", order=3, title="Tercera"),
            make_scene(scene_id="s1", order=1, title="Primera"),
            make_scene(scene_id="s2", order=2, title="Segunda"),
        ]
        project = make_project(scenes=scenes)

        builder = CompositionBuilder()
        composition = builder.build(project)

        self.assertEqual([s.order for s in composition.scenes], [1, 2, 3])
        self.assertEqual([s.title for s in composition.scenes], ["Primera", "Segunda", "Tercera"])


class CompositionValidatorTests(unittest.TestCase):
    def test_07_valid_composition_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            image_file = Path(tmp) / "img.png"
            import PIL.Image as PILImage

            PILImage.new("RGB", (100, 100), color="red").save(image_file)

            scene = make_scene(scene_id="s1", order=1, image_path=str(image_file))
            project = make_project(scenes=[scene])
            builder = CompositionBuilder()
            composition = builder.build(project)

            validator = CompositionValidator()
            errors = validator.validate(composition)

            self.assertEqual(errors, [])

    def test_08_missing_image_is_error(self) -> None:
        scene = make_scene(scene_id="s1", order=1, image_path="/nonexistent/image.png")
        project = make_project(scenes=[scene])

        builder = CompositionBuilder()
        composition = builder.build(project)

        validator = CompositionValidator()
        errors = validator.validate(composition)

        self.assertTrue(any("imagen no existe" in e for e in errors))

    def test_09_corrupt_image_is_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            corrupt = Path(tmp) / "corrupt.png"
            corrupt.write_bytes(b"not an image")

            scene = make_scene(scene_id="s1", order=1, image_path=str(corrupt))
            project = make_project(scenes=[scene])

            builder = CompositionBuilder()
            composition = builder.build(project)

            validator = CompositionValidator()
            errors = validator.validate(composition)

            self.assertTrue(any("imagen no es válida" in e for e in errors))

    def test_10_missing_audio_is_error(self) -> None:
        scene = make_scene(scene_id="s1", order=1, audio_path="/nonexistent/audio.wav")
        project = make_project(scenes=[scene])

        builder = CompositionBuilder()
        composition = builder.build(project)

        validator = CompositionValidator()
        errors = validator.validate(composition)

        self.assertTrue(any("audio no existe" in e for e in errors))

    def test_11_invalid_duration_is_error(self) -> None:
        # El builder siempre produce duración positiva, así que testamos el
        # validador directamente con una composición construida manualmente.
        scene = make_scene(scene_id="s1", order=1, duration_seconds=-1.0)
        composition = Composition(
            project_id="p1",
            project_name="Proyecto",
            profile=VideoProfile(),
            scenes=[scene],
            total_duration_seconds=-1.0,
            status="ready",
        )

        validator = CompositionValidator()
        errors = validator.validate(composition)

        self.assertTrue(any("duración inválida" in e for e in errors))

    def test_12_empty_scenes_is_error(self) -> None:
        project = make_project(scenes=[])

        builder = CompositionBuilder()
        composition = builder.build(project)

        validator = CompositionValidator()
        errors = validator.validate(composition)

        self.assertTrue(any("no tiene escenas" in e for e in errors))

    def test_13_invalid_profile_is_error(self) -> None:
        project = make_project(scenes=[make_scene()])
        profile = VideoProfile(width=0, height=1920, aspect_ratio="9:16", orientation="vertical", fps=30.0)

        builder = CompositionBuilder()
        with self.assertRaises(CompositionError):
            builder.build(project, profile=profile)

        # También probar que el validador lo detecta si la composición ya existe
        scene = make_scene()
        composition = Composition(
            project_id="p1",
            project_name="Proyecto",
            profile=profile,
            scenes=[scene],
            total_duration_seconds=4.0,
            status="ready",
        )

        validator = CompositionValidator()
        errors = validator.validate(composition)

        self.assertTrue(any("perfil de salida no es válido" in e for e in errors))


class BuildCompositionFunctionTests(unittest.TestCase):
    def test_14_build_composition_function(self) -> None:
        project = make_project(scenes=[make_scene()])
        composition = build_composition(project)

        self.assertIsInstance(composition, Composition)
        self.assertEqual(composition.project_id, project.id)


class ValidateCompositionFunctionTests(unittest.TestCase):
    def test_15_validate_composition_function(self) -> None:
        project = make_project(scenes=[make_scene(image_path="/nonexistent.png")])
        builder = CompositionBuilder()
        composition = builder.build(project)

        errors = validate_composition(composition)

        self.assertTrue(any("imagen no existe" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
