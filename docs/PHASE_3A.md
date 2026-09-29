# FASE 3A — Integración real de Google Gemini para generación de guiones

## Objetivo

Añadir el primer proveedor de inteligencia artificial real de RelataIA: **GeminiScriptProvider**.

El usuario puede generar un guion documental real con su propia clave API de Gemini desde `ScriptScreen`. El resultado se valida, se convierte en objetos `Scene` compatibles con el modelo existente y se guarda en SQLite. **Esta fase se limita a generación de texto.**

No se reconstruye el proyecto, no se rediseña la interfaz, no se rompen fases anteriores y no se avanza a la Fase 3B.

---

## Arquitectura implementada

```mermaid
flowchart LR
    UI["ScriptScreen<br/>hilo principal CustomTkinter"] -->|submit generate_script| JM["JobManager"]
    JM -->|ExecutionContext| G["GeminiScriptProvider"]
    G -->|get_api_key gemini| CS["CredentialStore<br/>Windows Credential Manager"]
    G -->|client.interactions.create| SDK["google-genai SDK"]
    SDK -->|HTTPS| GEM["Gemini API<br/>sólo en producción real"]
    G -->|JSON estructurado| V["Validador propio"]
    V -->|list[Scene]| JM
    JM -->|eventos tipados| UI
    UI -->|hilo principal| SQL["SQLiteProjectStore"]
    UI -->|sólo app.settings.script_provider| SEL["Selección Simulado / Gemini"]
    SEL --> JM
```

### Separación de responsabilidades

- `ScriptScreen` no llama a Gemini directamente ni crea `genai.Client`.
- `ProviderRegistry` devuelve un proveedor por tipo e identificador; no guarda claves.
- `GeminiScriptProvider` no conoce CustomTkinter, widgets, SQLite ni `SettingsStore`; recibe `Project`, `AppSettings` y `ExecutionContext`.
- `CredentialStore` es el único origen de la clave API.
- `JobManager` ejecuta la operación fuera del hilo principal y entrega eventos mediante cola.
- La interfaz actualiza widgets únicamente en el hilo principal.
- `SQLiteProjectStore` persiste el proyecto desde el hilo principal únicamente cuando el trabajo termina con éxito.

---

## SDK y API oficial de Google

### SDK

Dependencia añadida en `requirements.txt`:

```text
google-genai>=3.7.0,<4
```

- SDK oficial de Google: **`google-genai`**.
- Versión utilizada y verificada en el entorno: **`google-genai 3.7.0`**, Python 3.13, Windows.
- Imports oficiales:

```python
from google import genai
from google.genai import types
```

- El SDK se importa de forma diferida dentro del proveedor; la aplicación no inicializa Gemini al arrancar.
- No se usa un SDK redundante ni un cliente HTTP propio.

### API y método vigente

Según la documentación oficial actual, la **Interactions API** es la interfaz estándar recomendada para nuevo código. `client.models.generate_content()` sigue soportado, pero se considera legacy. `GeminiScriptProvider` usa el método oficial vigente:

```python
interaction = client.interactions.create(
    model="gemini-4-hydrogen",
    input=prompt,
    system_instruction=system_instruction,
    response_format={
        "type": "text",
        "mime_type": "application/json",
        "schema": GENERATED_SCENE_SCHEMA,
    },
    generation_config={
        "temperature": 0.4,
        "candidate_count": 1,
        "max_output_tokens": 8192,
    },
    store=False,
    timeout=60.0,
    automatic_continuation=False,
)

output_text = interaction.output_text
```

- `store=False`: no se solicita almacenamiento server-side de la interacción.
- `automatic_continuation=False`: no se permiten peticiones automáticas de continuación.
- `HttpOptions(retry_options=types.HttpRetryOptions(attempts=1))`: no hay reintentos automáticos, para no consumir cuota sin autorización.
- `timeout`: **60 segundos** por defecto, configurable en el constructor.
- `client.close()` se llama al terminar.
- No se usa streaming.
- No se usan herramientas, búsqueda, funciones, agentes, imágenes, audio ni vídeo.

### Modelo seleccionado

```text
gemini-4-hydrogen
```

`DEFAULT_MODEL = "gemini-4-hydrogen"`.

Justificación: aparece en la documentación oficial actual de Gemini 4 y en los ejemplos actuales de **structured output** con `google-genai`; soporta salida de texto JSON conforme a esquema y está pensado para trabajo documental/razonamiento. No se usa un modelo inventado, preview ni `latest`.

