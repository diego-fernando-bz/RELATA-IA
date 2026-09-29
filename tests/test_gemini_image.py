from __future__ import annotations

import base64
import io
import json
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

from google.genai.errors import APIError
from PIL import Image

from relataia.core.cancellation import ExecutionContext, OperationCancelled
from relataia.core.job_manager import JobManager, JobState
from relataia.core.models import Scene
from relataia.providers import (
    MockImageProvider,
    ProviderConfigurationError,
    ProviderError,
    ProviderKind,
    ProviderUnavailableError,
    create_default_registry,
)
from relataia.providers.gemini_image import (
    DEFAULT_IMAGE_MODEL,
    GeminiImageProvider,
)
from relataia.security import CredentialError, CredentialStoreUnavailableError

SECRET = "SECRET_GEMINI_IMAGE_KEY_DO_NOT_LEAK"


def make_scene() -> Scene:
    return Scene(
        id="scene_image_test",
        order=1,
        title="Escena visual",
        narration="Narración documental.",
        image_prompt="Plano documental vertical de un archivo histórico, sin texto.",
        duration_seconds=4.0,
        image_path="should-not-be-used-as-output",
        audio_path=None,
    )


def png_bytes(color=(20, 30, 40)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), color).save(buffer, format="PNG")
    return buffer.getvalue()


class FakeCredentialStore:
    def __init__(
        self,
        api_key: str | None = SECRET,
        *,
        available: bool = True,
        read_error: Exception | None = None,
    ) -> None:
        self.api_key = api_key
        self.available = available
        self.read_error = read_error
        self.requested_provider: str | None = None

    def is_available(self) -> bool:
        return self.available

    def get_api_key(self, provider: str) -> str | None:
        self.requested_provider = provider
        if self.read_error is not None:
            raise self.read_error
        return self.api_key


