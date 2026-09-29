from __future__ import annotations

import inspect
import json
import tempfile
import threading
import unittest
import wave
from pathlib import Path

from relataia.core.cancellation import ExecutionContext, OperationCancelled
from relataia.core.job_manager import JobManager, JobState
from relataia.core.models import Scene
from relataia.providers import (
    MockImageProvider,
    MockScriptProvider,
    MockVideoRenderer,
    MockVoiceProvider,
    ProviderConfigurationError,
    ProviderError,
    ProviderKind,
    create_default_registry,
)
from relataia.providers.base import VoiceProvider


class VoiceProviderTests(unittest.TestCase):
    def test_01_mock_voice_is_registered_and_contract_compatible(self) -> None:
        registry = create_default_registry()
        provider = registry.get("voice", "mock")
        self.assertIsInstance(provider, MockVoiceProvider)
        self.assertEqual(provider.provider_id, "mock")
        self.assertEqual(provider.display_name, "Simulado")
        self.assertEqual(registry.get_default(ProviderKind.VOICE).provider_id, "mock")

        signature = inspect.signature(VoiceProvider.synthesize)
        self.assertIn("text", signature.parameters)
        self.assertIn("voice_id", signature.parameters)
        self.assertIn("output_path", signature.parameters)
        self.assertIn("context", signature.parameters)
        self.assertIsNone(signature.parameters["context"].default)
        self.assertIn("list_voices", dir(VoiceProvider))
        self.assertIn("synthesize", dir(VoiceProvider))

    def test_02_generates_valid_reproducible_wav(self) -> None:
        provider = MockVoiceProvider(steps=1, delay_seconds=0)
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "scene_01.wav"
            result = provider.synthesize(
                "Texto narrativo de prueba.",
                "mock-narrator",
                output,
                context=ExecutionContext(),
            )
            self.assertEqual(result, output)
            self.assertTrue(output.is_file())
            self.assertGreater(output.stat().st_size, 44)

            with wave.open(str(output), "rb") as wav:
                self.assertEqual(wav.getnchannels(), 1)
                self.assertEqual(wav.getsampwidth(), 2)
                self.assertEqual(wav.getframerate(), 8000)
                self.assertEqual(wav.getnframes(), 6000)
                frames = wav.readframes(wav.getnframes())
                self.assertEqual(len(frames), 12000)
                self.assertTrue(any(frames))

            first = output.read_bytes()
            output.unlink()
            provider.synthesize("Texto narrativo de prueba.", "mock-narrator", output, context=ExecutionContext())
            self.assertEqual(output.read_bytes(), first)

    def test_03_temporary_audio_is_not_presented_as_wav(self) -> None:
        provider = MockVoiceProvider(steps=1, delay_seconds=0)
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "voice.wav"
            provider.synthesize("Narración", "mock-male", output, context=ExecutionContext())
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

    def test_04_creates_missing_output_directory(self) -> None:
        provider = MockVoiceProvider(steps=1, delay_seconds=0)
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "audio" / "scene_01" / "voice.wav"
            provider.synthesize("Narración", "mock-female", output, context=ExecutionContext())
            self.assertTrue(output.is_file())
            self.assertGreater(output.stat().st_size, 0)

    def test_05_compatible_output_path_and_legacy_bin_noop(self) -> None:
        provider = MockVoiceProvider(steps=1, delay_seconds=0)
        with tempfile.TemporaryDirectory() as tmp:
            wav_output = Path(tmp) / "requested.wav"
            result = provider.synthesize("Narración", "mock-narrator", wav_output, context=ExecutionContext())
            self.assertEqual(result, wav_output)
            self.assertTrue(wav_output.is_file())

            # No romper firmas/usos antiguos con output_path no WAV.
            bin_output = Path(tmp) / "legacy.bin"
            result = provider.synthesize("Narración", "mock-narrator", bin_output, context=ExecutionContext())
            self.assertEqual(result, bin_output)
            self.assertFalse(bin_output.exists())

    def test_06_invalid_text_and_voice_id_rejected(self) -> None:
        provider = MockVoiceProvider(steps=1, delay_seconds=0)
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "x.wav"
            for text in ["", "   ", None, 123]:
                with self.subTest(text=text):
                    with self.assertRaises(ProviderConfigurationError):
                        provider.synthesize(text, "mock-narrator", output, context=ExecutionContext())  # type: ignore[arg-type]
            for voice_id in ["", "   ", None, 123]:
                with self.subTest(voice_id=voice_id):
                    with self.assertRaises(ProviderConfigurationError):
                        provider.synthesize("Narración", voice_id, output, context=ExecutionContext())  # type: ignore[arg-type]
            self.assertFalse(output.exists())

    def test_07_unknown_voice_id_not_confused_with_real_tts(self) -> None:
        provider = MockVoiceProvider(steps=1, delay_seconds=0)
        self.assertEqual(provider.list_voices("es"), provider.list_voices("en"))
        self.assertIn("mock-narrator", provider.list_voices("es"))
        # Mock no necesita credenciales; no verifica voz contra una API.
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "x.wav"
            provider.synthesize("Narración", "unknown-mock-voice", output, context=ExecutionContext())
            self.assertTrue(output.is_file())

    def test_08_write_error_controlled_and_temp_cleaned(self) -> None:
        provider = MockVoiceProvider(steps=1, delay_seconds=0)
        with tempfile.TemporaryDirectory() as tmp:
            blocking_file = Path(tmp) / "not-a-directory"
            blocking_file.write_bytes(b"x")
            output = blocking_file / "voice.wav"
            with self.assertRaises(ProviderError) as ctx:
                provider.synthesize("Narración", "mock-narrator", output, context=ExecutionContext())
            self.assertNotIn("not-a-directory", ctx.exception.user_message)
            self.assertFalse(output.exists())
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

    def test_09_cancellation_before_start(self) -> None:
        provider = MockVoiceProvider(steps=1, delay_seconds=0)
        context = ExecutionContext()
        context.cancel()
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "voice.wav"
            with self.assertRaises(OperationCancelled):
                provider.synthesize("Narración", "mock-narrator", output, context=context)
            self.assertFalse(output.exists())
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

    def test_10_cancellation_during_operation(self) -> None:
        provider = MockVoiceProvider(steps=1, delay_seconds=0)

        class CancelAfterCalls(ExecutionContext):
            def __init__(self, calls_to_cancel: int) -> None:
                super().__init__()
                self.calls = 0
                self.calls_to_cancel = calls_to_cancel

            def check_cancelled(self) -> None:
                self.calls += 1
                if self.calls >= self.calls_to_cancel:
                    self.cancellation.cancel()
                super().check_cancelled()

        context = CancelAfterCalls(calls_to_cancel=4)
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "voice.wav"
            with self.assertRaises(OperationCancelled):
                provider.synthesize("Narración", "mock-narrator", output, context=context)
            self.assertFalse(output.exists())
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

    def test_11_cancellation_after_write_cleans_output(self) -> None:
        provider = MockVoiceProvider(steps=1, delay_seconds=0)

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "voice.wav"

            class CancelWhenOutputExists(ExecutionContext):
                def check_cancelled(self) -> None:
                    if output.is_file():
                        self.cancellation.cancel()
                    super().check_cancelled()

            context = CancelWhenOutputExists()
            with self.assertRaises(OperationCancelled):
                provider.synthesize("Narración", "mock-narrator", output, context=context)
            self.assertFalse(output.exists())
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

    def test_12_jobmanager_compatibility_without_extra_threads(self) -> None:
        provider = MockVoiceProvider(steps=1, delay_seconds=0)
        manager = JobManager()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / "job.wav"
                main_thread = threading.current_thread()
                seen_threads: list[threading.Thread] = []

                def run(context):
                    seen_threads.append(threading.current_thread())
                    return provider.synthesize("Narración", "mock-narrator", output, context=context)

                job_id = manager.submit("mock_voice", run)
                snapshot = manager.wait(job_id, timeout=2)
                self.assertEqual(snapshot.state, JobState.SUCCEEDED)
                self.assertEqual(snapshot.result, output)
                self.assertTrue(output.is_file())
                self.assertIsNot(seen_threads[0], main_thread)
                self.assertNotIn("key", json.dumps(manager.poll_events(100), default=str))
        finally:
            manager.shutdown(timeout=1)

    def test_13_cancellation_via_jobmanager(self) -> None:
        provider = MockVoiceProvider(steps=100, delay_seconds=0.01)
        manager = JobManager()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / "cancel.wav"
                job_id = manager.submit(
                    "mock_voice",
                    lambda context: provider.synthesize("Narración", "mock-narrator", output, context=context),
                )
                manager.cancel(job_id)
                snapshot = manager.wait(job_id, timeout=2)
                self.assertEqual(snapshot.state, JobState.CANCELLED)
                self.assertIsNone(snapshot.result)
                self.assertFalse(output.exists())
        finally:
            manager.shutdown(timeout=1)

    def test_14_existing_providers_not_broken(self) -> None:
        registry = create_default_registry(register_gemini_image=True, register_gemini=True, register_groq=True)
        self.assertIsInstance(registry.get("script", "mock"), MockScriptProvider)
        self.assertIsInstance(registry.get("image", "mock"), MockImageProvider)
        self.assertIsInstance(registry.get("voice", "mock"), MockVoiceProvider)
        self.assertIsInstance(registry.get("video", "mock"), MockVideoRenderer)
        self.assertTrue(registry.is_available("image", "gemini"))
        self.assertTrue(registry.is_available("script", "gemini"))
        self.assertTrue(registry.is_available("script", "groq"))
        self.assertEqual(registry.get_default(ProviderKind.SCRIPT).provider_id, "mock")
        self.assertEqual(registry.get_default(ProviderKind.IMAGE).provider_id, "mock")
        self.assertEqual(registry.get_default(ProviderKind.VOICE).provider_id, "mock")
        self.assertEqual(registry.get_default(ProviderKind.VIDEO).provider_id, "mock")

    def test_15_scene_contract_unchanged_and_no_audio_path_writing(self) -> None:
        provider = MockVoiceProvider(steps=1, delay_seconds=0)
        scene = Scene(
            id="scene_voice",
            order=1,
            title="Escena",
            narration="Narración",
            image_prompt="Prompt",
        )
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "voice.wav"
            provider.synthesize(scene.narration, "mock-narrator", output, context=ExecutionContext())
            self.assertIsNone(scene.audio_path)
            self.assertTrue(output.is_file())


if __name__ == "__main__":
    unittest.main()