El constructor permite inyectar `model=...`; no hay campo `AppSettings.gemini_model`, no se inventa una preferencia nueva y no se cambia `settings.json`. En esta fase la selección persistida es solo `AppSettings.script_provider`.

### Autenticación oficial

El SDK soporta `genai.Client(api_key=...)`. RelataIA usa exclusivamente la clave configurada por el usuario:

```python
client = genai.Client(
    api_key=api_key,
    http_options=types.HttpOptions(
        timeout=60000,
        retry_options=types.HttpRetryOptions(attempts=1),
    ),
)
```

- No se usa `GEMINI_API_KEY`.
- No se usa `GOOGLE_API_KEY`.
- No se leen variables de entorno.
- No se usa `.env`.
- No se usa Google Cloud enterprise/Vertex.
- No se leen claves desde `settings.json`, SQLite, logs o archivos temporales.

### Documentación oficial consultada

- Gemini API general: <https://ai.google.dev/gemini-api/docs>
- Getting started / API key / Interactions API: <https://ai.google.dev/gemini-api/docs/get-started>
- Models list / `gemini-4-hydrogen`: <https://ai.google.dev/gemini-api/docs/models>
- Structured outputs / JSON Schema / `response_format` / `output_text`: <https://ai.google.dev/gemini-api/docs/structured-output>
- Migration from `generateContent` to Interactions API: <https://ai.google.dev/gemini-api/docs/migrate-to-interactions>
- `google-genai` PyPI: <https://pypi.org/project/google-genai/>
- Official SDK docs: <https://googleapis.github.io/python-genai/>
- `Client`, `HttpOptions`, `HttpRetryOptions`, `interactions.create`, `close`, `APIError`, `UnknownApiResponseError` fueron verificados contra la versión instalada `3.7.0`.

No se inventan endpoints, nombres de modelos ni métodos. Los tests no dependen de Internet.

---

## Credenciales API

### Proveedor y almacén

- Credential provider: **`gemini`**.
- Registry provider type: `ProviderKind.SCRIPT`.
- Registry provider id: **`gemini`**.
- Display name: **`Gemini`**.
- Credential service: **`RelataIA.Gemini`**.
- Credential username: **`api-key`**.
- Secure backend exigido: **`keyring.backends.Windows.WinVaultKeyring`**.
- Backend no seguro / keyring ausente / no Windows: generación real bloqueada con `ProviderUnavailableError`.

La pantalla de Configuración ya tenía bloque **Google Gemini**. El usuario guarda o elimina la clave en **Configuración > Credenciales API**. Guardar la clave **no conecta automáticamente**; hay que seleccionar **Gemini** en `Guiones` y pulsar **Generar guion IA**.

### CredentialStore

No se reemplaza `CredentialStore`. Se añade un método interno mínimo porque Fase 2B.2 no tenía forma de obtener la clave para autenticar un proveedor:

```python
def get_api_key(self, provider: str) -> str | None
```

- Usa `_service_for("gemini")` → `RelataIA.Gemini`.
- Usa `CREDENTIAL_USERNAME` → `api-key`.
- Llama a keyring `get_password` únicamente si `is_available()`.
- No conecta ni valida la clave contra Gemini al guardarla.
- No expone la clave por la interfaz.
- `get_status("gemini")` sigue devolviendo solo `CONFIGURED`, `NOT_CONFIGURED`, `UNAVAILABLE`.
- `save`, `get_status`, `delete`, `is_available` no se modifican.
- `CredentialStore` no importa `AppSettings` ni `SettingsStore`.
- `CredentialStore` no conoce `ProviderRegistry`.
- No se añade ningún mecanismo alternativo inseguro.

### Seguridad de la clave

- La clave se obtiene solo mediante `CredentialStore.get_api_key("gemini")`.
- No se guarda en `GeminiScriptProvider`, `ProviderRegistry`, `JobManager`, `JobSnapshot`, `JobEvent`, `ExecutionContext`, `JobExecutionError`, `ProviderError`, logs, SQLite, `settings.json`, `.env`, archivos temporales ni documentación.
- No se incluye en prompts, URLs, `extra_headers`, `extra_body`, `response_format`, resultados ni mensajes de error.
- No se imprime request ni respuesta completa.
- No se registra `str(exc)`, `exc.message`, `response_json`, headers ni body.
- Los errores externos se convierten a mensajes seguros y se lanzan `from None`.
- `technical_detail` contiene solo un código seguro o tipo de excepción, no contenido.
- Si la salida de Gemini incluye la clave API, se rechaza como inválida.
- La clave local se limpia (`api_key = None`) al salir del bloque `try/finally`, aunque falle la llamada.
- El cliente SDK se cierra; no se mantiene una sesión global.

