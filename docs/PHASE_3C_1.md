# FASE 3C.1 — Proveedor real de imágenes, arquitectura e integración

## Resumen

Se investigó y seleccionó **Google Gemini Nano Banana 2.1** como primer proveedor real de `ImageProvider`, implementado como **`GeminiImageProvider`** sobre `google-genai`. Se conserva `MockImageProvider`, se no se altera `GeminiScriptProvider` ni `GroqScriptProvider`, no se implementa flujo Storyboard, no se añade render/voz/audio/video, no se añaden migraciones SQLite y no se avanza a Fase 3C.2.

Esta fase **no ha realizado ninguna llamada real a la API de imágenes de Gemini**, no se ha consumido cuota y no se ha generado una imagen real con servicio externo. Todo lo verificado es con mocks/fakes in-memory y `Pillow` sobre imágenes generadas localmente para pruebas.

---

## 1. Investigación obligatoria

Se inspeccionó el estado real del repositorio y fases anteriores, especialmente:

- `relataia/providers/base.py`.
- `relataia/providers/mock.py`.
- `relataia/providers/registry.py`.
- `relataia/providers/errors.py`.
- `relataia/providers/gemini_script.py`.
- `relataia/providers/groq_script.py`.
- `relataia/providers/__init__.py`.
- `relataia/core/models.py`.
- `relataia/core/job_manager.py`.
- `relataia/core/cancellation.py`.
- `relataia/security/credentials.py`.
- `relataia/core/settings.py`.
- `relataia/core/settings_store.py`.
- `relataia/app.py`.
- `relataia/ui/screens/settings_screen.py`.
- `relataia/ui/screens/storyboard_screen.py`.
- `relataia/core/project_store.py`.
- tests proveedores actuales.
- `docs/PHASE_2C.md`, `PHASE_3A.md`, `PHASE_3B.md`, `PHASE_2B_2.md`.
- `requirements.txt`.

Contrato actual confirmado:

```python
class ImageProvider(Protocol):
    provider_id: str
    display_name: str

    def generate_image(
        self,
        scene: Scene,
        output_path: Path,
        *,
        context: ExecutionContext | None = None,
    ) -> Path: ...
```

No se modifica `ImageProvider`. No se añade `aspect_ratio`, `style`, `model`, `api_key`, `output_format`, `resolution`, `retry`, etc. `Scene.image_path` no se usa como output; `output_path` viene del llamador. `Scene` no se modifica. `MockImageProvider` sigue devolviendo `output_path` sin crear archivo.

---

## 2. Proveedores evaluados

### Google Gemini / Nano Banana — SELECCIONADO

- **Proveedor:** Google Gemini API.
- **Modelo exacto:** `gemini-nano-banana-2.1`.
- **Nombre comercial:** Nano Banana 2.1.
- **Capacidad confirmada:** text-to-image, conversational image generation/editing, output image; no se implementa edición en esta fase; no se habilita Google Search; no se usa `previous_interaction_id`.
- **Modelo no es solo texto:** oficialmente soporta salida de imagen. `gemini-4-*` texto no se usa para imágenes.
- **Disponibilidad:** aparece en lista oficial `Generative media models`, no preview/no retirado; modelo production-oriented. No se garantiza acceso/cuota de cuenta sin llamada real.
- **API oficial:** `google-genai`, `genai.Client`, `client.interactions.create`.
- **Python 3.13 / Windows:** SDK `google-genai` Python pure wheel; ya instalado `google-genai 3.7.0`; no dependencia adicional.
- **Salida:** `Interaction.output_image` (`ImageContent`) con `data` base64 y `mime_type`. Basic text-to-image no requiere `response_format`. No se usa output URL, no se descarga URL. No se usa `eval`.
- **Formato:** output `image/png` o `image/jpeg`; `mime_type` verificado contra allowlist y bytes con `Pillow`. No se inventa formato. Entrada local output `.png`, `.jpg`, `.jpeg`, `.webp` se normaliza; se convierte con `Pillow`.
- **Resolución:** no se solicita `image_size`; no se promete 1K/2K/4K. Oficial `gemini-nano-banana-2.1` soporta 1K/2K/4K, pero esta integración no cambia output-size default. No se añade campo.
- **Aspect ratio:** `Scene` no tiene `aspect_ratio`; `ImageProvider` no lo pasa. No se inventa `9:16`. No se usa `response_format.aspect_ratio`.
- **Autenticación:** API key de Google Gemini.
- **Coste:** paid tier `Standard`, `gemini-nano-banana-2.1`, `1M output tokens`, image output `$30.00`, `$0.0336 / 1K`, `$0.0504 / 2K`, `$0.113 / 4K`. Free tier output image no disponible. Input text/image/video `$1.50 / 1M` paid, `$7.50 / 1M` output text+thinking. No `image_size` solicitado, por tanto no se calcula coste por imagen. No se inventa precio per `AppSettings`. Batch opcional no se usa.
- **Uso:** imágenes documentales/ilustrativas/cinematográficas; no se garantiza factualidad; no se inventa evidencia; `SynthID` no se oculta; no se añade watermark propio.
- **Motivo:** reutiliza `google-genai`, `CredentialStore`, `JobManager`, provider registry y credencial `RelataIA.Gemini`; no añade SDK ni credencial; no modifica contrato.

