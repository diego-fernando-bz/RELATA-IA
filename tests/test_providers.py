from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from relataia.core.cancellation import ExecutionContext, OperationCancelled
from relataia.core.models import Project, Scene
from relataia.providers import (
    MockImageProvider,
    MockScriptProvider,
    MockVideoRenderer,
    MockVoiceProvider,
    ProviderConfigurationError,
    ProviderKind,
    ProviderNotFoundError,
    ProviderRegistry,
    ProviderUnavailableError,
    create_default_registry,
)


class DummyProvider:
    def __init__(self, provider_id: str) -> None:
        self.provider_id = provider_id
        self.display_name = provider_id.upper()


class ProviderRegistryTests(unittest.TestCase):
    def test_01_register_provider(self) -> None:
        registry = ProviderRegistry()
        descriptor = registry.register(
            ProviderKind.SCRIPT,
            "dummy",
            lambda: DummyProvider("dummy"),
            display_name="Dummy script",
        )

        self.assertEqual(descriptor.kind, ProviderKind.SCRIPT)
        self.assertEqual(descriptor.provider_id, "dummy")
        self.assertEqual(descriptor.display_name, "Dummy script")
        self.assertTrue(registry.is_available("script", "dummy"))

    def test_02_get_registered_provider(self) -> None:
        registry = ProviderRegistry()
        registry.register("image", "dummy", lambda: DummyProvider("dummy"))
        provider = registry.get("image", "dummy")

        self.assertIsInstance(provider, DummyProvider)
        self.assertEqual(provider.provider_id, "dummy")

    def test_03_unknown_provider_rejected(self) -> None:
        registry = ProviderRegistry()
        with self.assertRaises(ProviderNotFoundError):
            registry.get("script", "missing")
        with self.assertRaises(ProviderNotFoundError):
            registry.get("unknown-kind", "missing")
        self.assertFalse(registry.is_available("script", "missing"))

    def test_04_register_different_implementations(self) -> None:
        registry = ProviderRegistry()
        registry.register("script", "mock-a", lambda: DummyProvider("mock-a"))
        registry.register("script", "mock-b", lambda: DummyProvider("mock-b"))
        registry.register("voice", "mock-a", lambda: DummyProvider("mock-a"))

        script_ids = {
            descriptor.provider_id
            for descriptor in registry.list_providers(ProviderKind.SCRIPT)
        }
        self.assertEqual(script_ids, {"mock-a", "mock-b"})
        self.assertEqual(registry.get("script", "mock-a").provider_id, "mock-a")
        self.assertEqual(registry.get("script", "mock-b").provider_id, "mock-b")
        self.assertEqual(len(registry.list_providers()), 3)

        with self.assertRaises(ProviderConfigurationError):
            registry.register("script", "mock-a", lambda: DummyProvider("otro"))

    def test_05_availability_and_factory_errors(self) -> None:
        registry = ProviderRegistry()
        registry.register(
            "video",
            "unavailable",
            lambda: DummyProvider("unavailable"),
            availability=lambda: False,
        )
        self.assertFalse(registry.is_available("video", "unavailable"))
        with self.assertRaises(ProviderUnavailableError):
            registry.get("video", "unavailable")

        registry.register(
            "video",
            "broken",
            lambda: (_ for _ in ()).throw(RuntimeError("fallo de fábrica")),
        )
        with self.assertRaises(ProviderConfigurationError):
            registry.get("video", "broken")

    def test_06_default_registry_has_all_mock_providers(self) -> None:
        registry = create_default_registry()
        for kind in ProviderKind:
            providers = registry.list_providers(kind)
            self.assertEqual(len(providers), 1)
            self.assertEqual(providers[0].provider_id, "mock")
            self.assertIsNotNone(registry.get(kind, "mock"))
            self.assertIsNotNone(registry.get_default(kind))


class MockProviderContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project = Project(
            id="project_provider_test",
            name="Proyecto de prueba",
            idea="Una idea documental de prueba.",
            style="Noir animado",
        )
        self.context = ExecutionContext()
        self.tmp = tempfile.TemporaryDirectory()
        self.output = Path(self.tmp.name) / "salida.bin"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_07_mock_script_contract(self) -> None:
        provider = MockScriptProvider(steps=2, delay_seconds=0)
        scenes = provider.generate_script(self.project, context=self.context)

        self.assertTrue(scenes)
        self.assertTrue(all(isinstance(scene, Scene) for scene in scenes))
        self.assertEqual([scene.order for scene in scenes], list(range(1, len(scenes) + 1)))

        improved = provider.improve_scene(scenes[0], "Más tensión.", context=self.context)
        self.assertIn("Más tensión.", improved.narration)
        self.assertNotEqual(improved, scenes[0])

    def test_08_mock_image_voice_and_video_contracts(self) -> None:
        image = MockImageProvider(steps=1, delay_seconds=0)
        voice = MockVoiceProvider(steps=1, delay_seconds=0)
        video = MockVideoRenderer(steps=1, delay_seconds=0)
        scene = Scene(
            id="scene_1",
            order=1,
            title="Escena",
            narration="Narración de prueba.",
            image_prompt="Prompt de prueba.",
        )

        image_result = image.generate_image(scene, self.output, context=self.context)
        voice_result = voice.synthesize(
            scene.narration, "mock-narrator", self.output, context=self.context
        )
        video_result = video.render(self.project, self.output, context=self.context)

        self.assertEqual(image_result, self.output)
        self.assertEqual(voice_result, self.output)
        self.assertEqual(video_result, self.output)
        self.assertFalse(self.output.exists())
        self.assertIn("mock-narrator", voice.list_voices("es"))

    def test_09_mock_provider_honours_cancellation(self) -> None:
        provider = MockScriptProvider(steps=3, delay_seconds=0)
        context = ExecutionContext()
        context.cancel()

        with self.assertRaises(OperationCancelled):
            provider.generate_script(self.project, context=context)

    def test_10_mock_provider_reports_progress(self) -> None:
        updates: list[tuple[float, str]] = []
        context = ExecutionContext(progress_callback=lambda value, message: updates.append((value, message)))
        provider = MockScriptProvider(steps=3, delay_seconds=0)

        provider.generate_script(self.project, context=context)

        self.assertEqual(len(updates), 3)
        self.assertEqual(updates[-1][0], 1.0)
        self.assertTrue(all(message for _, message in updates))


if __name__ == "__main__":
    unittest.main()