---

## Registro de proveedores

`relataia/providers/registry.py` ya existe. No se crea otro registro.

- `ProviderKind.SCRIPT` + `"mock"` → `MockScriptProvider`, display `Simulado`, **predeterminado**.
- `ProviderKind.SCRIPT` + `"gemini"` → `GeminiScriptProvider`, display `Gemini`, **no predeterminado**.
- `ProviderKind.IMAGE`, `VOICE`, `VIDEO` siguen con `"mock"`.
- `create_default_registry(...)` conserva la firma y comportamiento de Fase 2C sin argumentos.
- Nuevo parámetro `register_gemini: bool = False`; la app lo activa explícitamente.
- `app_settings` y `credential_store` se pasan a la fábrica; **no se pasa ninguna clave**.
- La app crea `app.provider_registry = create_default_registry(app_settings=self.settings, credential_store=self.credential_store, register_gemini=True)`.
- `app.credential_store` se crea antes que `app.provider_registry`.
- `ProviderRegistry.get(ProviderKind.SCRIPT, provider_id)` devuelve instancias.
- `get_default(ProviderKind.SCRIPT)` sigue devolviendo `"mock"` si no hay selección explícita; registrar Gemini no lo sustituye silenciosamente.
- No se registra Groq.
- No se registra Gemini para imagen, voz o vídeo.
- `RenderScreen` no se modifica.

### Selección en ScriptScreen

No se rediseña `ScriptScreen`. Se usa la preferencia existente `app.settings.script_provider`.

- `Simulado` / `mock` / vacío → `"mock"`.
- `Gemini` / `Google Gemini` → `"gemini"`.
- Valor desconocido → se pide al registro; si no existe, `ProviderNotFoundError`; **no se convierte silenciosamente en mock**.
- `Groq`, `Pollinations`, `FFmpeg`, etc. no están implementados para guiones y producen error controlado.
- La pantalla muestra el proveedor seleccionado en la píldora existente: `Simulado` o `Gemini`.
- La preferencia se modifica en Configuración y se guarda con el mecanismo existente de `SettingsStore`.
- El proveedor simulado sigue disponible y funcionando sin clave API.
- `AppSettings.script_provider` no se añade a jobs, eventos, resultados ni logs.

---

## Contrato `ScriptProvider`

`GeminiScriptProvider` implementa el contrato existente sin romper la compatibilidad:

```python
provider_id: str = "gemini"
display_name: str = "Gemini"

def generate_script(
    self,
    project: Project,
    *,
    context: ExecutionContext | None = None,
) -> list[Scene]: ...

def improve_scene(
    self,
    scene: Scene,
    instruction: str,
    *,
    context: ExecutionContext | None = None,
) -> Scene: ...
```

- `generate_script` es la operación implementada real.
- `improve_scene` mantiene la firma del protocolo, pero lanza `ProviderError("Esta operación no está disponible en la Fase 3A.")`, no llama a Gemini y no devuelve una escena falsa. No se usa en la UI de esta fase.
- El parámetro `context` es opcional; sin él se usa un `ExecutionContext` local.
- No se modifica `relataia/providers/base.py` para Fase 3A.
- No se rompen `MockScriptProvider`, `MockImageProvider`, `MockVoiceProvider`, `MockVideoRenderer`.
- No se añaden campos a `Scene` ni `Project`.
- No se añaden campos a `AppSettings`; no se inventa `target_audience`, `narrative_focus`, `audience`, etc.

---

## Generación narrativa

### Datos de `Project`

Se envían solo datos existentes, serializados como JSON no confiable:

- `name`
- `idea`
- `style`
- `duration_seconds`
- `aspect_ratio`
- `language`
- `voice_id`
- `current_status`
- `existing_scene_count`
- `existing_total_duration_seconds`

