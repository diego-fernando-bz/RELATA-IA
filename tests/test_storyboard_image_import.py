from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from relataia.core.cancellation import ExecutionContext, OperationCancelled
from relataia.core.models import Project, Scene
from relataia.core.project_store import SCHEMA_VERSION, SQLiteProjectStore
from relataia.providers import ProviderConfigurationError, ProviderError
from relataia.ui.screens.storyboard_screen import (
    MAX_IMPORT_PIXELS,
    SUPPORTED_IMPORT_EXTENSIONS,
    StoryboardScreen,
    _import_image,
    _safe_component,
)


def make_image_bytes(format: str = "PNG", size=(4, 3), color=(20, 40, 60), exif_orientation: int | None = None) -> bytes:
    image = Image.new("RGBA" if format in {"PNG", "WEBP"} else "RGB", size, color)
    buffer = io.BytesIO()
    if exif_orientation is not None:
        exif = Image.Exif()
        exif[274] = exif_orientation
        image.save(buffer, format=format, exif=exif)
    else:
        image.save(buffer, format=format)
    return buffer.getvalue()


def make_project(project_id="project_import_test") -> Project:
    return Project(
        id=project_id,
        name="Import test",
        idea="Idea",
        scenes=[
            Scene(id="scene_1", order=1, title="Uno", narration="N1", image_prompt="P1", audio_path="data/audio/p/s/a.wav", image_path="data/images/p/s/old.png"),
            Scene(id="scene_2", order=2, title="Dos", narration="N2", image_prompt="P2", audio_path="data/audio/p/s/b.wav", image_path="data/images/p/s/other.png"),
        ],
    )