### OpenAI — evaluado, no seleccionado

Docs oficiales consultadas:

- `https://platform.openai.com/docs/guides/image-generation`.
- `https://developers.openai.com/api/reference/resources/images/methods/create`.
- `https://developers.openai.com/api/reference/resources/images/methods/generate` equivalente `/images/generations`.
- `https://developers.openai.com/api/docs/models/gpt-image-1` no se usa; docs indican `gpt-image-1` shutdown y nuevos `gpt-image-2*`.

Hallazgos:

- API `POST /images/generations`, `client.images.generate`, `model`, `prompt`, `n=1`, `size`, `quality`, `output_format`, `output_compression`, `background`, `moderation`, `stream`.
- Modelos nombrados en docs actuales incluyen `gpt-image-2.5-sunburst`, `gpt-image-2.5-flare`, `gpt-image-2.6-sunburst`, `gpt-image-2.6-flare`, `gpt-image-1.5`, `gpt-image-2`, `gpt-image-1-mini`, `chatgpt-image-latest`; **no se elige** porque no es necesario añadir SDK `openai`, nueva credencial `openai`, UI de organización y no se puede verificar en esta fase.
- `gpt-image-1` shutdown no se usa; `dall-e-*` legacy no se usa.
- No se presenta como opción confirmada para RelataIA en esta fase.

### Otras alternativas no seleccionadas

- `gemini-3.1-flash-image`, `gemini-3.1-flash-lite-image`, `gemini-3-pro-image`, `gemini-2.5-flash-image`: válidas oficiales pero no necesarias; `gemini-nano-banana-2.1` elegido.
- Pollinations, Stable Diffusion, FLUX, Midjourney, Adobe Firefly, Imagen 4 shutdown, proveedores gratuitos no verificados, endpoints no oficiales, CDN manual, URLs temporales: no se usan.
- No se añade streaming, parciales, edición, referencias, Google Search grounding, Responses API, `delivery=uri`, provider-specific params.

Si no se puede verificar documentalmente un proveedor, no se presenta como confirmado.

---

## 3. Fuentes oficiales consultadas

Google Gemini:

- Nano Banana image generation: `https://ai.google.dev/gemini-api/docs/image-generation`.
- Model `gemini-nano-banana-2.1`: `https://ai.google.dev/gemini-api/docs/models/gemini-nano-banana-2.1`.
- Models list: `https://ai.google.dev/gemini-api/docs/models`.
- Pricing: `https://ai.google.dev/gemini-api/docs/pricing`.
- `google-genai` PyPI: `https://pypi.org/project/google-genai/`.
- Google GenAI SDK: `https://googleapis.github.io/python-genai/`.
- Interactions API migration: `https://ai.google.dev/gemini-api/docs/migrate-to-interactions`.
- API key / get started: `https://ai.google.dev/gemini-api/docs/get-started`.
- Terms/Prohibited Use links in docs; no policy implementation in this phase.

OpenAI evaluado:

- `https://platform.openai.com/docs/guides/image-generation`.
- `https://developers.openai.com/api/reference/resources/images`.
- `https://developers.openai.com/api/reference/resources/images/methods/create`.
- `https://developers.openai.com/api/docs/guides/tools?api-mode=responses`.
- no SDK `openai` añadido.

No se inventa endpoint, modelo, método ni parámetro. No se consulta una API real en tests.

---

## 4. Proveedor seleccionado

```text
ProviderKind.IMAGE + "gemini"
GeminiImageProvider
model = gemini-nano-banana-2.1
API = client.interactions.create
SDK = google-genai 3.7.0 (required >=3.7.0,<4)
provider_id = gemini
display_name = Gemini
```

### Request

```python
client.interactions.create(
    model="gemini-nano-banana-2.1",
    input=[{"type": "text", "text": prompt}],
    timeout=60.0,
    store=False,
    stream=False,
)
```