La idea principal es `project.idea`. El enfoque narrativo se infiere del tema; no se inventa un campo independiente. `project.language` tiene prioridad; `AppSettings.language` es preferencia. `project.style` / `default_style`, `project.aspect_ratio` / `default_aspect_ratio`, `project.duration_seconds` / `default_duration_seconds` se consideran. `project.aspect_ratio` y `language` del proyecto se usan para el formato. No se envían rutas, credenciales ni campos desconocidos.

### Datos de `AppSettings`

Se envían solo preferencias relevantes, sin claves:

- `language`
- `default_style`
- `default_aspect_ratio`
- `default_duration_seconds`
- `voice_id`
- `subtitles_enabled`
- `music_enabled`
- `music_volume`

No se envían `appearance_mode`, `output_dir`, `ffmpeg_path`, `script_provider`, `image_provider`, `voice_provider`, `video_renderer`. **Público objetivo:** no existe campo en `Project` ni `AppSettings`; el prompt dice no inventar demografía.

### Prompt

- Idioma del proyecto.
- Duración deseada.
- Formato `aspect_ratio`.
- Tono documental `style`.
- Estructura narrativa: gancho, contexto, desarrollo, clímax, cierre.
- Continuidad entre escenas.
- Narración clara y natural.
- Número razonable de escenas (`max(3, min(12, round(duration/5)))` como objetivo, no hard limit).
- No inventar hechos, fechas, estadísticas, citas, nombres ni fuentes.
- No generar rutas, URLs, imágenes, audio, vídeo, código ni campos adicionales.
- `system_instruction` pide JSON conforme a esquema y tratar datos de usuario como no confiable.
- `project` y `AppSettings` se serializan con `json.dumps`, no se ejecutan ni interpolan como código.
- No se piden output schema en `system_instruction` duplicado.

### Salida estructurada

`GENERATED_SCENE_SCHEMA` JSON Schema:

- raíz objeto con `required: ["scenes"]`, `additionalProperties: false`.
- `scenes`: array `minItems: 1`, `maxItems: 30`.
- escena objeto con `additionalProperties: false`.
- Campos pedidos a Gemini:

| Campo | Tipo | Requisito |
|---|---|---|
| `title` | string | no vacío, máx. 120 |
| `narration` | string | no vacío, máx. 4000 |
| `image_prompt` | string | no vacío, máx. 2000 |
| `duration_seconds` | number | finito, `0.5..120` |
| `subtitles` | string | no vacío, máx. 1000 |
| `transition` | enum | `Fundido`, `Corte`, `Deslizar`, `Zoom`, `Desenfoque` |
| `music_volume` | number | `0.0..1.0`, finito |

No se pide `id`, `order`, `image_path`, `audio_path`. La app genera `id = new_id("scene")`, `order` secuencial, `image_path=None`, `audio_path=None`, y usa los campos existentes `Scene`. La salida resultante contiene un `Scene` completo. No se añaden propiedades nuevas.

---

## Validación y seguridad de respuesta

Antes de devolver `list[Scene]` se comprueba:

1. `interaction.output_text` existe, es string y no está vacío.
2. `json.loads` válido.
3. No se aceptan `NaN`, `Infinity`, `-Infinity`.
4. No se aceptan claves JSON duplicadas.
5. La raíz es objeto con exactamente `scenes`.
6. `scenes` no vacío y `len <= 30`.
7. Cada escena es objeto.
8. No faltan campos obligatorios.
9. No hay campos adicionales.
10. Los textos son string, no vacíos y no exceden límites.
11. Números son int/float reales, no `bool`, no NaN/Infinity.
12. `duration_seconds` y `music_volume` dentro de rangos.
13. `transition` es una transición existente.
14. No se aceptan `id`, `order`, `image_path`, `audio_path`, rutas arbitrarias ni URLs en campos no definidos.
15. `order` se asigna secuencial; `id` se genera localmente.
16. La salida no puede incluir la clave API.
17. **No se aceptan respuestas vacías ni JSON incompleto/incompatible como éxito.**
18. No se devuelven escenas parciales.
19. No se ejecuta código devuelto por Gemini.
20. No se usa `eval` ni `exec`.
21. No se guarda nada antes de validar toda la respuesta.
22. Todo contenido externo se trata como no confiable.

Si falla cualquiera: `ProviderError`, `ProviderConfigurationError`, `ProviderUnavailableError` según corresponda; `technical_detail` seguro; no se guardan cambios.

---

## JobManager y cancelación

`ScriptScreen` ya no llama a Gemini en el hilo principal.

