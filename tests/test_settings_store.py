from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from relataia.core.settings import AppSettings
from relataia.core.settings_store import (
    CORRUPT_FILENAME,
    SettingsStore,
    SettingsStoreError,
    default_settings,
    settings_to_dict,
)


def custom_settings() -> AppSettings:
    return AppSettings(
        appearance_mode="Light",
        language="en",
        default_style="Noir animado",
        default_aspect_ratio="16:9",
        default_duration_seconds=90,
        script_provider="Gemini",
        image_provider="Pollinations",
        voice_provider="Edge TTS",
        video_renderer="FFmpeg",
        ffmpeg_path=r"C:\Tools\ffmpeg.exe",
        output_dir=r"C:\RelataIA\salida",
        voice_id="voice-custom",
        subtitles_enabled=False,
        music_enabled=False,
        music_volume=0.42,
    )


class SettingsStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)
        self.settings_path = self.tmp_path / "data" / "settings.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _write(self, content: str, path: Path | None = None) -> Path:
        target = path or self.settings_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def test_01_missing_file_returns_defaults(self) -> None:
        store = SettingsStore(self.settings_path)
        settings = store.load()

        self.assertEqual(settings, default_settings())
        self.assertEqual(store.warnings, [])
        self.assertFalse(self.settings_path.exists())

    def test_02_save_and_reload_all_fields(self) -> None:
        store = SettingsStore(self.settings_path)
        original = custom_settings()

        saved_path = store.save(original)
        self.assertEqual(saved_path, self.settings_path)
        self.assertTrue(self.settings_path.exists())

        payload = json.loads(self.settings_path.read_text(encoding="utf-8"))
        self.assertEqual(set(payload), {field for field in settings_to_dict(original)})
        self.assertEqual(len(payload), 15)

        loaded = store.load()
        self.assertEqual(loaded, original)
        self.assertEqual(store.warnings, [])

    def test_03_save_creates_directory_and_no_temp_files(self) -> None:
        store = SettingsStore(self.settings_path)
        store.save(custom_settings())

        self.assertTrue(self.settings_path.parent.is_dir())
        leftovers = [
            path.name
            for path in self.settings_path.parent.iterdir()
            if path.name.startswith("settings.") and path.suffix == ".tmp"
        ]
        self.assertEqual(leftovers, [])

    def test_04_save_failure_raises_understandable_error(self) -> None:
        blocker = self.tmp_path / "blocked"
        blocker.write_text("no es un directorio", encoding="utf-8")
        store = SettingsStore(blocker / "settings.json")

        with self.assertRaises(SettingsStoreError) as context:
            store.save(custom_settings())

        message = str(context.exception)
        self.assertIn("No se pudo guardar", message)
        self.assertIn("settings.json", message)
        self.assertFalse((blocker / "settings.json").exists())

    def test_05_corrupt_json_backup_and_original_preserved(self) -> None:
        corrupt = "{esto no es json"
        self._write(corrupt)
        store = SettingsStore(self.settings_path)

        settings = store.load()

        self.assertEqual(settings, default_settings())
        self.assertTrue(store.warnings)
        backup = self.settings_path.with_name(CORRUPT_FILENAME)
        self.assertTrue(backup.exists())
        self.assertEqual(backup.read_text(encoding="utf-8"), corrupt)
        self.assertEqual(self.settings_path.read_text(encoding="utf-8"), corrupt)
        self.assertEqual(store.last_backup_path, backup)

        # El original solo se reemplaza al guardar una configuración válida.
        store.save(settings)
        self.assertEqual(json.loads(self.settings_path.read_text(encoding="utf-8")), settings_to_dict(settings))
        self.assertEqual(backup.read_text(encoding="utf-8"), corrupt)

    def test_06_existing_backup_not_overwritten(self) -> None:
        self._write("{primera copia")
        store = SettingsStore(self.settings_path)
        store.load()
        backup = self.settings_path.with_name(CORRUPT_FILENAME)
        first_content = backup.read_text(encoding="utf-8")

        self._write("[segunda copia]")
        store.load()

        self.assertEqual(backup.read_text(encoding="utf-8"), first_content)
        self.assertIsNone(store.last_backup_path)

    def test_07_empty_file_and_non_object_json_are_recovered(self) -> None:
        store = SettingsStore(self.settings_path)
        for content in ("", "   ", "[]", '"texto"', "42"):
            with self.subTest(content=content):
                self._write(content)
                backup = self.settings_path.with_name(CORRUPT_FILENAME)
                backup.unlink(missing_ok=True)

                settings = store.load()

                self.assertEqual(settings, default_settings())
                self.assertTrue(store.warnings)
                self.assertTrue(backup.exists())

    def test_08_invalid_fields_fall_back_with_warnings(self) -> None:
        expected = custom_settings()
        data = settings_to_dict(expected)
        invalid = {
            "appearance_mode": "Neon",
            "language": "xx",
            "default_duration_seconds": 0,
            "music_volume": 1.5,
            "subtitles_enabled": "true",
            "output_dir": "   ",
        }
        data.update(invalid)
        data["unknown_key"] = "ignorada"
        self._write(json.dumps(data))

        store = SettingsStore(self.settings_path)
        loaded = store.load()

        self.assertEqual(loaded.appearance_mode, "Dark")
        self.assertEqual(loaded.language, "es")
        self.assertEqual(loaded.default_duration_seconds, 45)
        self.assertEqual(loaded.music_volume, 0.18)
        self.assertTrue(loaded.subtitles_enabled)
        self.assertEqual(loaded.output_dir, AppSettings().output_dir)

        # Los campos válidos se conservan.
        self.assertEqual(loaded.default_style, expected.default_style)
        self.assertEqual(loaded.default_aspect_ratio, expected.default_aspect_ratio)
        self.assertEqual(loaded.script_provider, expected.script_provider)
        self.assertEqual(loaded.ffmpeg_path, expected.ffmpeg_path)
        self.assertEqual(loaded.voice_id, expected.voice_id)
        self.assertEqual(loaded.music_enabled, expected.music_enabled)
        self.assertEqual(loaded.music_volume, AppSettings().music_volume)

        self.assertEqual(len(store.warnings), len(invalid))
        self.assertNotIn("unknown_key", json.dumps(loaded.__dict__))

        # Los campos ausentes también usan su predeterminado con aviso.
        self._write(json.dumps({"language": "en"}))
        loaded = store.load()
        self.assertEqual(loaded.language, "en")
        self.assertEqual(loaded.appearance_mode, "Dark")
        self.assertEqual(loaded.default_duration_seconds, 45)
        self.assertEqual(len(store.warnings), 14)

    def test_09_validation_ranges_and_types(self) -> None:
        data = settings_to_dict(custom_settings())
        data.update(
            {
                "appearance_mode": "light",
                "language": "EN",
                "default_aspect_ratio": " 16:9 ",
                "default_duration_seconds": 5,
                "music_volume": 1,
            }
        )
        self._write(json.dumps(data))

        store = SettingsStore(self.settings_path)
        loaded = store.load()

        self.assertEqual(loaded.appearance_mode, "Light")
        self.assertEqual(loaded.language, "en")
        self.assertEqual(loaded.default_aspect_ratio, "16:9")
        self.assertEqual(loaded.default_duration_seconds, 5)
        self.assertEqual(loaded.music_volume, 1.0)
        self.assertEqual(store.warnings, [])

        invalid_types = settings_to_dict(custom_settings())
        invalid_types.update(
            {
                "default_duration_seconds": True,
                "music_volume": False,
                "subtitles_enabled": 1,
                "music_enabled": 0,
                "default_aspect_ratio": "2:1",
                "appearance_mode": 1,
            }
        )
        self._write(json.dumps(invalid_types))
        loaded = store.load()

        self.assertEqual(loaded.default_duration_seconds, 45)
        self.assertEqual(loaded.music_volume, 0.18)
        self.assertTrue(loaded.subtitles_enabled)
        self.assertTrue(loaded.music_enabled)
        self.assertEqual(loaded.default_aspect_ratio, "9:16")
        self.assertEqual(loaded.appearance_mode, "Dark")
        self.assertEqual(len(store.warnings), 6)

    def test_10_unknown_keys_ignored_and_bom_supported(self) -> None:
        data = settings_to_dict(custom_settings())
        data["future_field"] = {"nested": True}
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data).encode("utf-8")
        self.settings_path.write_bytes(b"\xef\xbb\xbf" + payload)

        store = SettingsStore(self.settings_path)
        loaded = store.load()

        self.assertEqual(loaded, custom_settings())
        self.assertEqual(store.warnings, [])

    def test_11_unreadable_path_does_not_crash(self) -> None:
        directory_as_file = self.tmp_path / "settings.json"
        directory_as_file.mkdir()
        store = SettingsStore(directory_as_file)

        settings = store.load()

        self.assertEqual(settings, default_settings())
        self.assertEqual(len(store.warnings), 1)
        self.assertIn("No se pudo leer", store.warnings[0])
        self.assertFalse(directory_as_file.with_name(CORRUPT_FILENAME).exists())

    def test_12_reset_returns_defaults_without_touching_disk(self) -> None:
        store = SettingsStore(self.settings_path)
        store.save(custom_settings())
        before = self.settings_path.read_text(encoding="utf-8")

        defaults = store.reset()

        self.assertEqual(defaults, default_settings())
        self.assertEqual(store.warnings, [])
        self.assertEqual(self.settings_path.read_text(encoding="utf-8"), before)


if __name__ == "__main__":
    unittest.main()