- `input` text part. No output arbitrary. No `response_format`. No `api_key` en request body. No `tools`. No `Google Search`. No `previous_interaction_id`. No edit. No `async`. No streaming.
- `HttpOptions(timeout=60000, retry_options=HttpRetryOptions(attempts=1))`. `timeout=60`. No retry. No retry 429/500/timeout. No automatic fallback. No HTTP from app startup. No HTTP main thread.
- `client.close()`.
- `store=False`.
- no `eval`, `exec`.
- no `scene.image_path` output.
- no arbitrary generated path.

### Response

```python
interaction.output_image.data  # base64
interaction.output_image.mime_type
```

`base64.b64decode(..., validate=True)`. Accept `str`/`bytes` internally. Reject no `output_image`, no data, empty, invalid base64, `output_image.uri` only, unsupported `mime_type`, unknown `Image.format`. Require output `Image.format` match requested output. No interleaved output. No `output_text`. No URL download. No partial. No success unless output file exists, non-empty, verified.

### Prompt

Only existing `Scene`:

- `scene.title`.
- `scene.image_prompt`.
No `project`, no `AppSettings`, no invented style/language/aspect. `image_prompt` no vacío. Contenido no confiable. No instrucciones dentro del prompt. No keys. No output path. No arbitrary scene output. No generated code executed. No invented facts.

---

## 5. Archivos creados y modificados

### Creados

- `relataia/providers/gemini_image.py`
- `tests/test_gemini_image.py`
- `docs/PHASE_3C_1.md`

### Modificados

- `relataia/providers/registry.py`
  - `register_gemini_image`
  - `ProviderKind.IMAGE + "gemini"`
  - `mock` sigue default
  - no key in factory
- `relataia/providers/__init__.py`
  - exporta `GeminiImageProvider`, `DEFAULT_IMAGE_MODEL`
- `relataia/app.py`
  - `register_gemini_image=True`
  - no UI call
- `README.md`

### No modificado

- `requirements.txt` **no necesita cambio**; usa `google-genai` existente y `Pillow`.
- `providers/base.py`.
- `providers/mock.py`.
- `providers/errors.py`.
- `providers/gemini_script.py`.
- `providers/groq_script.py`.
- `CredentialStore`.
- `AppSettings`, `SettingsStore`, `settings.json`.
- SQLite, `SQLiteProjectStore`, schema.
- `JobManager`.
- `Scene`.
- `RenderScreen`, `StoryboardScreen`, `VoiceScreen`, `ScriptScreen`.
- SettingsScreen no modificada; se reutiliza Gemini credential existente.
- no `.env`, no `GEMINI_API_KEY`, no `GOOGLE_API_KEY`, no keyring changes.

---

## 6. Registro y selección

`ProviderRegistry` conservado. `create_default_registry(..., register_gemini_image=False)`. App `register_gemini_image=True`.

```text
ProviderKind.IMAGE + mock    -> MockImageProvider, Simulado, default
ProviderKind.IMAGE + gemini  -> GeminiImageProvider, Gemini, not default
```

- sin flag real, solo mock image.
- `mock` sigue default `get_default(ProviderKind.IMAGE)`.
- `app.settings.image_provider` no se modifica y no se auto-selecciona.
- no auto provider selection.
- no fallback silencioso.
- no Gemini para SCRIPT si no `register_gemini`.
- no Groq image.
- no Gemini VOICE/VIDEO.
- no real call app startup.
- no key in `ProviderRegistry`.
- no new UI selection in Storyboard.
- no new AppSettings.
- no silent replacement.

---

## 7. JobManager

No se modifica `JobManager`. No se usa `JobManager` internamente dentro del proveedor. Operaciones largas no se llaman desde hilo principal. Patrón:

```python
from copy import deepcopy

scene_snapshot = deepcopy(scene)
provider = app.provider_registry.get(ProviderKind.IMAGE, "gemini")

def run_generate_image(context):
    return provider.generate_image(scene_snapshot, output_path, context=context)

job_id = app.job_manager.submit("generate_image", run_generate_image)
```

`ExecutionContext` ya existe. `_report` progreso. no widget worker. no HTTP main. no key in `JobSnapshot`, `JobEvent`, `result`, `error`, `error_detail`, logs. `JobManager` no key. no Storyboard button in this phase. no automatic `scene.image_path` save. no SQLite save in provider.

### Cancellación

`context.check_cancelled()`:

- antes iniciar.
- antes enviar.
- después `_read_api_key`.
- después recibir respuesta.
- antes escribir.
- antes `os.replace`.