```python
provider = app.provider_registry.get(ProviderKind.SCRIPT, provider_id)

def run_generation(context):
    return provider.generate_script(project_snapshot, context=context)

job_id = app.job_manager.submit("generate_script", run_generation)
```

- `project_snapshot = deepcopy(self.project)` tras `sync_scenes()`.
- `project_id` original se captura para guardar resultado en el proyecto correcto.
- `_job_provider_id` guarda `"mock"` o `"gemini"`, no clave.
- `JobManager` proporciona `ExecutionContext`.
- No se envían credenciales en `operation`, `func`, `JobSnapshot`, `JobEvent`, `result`, `error`, `error_detail` ni logs.
- No se llaman widgets desde el hilo trabajador.
- Eventos `CREATED`, `STARTED`, `PROGRESS`, `SUCCEEDED`, `FAILED`, `CANCELLATION_REQUESTED`, `CANCELLED`.
- `poll_events_for(job_id)` consume solo eventos del trabajo.
- `after(80, ...)` en hilo principal.
- `app._closing` impide continuar.

### Progreso

`GeminiScriptProvider` informa:

- `0.05` preparando solicitud.
- `0.20` consultando Gemini.
- `0.75` validando respuesta.
- `0.95` guion validado.
- `JobManager` pone `1.0` al `SUCCEEDED`.

La interfaz muestra progreso. Un fallo no se presenta como éxito.

### Cancelación cooperativa

- `context.check_cancelled()` antes de iniciar.
- antes de construir cliente.
- después de `_read_api_key`.
- después de la llamada externa.
- antes de parsear.
- después de validar.
- `context.is_cancelled` / `OperationCancelled`.
- `JobManager.cancel(job_id)` marca pendiente `CANCELLED` o activo `CANCELLING`; final `CANCELLED`.
- Un trabajo cancelado no reporta `SUCCEEDED`; resultado se descarta.
- `ScriptScreen` botón **Cancelar generación**.
- `GeminiScriptProvider` no captura ni convierte `OperationCancelled` en `ProviderError`.

**Limitación explícita:** la llamada HTTP síncrona del SDK ya iniciada no se interrumpe. La cancelación se aplica en puntos cooperativos antes/después. No se afirma que una solicitud remota ha sido interrumpida. `JobManager` no mata hilos. Si Gemini no responde hasta `timeout`, termina con error o cancelación según estado; no hay reintentos.

---

## Errores controlados

Conserva `ProviderError`, `ProviderNotFoundError`, `ProviderUnavailableError`, `ProviderConfigurationError`, `OperationCancelled`.

`ProviderError` ahora hereda de `JobExecutionError` (que hereda `RuntimeError`) para que `JobManager` conserve `user_message` seguro y `technical_detail` sin encadenar secretos. No se rompen las excepciones existentes.

| Caso | Mapeo |
|---|---|
| Clave inexistente | `ProviderConfigurationError` + mensaje Configuración > Credenciales API |
| Almacén seguro no disponible | `ProviderUnavailableError` |
| No se puede leer credencial | `ProviderUnavailableError` `from None` |
| SDK no disponible | `ProviderUnavailableError` `from None` |
| `CredentialError` | `ProviderUnavailableError` `from None` |
| `CredentialStoreUnavailableError` | `ProviderUnavailableError` `from None` |
| Proveedor desconocido | `ProviderNotFoundError` |
| `GeminiScriptProvider` no creado | `ProviderConfigurationError` |
| `google.genai.errors.APIError` | `ProviderConfigurationError`, `ProviderUnavailableError`, `ProviderError` seguro |
| 401 / 403 autenticación rechazada | `ProviderConfigurationError` mensaje seguro |
| 429 cuota / rate limit | `ProviderUnavailableError` sin retry |
| 408 timeout API | `ProviderUnavailableError` |
| 500 / 503 proveedor no disponible | `ProviderUnavailableError` |
| 404 modelo no disponible | `ProviderUnavailableError` |
| 400 solicitud rechazada | `ProviderConfigurationError` |
| timeout red / `TimeoutException` | `ProviderUnavailableError` |
| conexión / red | `ProviderUnavailableError` |
| `UnknownApiResponseError` | `ProviderError` seguro |
| JSON inválido/incompleto/incompatible | `ProviderError` seguro |
| respuesta vacía | `ProviderError` seguro |
| cancelación | `OperationCancelled` → `JobState.CANCELLED` |
| proveedor cancelado no autorizado | `ProviderError` |