class FakeInteractions:
    def __init__(self, data: bytes, mime_type: str = "image/png") -> None:
        self.data = data
        self.mime_type = mime_type
        self.response = SimpleNamespace(
            output_image=SimpleNamespace(
                data=base64.b64encode(data).decode("ascii"),
                mime_type=mime_type,
            )
        )
        self.calls: list[dict[str, object]] = []
        self.on_call = None
        self.error: Exception | None = None
        self.worker_thread: threading.Thread | None = None

    def create(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        self.worker_thread = threading.current_thread()
        if self.on_call is not None:
            self.on_call(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


class FakeClient:
    def __init__(self, data: bytes, mime_type: str = "image/png") -> None:
        self.interactions = FakeInteractions(data, mime_type)
        self.closed = False

    def close(self) -> None:
        self.closed = True


def make_provider(
    data: bytes,
    *,
    credential_store: FakeCredentialStore | None = None,
    mime_type: str = "image/png",
) -> tuple[GeminiImageProvider, FakeClient, list[str]]:
    client = FakeClient(data, mime_type)
    factory_keys: list[str] = []

    def client_factory(api_key: str) -> FakeClient:
        factory_keys.append(api_key)
        return client

    provider = GeminiImageProvider(
        credential_store=credential_store or FakeCredentialStore(),  # type: ignore[arg-type]
        client_factory=client_factory,
    )
    return provider, client, factory_keys


class GeminiImageProviderTests(unittest.TestCase):
    def test_01_registry_registers_image_gemini_and_keeps_mock_default(self) -> None:
        registry = create_default_registry(
            credential_store=FakeCredentialStore(),  # type: ignore[arg-type]
            register_gemini=True,
            register_groq=True,
            register_gemini_image=True,
        )
        image_ids = {item.provider_id for item in registry.list_providers(ProviderKind.IMAGE)}
        self.assertEqual(image_ids, {"mock", "gemini"})
        self.assertTrue(registry.is_available("image", "gemini"))
        self.assertEqual(registry.get_default(ProviderKind.IMAGE).provider_id, "mock")
        provider = registry.get("image", "gemini")
        self.assertIsInstance(provider, GeminiImageProvider)
        self.assertEqual(provider.provider_id, "gemini")
        self.assertEqual(provider.display_name, "Gemini")
        self.assertEqual(provider.model, DEFAULT_IMAGE_MODEL)
        self.assertIsInstance(registry.get("image", "mock"), MockImageProvider)
        self.assertFalse(registry.is_available("voice", "gemini"))
        self.assertFalse(registry.is_available("video", "gemini"))

    def test_02_real_provider_not_registered_without_explicit_flag(self) -> None:
        registry = create_default_registry()
        ids = {item.provider_id for item in registry.list_providers(ProviderKind.IMAGE)}
        self.assertEqual(ids, {"mock"})
        self.assertEqual(registry.get_default(ProviderKind.IMAGE).provider_id, "mock")

    def test_03_implements_image_provider_contract(self) -> None:
        import inspect

        signature = inspect.signature(GeminiImageProvider.generate_image)
        self.assertIn("scene", signature.parameters)
        self.assertIn("output_path", signature.parameters)
        self.assertIn("context", signature.parameters)
        self.assertIsNone(signature.parameters["context"].default)
        self.assertEqual(signature.parameters["context"].kind, inspect.Parameter.KEYWORD_ONLY)

    def test_04_uses_existing_gemini_credential_provider(self) -> None:
        import tempfile

        store = FakeCredentialStore()
        provider, _, _ = make_provider(png_bytes(), credential_store=store)
        with tempfile.TemporaryDirectory() as tmp:
            provider.generate_image(make_scene(), Path(tmp) / "out.png", context=ExecutionContext())
        self.assertEqual(store.requested_provider, "gemini")

    def test_05_missing_api_key_controlled(self) -> None:
        provider, client, _ = make_provider(png_bytes(), credential_store=FakeCredentialStore(api_key=None))
        with self.assertRaises(ProviderConfigurationError) as ctx:
            provider.generate_image(make_scene(), Path("x.png"), context=ExecutionContext())
        self.assertNotIn(SECRET, str(ctx.exception))
        self.assertEqual(client.interactions.calls, [])

    def test_06_secure_store_unavailable_blocks_real_generation(self) -> None:
        provider, client, _ = make_provider(png_bytes(), credential_store=FakeCredentialStore(available=False))
        with self.assertRaises(ProviderUnavailableError):
            provider.generate_image(make_scene(), Path("x.png"), context=ExecutionContext())
        self.assertEqual(client.interactions.calls, [])

    def test_07_credential_read_error_no_secret_no_chaining(self) -> None:
        provider, _, _ = make_provider(
            png_bytes(),
            credential_store=FakeCredentialStore(read_error=CredentialError(f"fallo {SECRET}")),
        )
        with self.assertRaises(ProviderUnavailableError) as ctx:
            provider.generate_image(make_scene(), Path("x.png"), context=ExecutionContext())
        self.assertNotIn(SECRET, str(ctx.exception))
        self.assertNotIn(SECRET, ctx.exception.user_message)
        self.assertNotIn(SECRET, ctx.exception.technical_detail or "")
        self.assertIsNone(ctx.exception.__cause__)

    def test_08_credential_store_unavailable_error(self) -> None:
        provider, _, _ = make_provider(
            png_bytes(),
            credential_store=FakeCredentialStore(read_error=CredentialStoreUnavailableError("no")),
        )
        with self.assertRaises(ProviderUnavailableError):
            provider.generate_image(make_scene(), Path("x.png"), context=ExecutionContext())

    def test_09_authentication_error_mapped_safely(self) -> None:
        provider, client, _ = make_provider(png_bytes())
        client.interactions.error = APIError(code=401, response_json={"message": f"sensitive {SECRET}"})
        with self.assertRaises(ProviderConfigurationError) as ctx:
            provider.generate_image(make_scene(), Path("x.png"), context=ExecutionContext())
        self.assertNotIn(SECRET, str(ctx.exception))
        self.assertNotIn(SECRET, ctx.exception.technical_detail or "")
        self.assertIsNone(ctx.exception.__cause__)
        self.assertTrue(client.closed)

    def test_10_quota_error_mapped_safely_no_retry(self) -> None:
        provider, client, _ = make_provider(png_bytes())
        client.interactions.error = APIError(code=429, response_json={"message": SECRET})
        with self.assertRaises(ProviderUnavailableError):
            provider.generate_image(make_scene(), Path("x.png"), context=ExecutionContext())
        self.assertEqual(len(client.interactions.calls), 1)

    def test_11_connection_and_timeout_errors_mapped_safely(self) -> None:
        provider, client, _ = make_provider(png_bytes())
        client.interactions.error = TimeoutError("slow")
        with self.assertRaises(ProviderUnavailableError) as ctx:
            provider.generate_image(make_scene(), Path("x.png"), context=ExecutionContext())
        self.assertEqual(ctx.exception.technical_detail, "timeout")
        self.assertNotIn(SECRET, str(ctx.exception))

    def test_12_invalid_or_empty_response_rejected(self) -> None:
        provider, client, _ = make_provider(png_bytes())
        client.interactions.response.output_image = None
        with self.assertRaises(ProviderError):
            provider.generate_image(make_scene(), Path("x.png"), context=ExecutionContext())

        provider, client, _ = make_provider(png_bytes())
        client.interactions.response.output_image.data = ""
        with self.assertRaises(ProviderError):
            provider.generate_image(make_scene(), Path("x.png"), context=ExecutionContext())

        provider, client, _ = make_provider(png_bytes())
        client.interactions.response.output_image.data = "not-valid-base64!!!"
        with self.assertRaises(ProviderError):
            provider.generate_image(make_scene(), Path("x.png"), context=ExecutionContext())

        provider, client, _ = make_provider(png_bytes())
        client.interactions.response.output_image.data = base64.b64encode(b"not an image").decode("ascii")
        with self.assertRaises(ProviderError):
            provider.generate_image(make_scene(), Path("x.png"), context=ExecutionContext())

    def test_13_unsupported_format_rejected(self) -> None:
        provider, _, _ = make_provider(png_bytes(), mime_type="image/svg+xml")
        with self.assertRaises(ProviderError):
            provider.generate_image(make_scene(), Path("x.png"), context=ExecutionContext())

        provider, _, _ = make_provider(png_bytes())
        with self.assertRaises(ProviderConfigurationError):
            provider.generate_image(make_scene(), Path("x.svg"), context=ExecutionContext())

    def test_14_writes_correct_file_exists_and_has_content(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "nested" / "image.png"
            provider, client, _ = make_provider(png_bytes())
            result = provider.generate_image(make_scene(), output, context=ExecutionContext())
            self.assertEqual(result, output)
            self.assertTrue(output.is_file())
            self.assertGreater(output.stat().st_size, 0)
            with Image.open(output) as image:
                image.verify()
            kwargs = client.interactions.calls[0]
            self.assertEqual(kwargs["model"], DEFAULT_IMAGE_MODEL)
            self.assertEqual(kwargs["store"], False)
            self.assertEqual(kwargs["stream"], False)
            self.assertNotIn("api_key", kwargs)
            self.assertNotIn(SECRET, json.dumps(kwargs, default=str))

    def test_15_output_formats_png_jpg_webp(self) -> None:
        import tempfile

        for suffix, pillow_format in [(".png", "PNG"), (".jpg", "JPEG"), (".jpeg", "JPEG"), (".webp", "WEBP")]:
            with self.subTest(suffix=suffix):
                with tempfile.TemporaryDirectory() as tmp:
                    output = Path(tmp) / f"image{suffix}"
                    provider, _, _ = make_provider(png_bytes())
                    provider.generate_image(make_scene(), output, context=ExecutionContext())
                    with Image.open(output) as image:
                        image.verify()
                    with Image.open(output) as image:
                        self.assertEqual(image.format, pillow_format)

    def test_16_no_temp_files_or_partial_output_on_error(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "image.png"
            provider, _, _ = make_provider(png_bytes())
            provider.generate_image(make_scene(), output, context=ExecutionContext())
            original = output.read_bytes()
            self.assertTrue(output.is_file())

            provider, _, _ = make_provider(b"not an image")
            with self.assertRaises(ProviderError):
                provider.generate_image(make_scene(), output, context=ExecutionContext())
            self.assertEqual(output.read_bytes(), original)
            leftovers = [p.name for p in Path(tmp).iterdir() if p.suffix == ".tmp" or p.name.startswith(".image.png.")]
            self.assertEqual(leftovers, [])

    def test_17_cancellation_before_request(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "x.png"
            provider, client, _ = make_provider(png_bytes())
            context = ExecutionContext()
            context.cancel()
            with self.assertRaises(OperationCancelled):
                provider.generate_image(make_scene(), output, context=context)
            self.assertEqual(client.interactions.calls, [])
            self.assertFalse(output.exists())

    def test_18_cancellation_after_response_before_write(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "x.png"
            provider, client, _ = make_provider(png_bytes())
            context = ExecutionContext()
            client.interactions.on_call = lambda kwargs: context.cancel()
            with self.assertRaises(OperationCancelled):
                provider.generate_image(make_scene(), output, context=context)
            self.assertFalse(output.exists())
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

    def test_19_compatibility_with_mock_image_provider(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "x.png"
            provider = MockImageProvider(steps=1, delay_seconds=0)
            result = provider.generate_image(make_scene(), output, context=ExecutionContext())
            self.assertEqual(result, output)
            self.assertTrue(output.exists())  # Fase 3C.2: mock crea imagen local válida
            with Image.open(output) as image:
                image.verify()

    def test_20_integration_with_job_manager_no_http_main_thread(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "job.png"
            provider, client, _ = make_provider(png_bytes())
            scene = make_scene()
            main_thread = threading.current_thread()
            manager = JobManager()
            try:
                job_id = manager.submit(
                    "generate_image",
                    lambda context: provider.generate_image(scene, output, context=context),
                )
                snapshot = manager.wait(job_id, timeout=2)
                self.assertEqual(snapshot.state, JobState.SUCCEEDED)
                self.assertEqual(snapshot.result, output)
                self.assertTrue(output.is_file())
                self.assertGreater(output.stat().st_size, 0)
                self.assertIsNot(client.interactions.worker_thread, main_thread)
                events = manager.poll_events(100)
                self.assertNotIn(SECRET, json.dumps(events, default=str))
                self.assertTrue(any(e.type.value == "progress" for e in events if e.job_id == job_id))
            finally:
                manager.shutdown(timeout=1)

    def test_21_scene_not_modified_and_scene_image_path_not_output(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "requested.png"
            provider, _, _ = make_provider(png_bytes())
            scene = make_scene()
            before = scene
            provider.generate_image(scene, output, context=ExecutionContext())
            self.assertIs(scene, before)
            self.assertEqual(scene.image_path, "should-not-be-used-as-output")
            self.assertTrue(output.is_file())
            self.assertFalse(Path("should-not-be-used-as-output").exists())

    def test_22_empty_image_prompt_no_external_call(self) -> None:
        provider, client, _ = make_provider(png_bytes())
        scene = make_scene()
        scene.image_prompt = "   "
        with self.assertRaises(ProviderConfigurationError):
            provider.generate_image(scene, Path("x.png"), context=ExecutionContext())
        self.assertEqual(client.interactions.calls, [])

    def test_23_no_secret_in_errors_or_logs(self) -> None:
        provider, client, _ = make_provider(png_bytes())
        client.interactions.error = APIError(code=500, response_json={"message": SECRET})
        with self.assertRaises(ProviderError) as ctx:
            provider.generate_image(make_scene(), Path("x.png"), context=ExecutionContext())
        self.assertNotIn(SECRET, str(ctx.exception))
        self.assertNotIn(SECRET, ctx.exception.user_message)
        self.assertNotIn(SECRET, ctx.exception.technical_detail or "")

    def test_24_mock_default_remains_and_no_auto_fallback(self) -> None:
        registry = create_default_registry(credential_store=FakeCredentialStore(), register_gemini_image=True)  # type: ignore[arg-type]
        self.assertEqual(registry.get_default(ProviderKind.IMAGE).provider_id, "mock")
        self.assertNotEqual(registry.get_default(ProviderKind.IMAGE).provider_id, "gemini")


if __name__ == "__main__":
    unittest.main()