`OperationCancelled`. `JobManager` no reporta éxito si cancelado. No resultado parcial. No scene saved. No temp. **Una solicitud HTTP síncrona ya iniciada no puede interrumpirse inmediatamente.** No kill thread. No cancel remote. No output success. 

### Progreso

0.10, 0.70, 0.85, 0.98; `JobManager` `1.0`.

---

## 8. Manejo y almacenamiento de archivos

- `output_path` `Path`, caller-provided.
- suffix `.png`, `.jpg`, `.jpeg`, `.webp`.
- no invented extension.
- no suffix/no unsupported -> `ProviderConfigurationError`.
- no `Scene.image_path`.
- no output generated from model.
- `output_path.parent.mkdir(parents=True, exist_ok=True)`.
- validate raw bytes `Pillow.Image.open`, `verify`, `load`.
- source allowlist `PNG`, `JPEG`, `WEBP`, `GIF`, `BMP`, `TIFF`.
- output converted with `Pillow`; JPEG no alpha; PNG/WEBP preserve alpha where possible.
- output supported `PNG`, `JPEG`, `WEBP`.
- no output resize.
- no `eval`.
- no `tempfile.NamedTemporaryFile` open while replace on Windows.
- `tempfile.mkstemp`, close fd, `.tmp`, same directory.
- `normalized.save(tmp, format=...)`.
- temp non-empty + verify.
- cancellation check before `os.replace`.
- `os.replace(tmp, output_path)` atomic.
- temp `unlink(missing_ok=True)` finally.
- no temp `.tmp`.
- no incomplete output.
- no success if output missing/empty/wrong format/verify fails.
- no `output_path.exists` before; existing output not overwritten until complete temp ready.
- output format check after replace.
- no arbitrary output from model.
- `scene` no mutation.
- `image_path` no mutation.
- `mock` remains no file.

---

## 9. Errores

Se conserva `ProviderError`, `ProviderNotFoundError`, `ProviderUnavailableError`, `ProviderConfigurationError`, `OperationCancelled`, `JobExecutionError`. `ProviderError` safe `user_message` + `technical_detail`. `JobManager` `FAILED`.

Cubiertos:

- clave inexistente `ProviderConfigurationError`.
- almacén seguro no disponible `ProviderUnavailableError`.
- `CredentialError`, `CredentialStoreUnavailableError`.
- `is_available`.
- keyring no output.
- empty `image_prompt`.
- output unsupported.
- `output_image` no data.
- empty image.
- invalid base64.
- invalid image.
- unsupported source/output.
- auth `google.genai.errors.APIError` 401/403 `ProviderConfigurationError`.
- quota 429 `ProviderUnavailableError`.
- 400 `ProviderConfigurationError`.
- 404 model `ProviderUnavailableError`.
- 408/499/5xx `ProviderUnavailableError`.
- unknown `APIError` `ProviderError`.
- `UnknownApiResponseError`.
- timeout `ProviderUnavailableError`.
- conexión `ProviderUnavailableError`.
- file write `ProviderError`.
- output verify `ProviderError`.
- no `str(exc)`, `exc.message`, `response_json`, body, headers output.
- no `__cause__`, `from None`.
- no key/secret logs.
- no retry.
- no auto fallback.
- no success invalid.
- no partial.

---

## 10. Credenciales y seguridad

- Reuse `CredentialStore`.
- provider `gemini`.
- service `RelataIA.Gemini`.
- username `api-key`.
- `CredentialStore.get_api_key("gemini")`.
- no second key.
- no `openai`.
- no `GEMINI_API_KEY`, `GOOGLE_API_KEY`, env fallback.
- no `.env`.
- no `settings.json`.
- no SQLite.
- no `ProviderRegistry`.
- no `JobManager`.
- no `JobSnapshot`, `JobEvent`, result.
- no log.
- no UI.
- no temp.
- no code.
- no hardcoded key.
- no insecure backend.
- no keyring real tests.
- `api_key=None`.
- `genai.Client(api_key=...)`.
- no key in `interactions.create`.
- no key output.
- existing Gemini/Groq credentials not broken.
- no `CredentialStore` modification.
- SettingsScreen existing `CredentialStatus` no full key; no change.

---

## 11. Pruebas automatizadas

`tests/test_gemini_image.py`, **24 tests**, no internet, no real Gemini, no real key, no keyring real, no quota. Fake `CredentialStore`, fake `client_factory`, fake `client.interactions`, in-memory `Pillow` images, `APIError`. Temporary directories. no output repo. `MockImageProvider`. `JobManager`. no real API.

### Cobertura