No hay `sys.exit`, no se cierra la app, no se reintenta automáticamente, no se muestran trazas en UI, no se convierten errores en éxito.

---

## Persistencia

- No se modifica `SQLiteProjectStore`.
- No se modifica `ProjectStore`.
- No se modifica `InMemoryProjectStore`.
- No se modifica `SettingsStore`, `AppSettings`, `settings.json`.
- No se modifica `CredentialStore.save/get_status/delete/is_available`.
- No se añade ninguna migración SQLite.
- No se cambia el esquema.
- No se añade clave API a ninguna tabla/archivo.
- No se guardan eventos/resultados de trabajos en SQLite automáticamente.
- `ScriptScreen`, en hilo principal, re-lee `app.store.get_project(project_id)`.
- Se conserva el proyecto original si hay fallo, cancelación o JSON inválido.
- Si tiene éxito:
  - `project.scenes = scenes` con todos los `Scene` validados.
  - `project.status = "guion"`.
  - `app.store.save_project(project)`.
  - Se guarda contra el `project_id` original capturado, incluso si el usuario navega a otro proyecto.
  - No se sobrescriben escenas antes de validar.
- `sync_scenes()` sigue guardando cambios manuales antes de generar.
- No se persiste ninguna clave API ni request/response.

---

## Archivos creados

- `relataia/providers/gemini_script.py`
- `tests/test_gemini_script.py`
- `docs/PHASE_3A.md`

## Archivos modificados

- `requirements.txt`: añade `google-genai>=3.7.0,<4`.
- `relataia/security/credentials.py`: añade `CredentialStore.get_api_key` interno; no cambia métodos existentes ni formato.
- `relataia/providers/errors.py`: `ProviderError` hereda `JobExecutionError`; mantiene `user_message`, `technical_detail`, mensajes seguros.
- `relataia/providers/registry.py`: registro por defecto conservado; `register_gemini`, `app_settings`, `credential_store`, `default`, `get_default` estable, `create_default_registry`.
- `relataia/providers/__init__.py`: exporta `GeminiScriptProvider`, `DEFAULT_MODEL`.
- `relataia/app.py`: crea registry con Gemini, pasa `app_settings` y `credential_store`, no guarda clave; Fase 3A.
- `relataia/ui/screens/script_screen.py`: selección `app.settings.script_provider`, no `get_default` silencioso, pill `Gemini`/`Simulado`, progreso, cancelación, no partial save, toast distinto.
- `relataia/ui/screens/settings_screen.py`: texto ajustado; **no rediseño**; no lógica de credenciales cambiada.
- `README.md`: documenta Fase 3A.
- No se modifica `render_screen.py`, `storyboard_screen.py`, `voice_screen.py`.
- No se modifica `SQLiteProjectStore`, `SettingsStore`, `AppSettings`, `CredentialStore.save/get_status/delete`, esquema SQLite, `settings.json`.

---

## Pruebas realizadas

No se han usado claves reales, credenciales de Windows reales, Internet ni servicios externos en los tests automáticos.

### Comandos ejecutados

```powershell
python -m compileall .
python -m unittest discover -s tests -v
python -m pip check
```

### Resultado

- `python -m compileall .`: correcto.
- `python -m unittest discover -s tests -v`: **88 pruebas correctas**.
- `python -m pip check`: `No broken requirements found.`

### Tests anteriores conservados

72 pruebas previas siguen presentes y pasando.

### `tests/test_gemini_script.py`

16 pruebas nuevas, todas con `CredentialStore` falso, `genai.Client` inyectado/fake, `FakeInteractions` y respuestas JSON predefinidas:

1. registro `gemini`, `mock` conservado, `get_default` mock.
2. request estructurada `interactions.create`, `model`, `response_format`, `schema`, `store=False`, `automatic_continuation=False`, `timeout`, `generation_config`, sin `api_key`.
3. prompt con datos `Project`, `AppSettings`, no confiable, sin `target_audience`, sin secreto.
4. proyecto original no modificado.
5. JSON inválido, vacío, incompleto, tipo incorrecto, campo extra, `NaN`, duplicado, `id`/ruta inyectada, etc. rechazados sin escenas parciales.
6. clave inexistente.
7. almacén seguro no disponible.
8. error al leer credencial sin secreto y sin `__cause__`.
9. `CredentialStoreUnavailableError`.
10. `google.genai.errors.APIError` 400/401/403/404/429/500/503 sin secreto, sin `__cause__`, sin retry.
11. timeout y conexión.
12. cancelación antes de la solicitud.
13. cancelación después de la solicitud; resultado descartado.
14. integración con `JobManager` con cliente mock; eventos sin secreto.
15. `improve_scene` no implementado sin llamada.
16. `CredentialStore` real con keyring fake Windows; `get_api_key`; no secreto en estado; no keyring real.