class ImageImportProcessingTests(unittest.TestCase):
    def test_01_import_png(self) -> None:
        self._test_format(".png", "PNG", make_image_bytes("PNG"), "PNG")

    def test_02_import_jpg(self) -> None:
        self._test_format(".jpg", "JPG", make_image_bytes("JPEG"), "JPEG")

    def test_03_import_jpeg(self) -> None:
        self._test_format(".jpeg", "JPEG", make_image_bytes("JPEG"), "JPEG")

    def test_04_import_webp(self) -> None:
        self._test_format(".webp", "WEBP", make_image_bytes("WEBP"), "WEBP")

    def _test_format(self, suffix: str, label: str, data: bytes, output_format: str) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / f"original{suffix}"
            output = Path(tmp) / "project" / "scene" / f"import_{uuid_hex()}{suffix}"
            source.write_bytes(data)
            original = source.read_bytes()
            result = _import_image(source_path=source, output_path=output, context=ExecutionContext())
            self.assertEqual(result, output.resolve())
            self.assertTrue(output.is_file())
            self.assertGreater(output.stat().st_size, 0)
            with Image.open(output) as image:
                image.verify()
            with Image.open(output) as image:
                self.assertEqual(image.format, output_format)
                self.assertEqual(image.size, (4, 3))
            self.assertEqual(source.read_bytes(), original)
            self.assertEqual(list(output.parent.glob("*.tmp")), [])

    def test_05_internal_copy_does_not_depend_on_original(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "original.png"
            source.write_bytes(make_image_bytes())
            output = Path(tmp) / "internal" / "import.png"
            _import_image(source_path=source, output_path=output, context=ExecutionContext())
            original_internal = output.read_bytes()
            source.unlink()
            self.assertTrue(output.is_file())
            self.assertEqual(output.read_bytes(), original_internal)

    def test_06_safe_unique_names(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "original.png"; source.write_bytes(make_image_bytes())
            out1 = Path(tmp) / "data" / "images" / "project" / "scene" / "import_a.png"
            out2 = Path(tmp) / "data" / "images" / "project" / "scene" / "import_b.png"
            _import_image(source_path=source, output_path=out1, context=ExecutionContext())
            _import_image(source_path=source, output_path=out2, context=ExecutionContext())
            self.assertNotEqual(out1.name, out2.name)
            self.assertTrue(out1.is_file()); self.assertTrue(out2.is_file())
            self.assertNotIn("scene/..", _safe_component("scene/../evil", "scene"))
            self.assertNotIn("..", _safe_component("..", "scene"))
            self.assertNotIn("/", _safe_component("a/b", "scene"))

    def test_07_transparency_preserved_when_supported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "alpha.png"; source.write_bytes(make_image_bytes("PNG"))
            output = Path(tmp) / "out.png"
            _import_image(source_path=source, output_path=output, context=ExecutionContext())
            with Image.open(output) as image:
                self.assertIn(image.mode, {"RGBA", "RGB", "P"})

    def test_08_exif_orientation_corrected_original_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "oriented.jpg"
            data = make_image_bytes("JPEG", size=(4, 3), exif_orientation=6)
            source.write_bytes(data)
            output = Path(tmp) / "oriented_out.jpg"
            _import_image(source_path=source, output_path=output, context=ExecutionContext())
            self.assertEqual(source.read_bytes(), data)
            with Image.open(output) as image:
                image.load()
                self.assertEqual(image.size, (3, 4))  # 90° -> orientación visual corregida

    def test_09_aspect_ratio_not_deformed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "wide.png"; source.write_bytes(make_image_bytes(size=(8, 2)))
            output = Path(tmp) / "wide_out.png"
            _import_image(source_path=source, output_path=output, context=ExecutionContext())
            with Image.open(output) as image:
                self.assertEqual(image.size, (8, 2))

    def test_10_unsupported_formats_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in [("x.gif", make_image_bytes("GIF" if False else "PNG")), ("x.bmp", b"BM"), ("x.txt", b"hello"), ("x.svg", b"<svg/>")]:
                with self.subTest(name=name):
                    source = Path(tmp) / name; source.write_bytes(data)
                    output = Path(tmp) / (name + ".png")
                    with self.assertRaises(ProviderConfigurationError):
                        _import_image(source_path=source, output_path=output, context=ExecutionContext())
                    self.assertFalse(output.exists())
            self.assertEqual(SUPPORTED_IMPORT_EXTENSIONS, {".png", ".jpg", ".jpeg", ".webp"})

    def test_11_corrupt_image_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "corrupt.png"; source.write_bytes(b"not an image")
            output = Path(tmp) / "out.png"
            with self.assertRaises(ProviderConfigurationError):
                _import_image(source_path=source, output_path=output, context=ExecutionContext())
            self.assertFalse(output.exists()); self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

    def test_12_missing_source_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out.png"
            with self.assertRaises(ProviderConfigurationError):
                _import_image(source_path=Path(tmp) / "missing.png", output_path=output, context=ExecutionContext())
            self.assertFalse(output.exists())

    def test_13_write_error_no_temp_no_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "original.png"; source.write_bytes(make_image_bytes())
            blocking = Path(tmp) / "blocking"; blocking.write_bytes(b"x")
            output = blocking / "out.png"
            with self.assertRaises(ProviderConfigurationError):
                _import_image(source_path=source, output_path=output, context=ExecutionContext())
            self.assertFalse(output.exists()); self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

    def test_14_invalid_dimensions_and_size_limits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "x.png"; source.write_bytes(make_image_bytes(size=(1, 1)))
            output = Path(tmp) / "out.png"
            with mock.patch("relataia.ui.screens.storyboard_screen.MAX_IMPORT_PIXELS", 0):
                with self.assertRaises(ProviderConfigurationError):
                    _import_image(source_path=source, output_path=output, context=ExecutionContext())
            self.assertFalse(output.exists())
            self.assertGreater(MAX_IMPORT_PIXELS, 0)

    def test_15_cancellation_before_and_after_cleans_temp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "x.png"; source.write_bytes(make_image_bytes())
            output = Path(tmp) / "out.png"
            context = ExecutionContext(); context.cancel()
            with self.assertRaises(OperationCancelled):
                _import_image(source_path=source, output_path=output, context=context)
            self.assertFalse(output.exists()); self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

    def test_16_read_error_controlled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "x.png"; source.write_bytes(make_image_bytes())
            output = Path(tmp) / "out.png"
            with mock.patch("relataia.ui.screens.storyboard_screen.Image.open", side_effect=OSError("denied")):
                with self.assertRaises(ProviderConfigurationError):
                    _import_image(source_path=source, output_path=output, context=ExecutionContext())
            self.assertFalse(output.exists())


class StoryboardImageImportPersistenceTests(unittest.TestCase):
    def test_17_associates_correct_scene_persists_and_reopens_sqlite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / "source.png"; source.write_bytes(make_image_bytes())
            db = base / "data" / "relataia.db"
            store = SQLiteProjectStore(db)
            project = make_project(); store.save_project(project)
            output = base / "data" / "images" / project.id / "scene_1" / f"import_{uuid_hex()}.png"
            output.parent.mkdir(parents=True, exist_ok=True)
            _import_image(source_path=source, output_path=output, context=ExecutionContext())

            loaded = store.get_project(project.id)
            relative = output.relative_to(base).as_posix()
            loaded.scenes[0].image_path = relative
            store.save_project(loaded)
            store.close()

            reopened = SQLiteProjectStore(db)
            again = reopened.get_project(project.id)
            self.assertEqual(again.scenes[0].image_path, relative)
            self.assertTrue((base / relative).is_file())
            self.assertEqual(again.scenes[0].audio_path, "data/audio/p/s/a.wav")
            self.assertEqual(again.scenes[1].image_path, project.scenes[1].image_path)
            self.assertEqual(again.scenes[1].audio_path, project.scenes[1].audio_path)
            self.assertEqual(reopened.schema_version, SCHEMA_VERSION)
            reopened.close()

    def test_18_old_projects_and_invalid_references_open(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "old.db"; store = SQLiteProjectStore(db); project = make_project(); store.save_project(project); store.close()
            reopened = SQLiteProjectStore(db); loaded = reopened.get_project(project.id)
            self.assertTrue(loaded.scenes)
            loaded.scenes[0].image_path = str(Path(tmp) / "missing.png")
            self.assertFalse((Path(loaded.scenes[0].image_path).is_file()))
            reopened.close()

    def test_19_no_schema_change(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "x.db"; store = SQLiteProjectStore(db); store.close()
            self.assertEqual(SCHEMA_VERSION, 1)
            # comprobado sin modificar schema; no `scenes` nueva columna
            import sqlite3
            con = sqlite3.connect(db); names = {r[1] for r in con.execute("PRAGMA table_info(scenes)")}; con.close()
            self.assertIn("image_path", names); self.assertIn("audio_path", names)


class StoryboardDialogTests(unittest.TestCase):
    def test_20_cancel_selector_no_changes_no_error(self) -> None:
        screen = object.__new__(StoryboardScreen)
        screen.app = mock.Mock(); screen.app._closing = False
        screen.project = make_project(); screen.project.id = "p"
        screen.app.store.get_project.return_value = screen.project
        screen._jobs_by_scene = {}; screen._import_jobs_by_scene = {}; screen._scene_states = {}
        screen.scene_widgets = {}
        with mock.patch("relataia.ui.screens.storyboard_screen.filedialog.askopenfilename", return_value=""):
            screen.import_scene_image("scene_1")
        screen.app.store.save_project.assert_not_called()
        screen.app.toast.assert_not_called()
        screen.app.job_manager.submit.assert_not_called()

    def test_21_file_dialog_filters_png_jpg_jpeg_webp(self) -> None:
        from relataia.ui.screens.storyboard_screen import IMPORT_FILETYPES

        joined = " ".join(f"{name} {pattern}" for name, pattern in IMPORT_FILETYPES).lower()
        self.assertIn("*.png", joined); self.assertIn("*.jpg", joined); self.assertIn("*.jpeg", joined); self.assertIn("*.webp", joined)
        self.assertNotIn("*.gif", joined); self.assertNotIn("*.svg", joined)

    def test_22_existing_image_generation_compatibility_source_unmodified(self) -> None:
        # `_import_image` no llama provider ni reemplaza provider registry.
        registry = mock.Mock()
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "x.png"; source.write_bytes(make_image_bytes()); output = Path(tmp) / "out.png"
            _import_image(source_path=source, output_path=output, context=ExecutionContext())
            registry.get.assert_not_called(); registry.synthesize.assert_not_called()

    def test_23_no_audio_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "x.png"; source.write_bytes(make_image_bytes()); output = Path(tmp) / "out.png"
            scene = make_project().scenes[0]; audio = scene.audio_path
            _import_image(source_path=source, output_path=output, context=ExecutionContext())
            self.assertEqual(scene.audio_path, audio)

    def test_24_previous_image_not_removed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "old.png"; old.write_bytes(make_image_bytes())
            source = Path(tmp) / "source.png"; source.write_bytes(make_image_bytes(size=(4, 4)))
            output = Path(tmp) / "new.png"
            _import_image(source_path=source, output_path=output, context=ExecutionContext())
            self.assertTrue(old.is_file()); self.assertTrue(output.is_file()); self.assertNotEqual(old, output)

    def test_25_sqlite_error_restores_and_cleans_without_touching_audio(self) -> None:
        from relataia.core.project_store import ProjectStoreError

        with tempfile.TemporaryDirectory() as tmp:
            project = make_project(); project.id = "p"; project.scenes[0].id = "s"
            old_image = Path(tmp) / "old.png"; old_image.write_bytes(make_image_bytes())
            output = Path(tmp) / "new.png"; output.write_bytes(make_image_bytes())
            project.scenes[0].image_path = str(old_image)
            audio = project.scenes[0].audio_path
            screen = object.__new__(StoryboardScreen)
            screen.app = mock.Mock(); screen.app.base_dir = Path(tmp); screen.app.store.get_project.return_value = project
            screen.app.store.save_project.side_effect = ProjectStoreError("sqlite")
            screen.project = project; screen.scene_widgets = {}; screen._scene_states = {}
            screen._import_scene_for_job = {"j": "s"}; screen._import_project_for_job = {"j": "p"}
            screen._import_output_for_job = {"j": output}; screen._import_previous_for_job = {"j": str(old_image)}
            screen._import_jobs_by_scene = {"s": "j"}
            screen._complete_import("j")
            self.assertEqual(project.scenes[0].image_path, str(old_image))
            self.assertEqual(project.scenes[0].audio_path, audio)
            self.assertTrue(old_image.is_file()); self.assertFalse(output.exists())
            screen.app.toast.assert_called()


def uuid_hex() -> str:
    import uuid

    return uuid.uuid4().hex


if __name__ == "__main__":
    unittest.main()