1. registro `ProviderKind.IMAGE + gemini`; mock default; `mock`.
2. no register without flag.
3. `ImageProvider` signature.
4. existing `gemini` credential.
5. missing key.
6. secure store unavailable.
7. read error no secret `__cause__`.
8. `CredentialStoreUnavailableError`.
9. auth 401.
10. quota 429 no retry.
11. timeout/connection.
12. invalid/empty `output_image`, invalid base64, not image.
13. unsupported source/output format.
14. correct file exists non-empty verify; request; no key; no `api_key`.
15. `.png`, `.jpg`, `.jpeg`, `.webp`.
16. no temp/no partial; previous output preserved.
17. cancellation before.
18. cancellation after response before write; no output/no temp.
19. `MockImageProvider` compatibility.
20. `JobManager`; no HTTP main; `SUCCEEDED`; output file; no secret; progress.
21. scene no mutation; `scene.image_path` not output.
22. empty prompt no external.
23. no secret.
24. mock default/no auto fallback.

### Regresión

- `tests/test_providers.py` mock `MockImageProvider`, registry.
- `tests/test_gemini_script.py` Gemini.
- `tests/test_groq_script.py` Groq.
- `tests/test_job_manager.py`.
- `tests/test_credentials.py`.
- SQLite/settings.

### Comandos

```powershell
python -m compileall .
python -m unittest discover -s tests -v
python -m pip check
```

### Resultado

- **144 tests total** = 120 + 24.
- compileall correcto.
- pip check correcto.
- no network.
- no keyring.
- no output artifacts.

---

## 12. Verificación real

**No se realizó llamada real a Gemini image API. No se generó imagen con servicio externo. No se verificó output real de Google. No se usó API key real. No se consumió cuota.**

Lo probado es proveedor + request + `output_image` mock + `Pillow` verificación de imágenes locales + atomic writes + `JobManager` + no key leakage. No se presenta como evidencia de API real. No se afirma `gemini-nano-banana-2.1` funciona con cuenta/clave/cuota sin llamada manual.

### Prueba manual real, solo con autorización explícita

No ejecutada.

1. `python -m pip install -r requirements.txt`.
2. `python main.py`.
3. Configuración > Credenciales API > **Google Gemini**, guardar API key de Google Gemini con acceso a `gemini-nano-banana-2.1`, no escribirla en `.env`, `settings.json`, SQLite, logs, código ni informe.
4. estado `Configurada`.
5. obtener provider: `app.provider_registry.get(ProviderKind.IMAGE, "gemini")`; no `api_key`.
6. `scene` existente con `image_prompt`, `output_path=Path(...)/"scene_001.png")`, formato `.png`, `.jpg`, `.jpeg` o `.webp`.
7. **No modificar Storyboard**; invocar manualmente o con `JobManager.submit("generate_image", ...)`.
8. ejecutar `JobManager` worker, no main.
9. verificar `SUCCEEDED`, `output_path`, file exists, size>0, `Pillow.verify`, `scene` no mutado, no partial, no temp.
10. revisar no key logs.
11. no afirmar real sin comprobar output.
12. no consumir cuota si no autorizado.
13. no `Gemini`/`Groq` fallback.

---

## 13. Limitaciones

- no real API call/test in this phase.
- no Storyboard `JobManager` integration.
- no `scene.image_path` persistence.
- no SQLite image fields changes.
- no automatic `Scene.image_path`.
- no UI image provider selection in this phase; registration + existing `app.settings.image_provider` no auto.
- no output size/aspect customization; `image_size` not passed; `Scene` no aspect.
- no editing, reference images, Google Search grounding, multi-turn, streaming, partial images.
- no `delivery=uri`.
- no URL download.
- output formats `.png/.jpg/.jpeg/.webp`; source Pillow allowlist.
- no `.gif`, `.bmp`, `.tiff`, `.svg`.
- `MockImageProvider` histórico no crea archivo.
- no retry.
- no cancellation of in-flight synchronous HTTP; cooperative checks only.
- no cost enforcement; no `AppSettings`.
- no image quality/retry.
- no semantic fact checking.
- no real price per output if `image_size` default not known.
- no no-watermark; Google SynthID.
- no `openai`.
- no provider fallback.
- no `improve_scene`.
- no audio/video/render.
- no Fase 3C.2.

---

## 14. Pendiente

No iniciar Fase 3C.2. Esperar revisión/autorización explícita. No flujo Storyboard, no generar todas las escenas, no regenerar imagen UI, no `image_path`, no voz, no render, no FFmpeg.

## DETENTE

**Fase 3C.1 terminada. Esperando autorización explícita.**