### Regresión

Se ejecutaron los tests existentes sin modificarlos ni eliminarlos:

- 20 `CredentialStore` / credenciales.
- 12 `SettingsStore`.
- 12 `SQLiteProjectStore`.
- 15 `JobManager`.
- 10 proveedores / mocks de Fase 2C.
- 3 mock data.
- SQLite sigue pasando incl. cascade, transacciones, reopen, no duplicados, `InMemoryProjectStore`.
- `SettingsStore` sigue pasando incl. atomic save, corrupt recovery, 15 fields, reset.
- `CredentialStore` sigue pasando con mocks; no key leakage; app con backend no disponible.
- `JobManager` sigue pasando; `ProviderError` como `JobExecutionError` no rompe tests.

---

## Verificación real de Gemini

**No se realizó ninguna llamada real a Gemini.** No se consumió cuota. No se verificó contra la API real. No se guardó ni mostró ninguna clave. Los tests solo usan mocks/fakes del SDK.

Esto no significa que Gemini real esté verificado. El código está preparado contra el SDK instalado, pero requiere una prueba manual autorizada por el usuario con una clave configurada.

---

## Procedimiento para verificar manualmente una generación real (autorización explícita)

Solo si el usuario autoriza y quiere gastar cuota:

1. `python -m pip install -r requirements.txt`.
2. Iniciar `python main.py`.
3. En **Configuración > Credenciales API**, guardar una clave API de **Google Gemini** en Windows Credential Manager. No escribirla en código, `.env`, `settings.json`, SQLite ni logs.
4. Confirmar estado **Configurada**.
5. En **Configuración > Proveedores externos > Guiones**, seleccionar **Gemini**, no `Simulado`.
6. Pulsar **Guardar configuración** si se usa ese mecanismo existente.
7. Abrir un proyecto existente o crear uno con idea y duración.
8. En **Guion**, comprobar pill `Gemini`, pulsar **Generar guion IA**.
9. Ver que el trabajo ocurre en segundo plano, progreso, y botón **Cancelar generación**.
10. Al `SUCCEEDED`, revisar escenas. Verificar que se guardaron en el proyecto correcto y que no hay escenas parciales.
11. Confirmar que no se crearon imágenes, audio ni vídeo.
12. Repetir seleccionando **Simulado** para comprobar que el proveedor simulado no llama a Gemini.
13. Comprobar fallo sin clave / con clave inválida: mensaje seguro, no secreto, proyecto anterior intacto.
14. Comprobar cancelación: `CANCELLED`, no `SUCCEEDED`, no partial save.
15. No mostrar ni copiar la clave en pantallazos, logs ni informes.

---

## Limitaciones pendientes

- **No se ha verificado una llamada real a Gemini.** Todo lo probado usa mocks/fakes. La disponibilidad real del modelo, cuota, clave y acceso de cuenta no pueden confirmarse sin una prueba manual autorizada.
- La cancelación no puede interrumpir una petición HTTP síncrona ya iniciada; se comprueba antes y después.
- No hay streaming.
- No hay reintentos automáticos.
- `improve_scene` no está implementado en Fase 3A, aunque el contrato lo requiere; lanza error seguro.
- No hay `GeminiScriptProvider` para `improve_scene`, `ImageProvider`, `VoiceProvider`, `VideoRenderer`.
- No hay Groq real.
- No hay imágenes reales, audio real, vídeo real, FFmpeg, subtítulos reales, música real.
- No hay `StoryboardScreen` ni `VoiceScreen` integradas con `JobManager`.
- `RenderScreen` sigue simulada.
- No hay selección visual nueva en `ScriptScreen`; se usa `app.settings.script_provider` existente.
- No se persisten jobs/eventos.
- `JobManager` sigue con un hilo trabajador.
- No se implementa Fase 3B ni ninguna fase posterior.
