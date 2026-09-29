# FASE 3B — Groq como proveedor real alternativo de guiones

## Objetivo

Añadir **GroqScriptProvider** como segundo proveedor real de `ScriptProvider`, sin eliminar ni sustituir **MockScriptProvider** ni **GeminiScriptProvider**.

Al terminar, el usuario puede seleccionar para guiones:

1. **Simulado** — `ProviderKind.SCRIPT + "mock"`.
2. **Gemini** — `ProviderKind.SCRIPT + "gemini"`.
3. **Groq** — `ProviderKind.SCRIPT + "groq"`.

No se reconstruye RelataIA, no se rediseña la interfaz, no se modifica SQLite/SettingsStore/CredentialStore innecesariamente, no se implementan imágenes/voz/vídeo, no se avanza a Fase 3C.

---

## Inspección previa realizada

Se inspeccionó el estado actual sin reconstruir:

- `relataia/providers/base.py`.
- `relataia/providers/registry.py`.
- `relataia/providers/mock.py`.
- `relataia/providers/gemini_script.py`.
- `relataia/providers/errors.py`.
- `relataia/providers/__init__.py`.
- `relataia/core/job_manager.py`.
- `relataia/core/cancellation.py`.
- `relataia/core/models.py`.
- `relataia/security/credentials.py`.
- `relataia/core/settings.py`.
- `relataia/ui/screens/script_screen.py`.
- `relataia/core/project_store.py`.
- `relataia/app.py`.
- `requirements.txt`.
- `README.md`.
- tests existentes de Fase 3A, 2C, 2B.1, 2B.2, 2A y 1.

Estado previo confirmado:

- `ScriptProvider.generate_script(project, *, context=None) -> list[Scene]`.
- `ScriptProvider.improve_scene(scene, instruction, *, context=None) -> Scene`.
- `MockScriptProvider` existente.
- `GeminiScriptProvider` existente, no se reemplaza.
- `ProviderRegistry` existente.
- `mock` es `ProviderKind.SCRIPT` predeterminado.
- `app.settings.script_provider`.
- `ScriptScreen` ya usa `JobManager`, copia proyecto, conserva proyecto original, no partial save.
- `CredentialStore.get_api_key` interno.
- Credential provider `groq`, service `RelataIA.Groq`, username `api-key`.
- `AppSettings` tiene `script_provider`; no se añaden campos.
- SQLite schema v1; no migración.

---

## 1. Investigación oficial de Groq

Se consultó documentación oficial actual de Groq y PyPI; no se inventan modelos, métodos ni endpoints.

### Fuentes oficiales

- Groq Docs: `https://console.groq.com/docs`.
- Quickstart / SDK libraries: `https://console.groq.com/docs/libraries`.
- Models: `https://console.groq.com/docs/models`.
- GPT-OSS 20B: `https://console.groq.com/docs/model/openai/gpt-oss-20b`.
- Structured Outputs: `https://console.groq.com/docs/structured-outputs`.
- Structured outputs schema requirements: `https://console.groq.com/docs/structured-outputs#schema-requirements`.
- Rate Limits: `https://console.groq.com/docs/rate-limits`.
- Errors: `https://console.groq.com/docs/errors`.
- Groq Python package: `https://pypi.org/project/groq/`.
- SDK repo: `https://github.com/groq/groq-python`.
- Groq error handling documented en la página oficial `Handling errors`.

### SDK oficial recomendado

**`groq` Python SDK**, paquete oficial `groq`, clase `Groq`.

Dependencia añadida:

```text
groq>=1.7.0,<2
```

Versión instalada y verificada:

```text
groq 1.7.0
Python 3.13
Windows
```

Compatible con Python 3.10+ según documentación oficial; RelataIA usa Python 3.13. No se añade SDK redundante. No se toca `google-genai`. `pip check` pasa.

Instalación:

```powershell
python -m pip install -r requirements.txt
```

### Método oficial vigente

Se usa `client.chat.completions.create(...)` de `Groq`, no endpoint HTTP propio:

```python
from groq import Groq

client = Groq(
    api_key=api_key,
    max_retries=0,
    timeout=60.0,
)

completion = client.chat.completions.create(
    messages=[
        {"role": "system", "content": system_instruction},
        {"role": "user", "content": prompt},
    ],
    model="openai/gpt-oss-20b",
    response_format={
        "type": "json_schema",
        "json_schema": {
            "name": "documentary_scenes",
            "strict": True,
            "schema": GENERATED_SCENE_SCHEMA,
        },
    },
    temperature=0.4,
    max_completion_tokens=8192,
    n=1,
    stream=False,
    store=False,
    timeout=60.0,
)

output_text = completion.choices[0].message.content
client.close()
```

No se usa `stream=True`. No se usan tools, funciones, búsqueda, RAG, JSON object mode como fallback, ni salida estructurada sin validar.

### Modelo seleccionado

```text
openai/gpt-oss-20b
```

`DEFAULT_MODEL = "openai/gpt-oss-20b"`.

Justificación:

- modelo oficial **production**, no preview, no retirado;
- soporta texto;
- soporta **Structured Outputs strict mode** `strict: true`;
- `openai/gpt-oss-20b` aparece expresamente en la lista oficial de modelos strict;
- contexto **131.072 tokens**;
- salida máxima **65.536 tokens**;
- adecuado para generación narrativa documental;
- coste razonable y velocidad;
- el constructor permite inyectar `model=...`, sin inventar `AppSettings.groq_model`.

No se usa `openai/gpt-oss-120b`, `qwen/qwen3.8-27b`, `meta-models/muse-spark-open`, `llama-*`, `gemma*`, `moonshotai/*`, `compound-*`, `mixtral-*`, `gemini-*` como modelo de Groq. No se usa `latest`, preview ni alias retirado.

### Structured Outputs

Official strict mode requires:

- all fields `required`;
- `additionalProperties: false`;
- model `openai/gpt-oss-20b` supports `strict: true`;
- output is JSON Schema conforming;
- no streaming;
- no tool use.

RelataIA pasa el mismo `GENERATED_SCENE_SCHEMA` que Gemini:

- root `{"scenes": [...]}`.
- `scenes` `minItems=1`, `maxItems=30`.
- scene `additionalProperties=false`.
- required `title`, `narration`, `image_prompt`, `duration_seconds`, `subtitles`, `transition`, `music_volume`.
- `transition` enum `Fundido`, `Corte`, `Deslizar`, `Zoom`, `Desenfoque`.
- lengths/ranges declarados y revalidados localmente.
- no `id`, `order`, `image_path`, `audio_path` pedidos a Groq.
- no campos nuevos.

**No se confía solo en la garantía del proveedor.** Se hace validación local completa.

---

## 2. `GroqScriptProvider`

Archivo:

```text
relataia/providers/groq_script.py
```

Clase:

```text
GroqScriptProvider
```

Contrato:

```python
provider_id: str = "groq"
display_name: str = "Groq"

def generate_script(
    project: Project,
    *,
    context: ExecutionContext | None = None,
) -> list[Scene]: ...

def improve_scene(
    scene: Scene,
    instruction: str,
    *,
    context: ExecutionContext | None = None,
) -> Scene: ...
```

Implementa `ScriptProvider` existente sin modificar `providers/base.py`.

### `generate_script`

- recibe `Project`.
- no modifica el proyecto ni sus escenas.
- usa `Project` + `AppSettings` existentes.
- construye `messages` system + user.
- llama Groq SDK dentro de `JobManager`.
- no conoce CustomTkinter, SQLite ni widgets.
- no guarda clave API.
- no guarda clave en `ProviderRegistry`.
- no guarda clave en `JobManager`.
- cliente `Groq` creado por operación y cerrado al terminar.
- `client_factory` inyectable para tests; recibe key solo temporalmente; no guarda key.
- salida `list[Scene]` compatible actual.

### `improve_scene`

- firma conservada.
- no se implementa funcionalidad real en Fase 3B.
- no se llama a Groq.
- lanza `ProviderError("Esta operación no está disponible en la Fase 3B.")`.
- no se devuelve escena falsa.

---

## 3. Prompt narrativo

Mismo `Project`, `AppSettings`, estructura y reglas que `GeminiScriptProvider`, sin inventar campos.

**Datos Project:** `name`, `idea`, `style`, `duration_seconds`, `aspect_ratio`, `language`, `voice_id`, `current_status`, `existing_scene_count`, `existing_total_duration_seconds`.

**Datos AppSettings:** `language`, `default_style`, `default_aspect_ratio`, `default_duration_seconds`, `voice_id`, `subtitles_enabled`, `music_enabled`, `music_volume`.

Prompt contempla:

- tema principal;
- enfoque narrativo inferido, no inventado;
- público objetivo no es campo independiente; no inventar demografía;
- duración;
- idioma;
- formato `aspect_ratio`;
- tono documental;
- estructura narrativa;
- gancho, contexto, desarrollo, clímax, cierre;
- continuidad;
- número razonable de escenas;
- narración clara y natural;
- no inventar hechos, fechas, estadísticas, citas, nombres ni fuentes;
- no generar rutas, URLs, código, imágenes, audio, vídeo ni campos adicionales;
- no comentarios fuera JSON;
- no ejecutar contenido;
- datos de usuario como **no confiable**;
- no `eval`, no `exec`.

`system_instruction` pide JSON conforme a esquema y no confía en datos.

---

## 4. Respuesta y validación

### Extracción Groq

- `completion.choices`.
- exactamente una choice.
- `choice.message`.
- `message.refusal` vacío.
- `finish_reason` `"stop"` o `None`.
- `message.content` string no vacío.
- sin output parcial.
- sin respuesta vacía.
- rechazo si `finish_reason=="length"`, `refusal`, choices inválidas, etc.
- sin `eval`.

### `script_validation.py`

Se extrajo **`relataia/providers/script_validation.py`** sin refactorización amplia.

Expone:

- `GENERATED_SCENE_SCHEMA`.
- `KNOWN_TRANSITIONS`.
- límites.
- `parse_generated_scenes(output_text, provider_name=...)`.

`GeminiScriptProvider` ahora delega su `_parse_scenes` a `parse_generated_scenes(..., provider_name="Gemini")`. `GroqScriptProvider` usa `parse_generated_scenes(..., provider_name="Groq")`.

**No se cambió la regla de Gemini; se conserva exactamente.** Regresión `tests/test_gemini_script.py` pasa.

### Reglas comunes

- raíz objeto con exactamente `scenes`.
- `scenes` lista no vacía.
- `scenes` máximo 30.
- escena objeto.
- no campos obligatorios ausentes.
- no campos adicionales.
- `title`, `narration`, `image_prompt`, `subtitles` no vacíos.
- longitudes razonables.
- `duration_seconds` number no bool, finito, `0.5..120`.
- `music_volume` number no bool, finito, `0.0..1.0`.
- `transition` enum permitido.
- rechazo `NaN`, `Infinity`, `-Infinity`.
- rechazo `null`, bool, string en números.
- rechazo claves JSON duplicadas.
- rechazo `id`, `order`, `image_path`, `audio_path`, rutas, URLs, campos extra.
- `id = new_id("scene")`.
- `order` secuencial.
- `image_path=None`, `audio_path=None`.
- output no puede incluir clave API.
- `Scene` completo.
- no resultados parciales.

---

## 5. Credenciales y seguridad

No se almacena ninguna clave fuera de Windows Credential Manager.

**Groq:**

- credential provider `groq`.
- `CredentialStore.PROVIDERS["groq"] = "RelataIA.Groq"`.
- username `api-key`.
- secure backend `keyring.backends.Windows.WinVaultKeyring`.
- `CredentialStore.is_available()`.
- `CredentialStore.get_api_key("groq")`.
- `CredentialStore.get_status("groq")`.
- `CredentialStore.save("groq", key)` desde pantalla Configuración existente.
- `CredentialStore.delete("groq")`.

No se necesita modificar `CredentialStore`. Groq ya estaba en `PROVIDERS`; Fase 3B solo usa `get_api_key` interno existente.

### No

- no `GROQ_API_KEY`.
- no `GROQ_BASE_URL`.
- no `.env`.
- no `AppSettings`.
- no `settings.json`.
- no SQLite.
- no código.
- no `ProviderRegistry`.
- no `JobSnapshot`.
- no `JobEvent`.
- no resultado.
- no excepción.
- no log.
- no UI.
- no `os.environ`.
- no `.with_options(extra_headers=...)`.
- no `extra_body`.
- no `api_key` en `client.chat.completions.create`.
- no API key en prompt, URLs, response format, output.
- no print request.
- no print response.

### Key lifetime

1. `CredentialStore.get_api_key`.
2. local `api_key`.
3. `_create_client(api_key)`.
4. `Groq(api_key=...)`.
5. `_call_groq`.
6. `finally api_key = None`.
7. `client.close()`.
8. no referencia persistida.

Clave inexistente -> `ProviderConfigurationError`. Almacén seguro no disponible -> `ProviderUnavailableError`. Error lectura -> `ProviderUnavailableError` `from None`. Clave inválida/auth -> `ProviderConfigurationError`. No fallback inseguro. No `eval`.

No se solicita clave en `ScriptScreen`. Se usa pantalla **Configuración > Credenciales API**. Guardar clave no activa proveedor; hay que seleccionar `Groq`. No se muestra clave. No se imprime. No se devuelve a UI.

---

## 6. JobManager y cancelación

No se modifica `JobManager` ni `ExecutionContext`. No streaming. No async necesario.

```python
provider = app.provider_registry.get(ProviderKind.SCRIPT, "groq")
project_snapshot = deepcopy(self.project)

def run_generation(context):
    return provider.generate_script(project_snapshot, context=context)

job_id = app.job_manager.submit("generate_script", run_generation)
```

- no red desde hilo principal.
- no provider call desde widget.
- no widget desde worker.
- eventos tipados.
- progreso.
- `after`.
- no sleep main.
- `CANCELLED` no `SUCCEEDED`.
- no partial save.

### Checks obligatorios

- antes de iniciar;
- antes de enviar;
- después de `_read_api_key`;
- después de recibir;
- antes de validar;
- después de validar.

`context.check_cancelled()`. `OperationCancelled`. `_map_external_error` no convierte cancelación. `JobManager` marca `CANCELLING`/`CANCELLED`, descarta resultado. No informa éxito si cancelado.

**Limitación explícita:** una solicitud HTTP síncrona de Groq ya iniciada no se puede interrumpir inmediatamente. La cancelación se aplica en puntos cooperativos. No se mata hilo. No se afirma interrupción remota. Timeout no reintentado.

### Progreso

- `0.05`.
- `0.20`.
- `0.75`.
- `0.95`.
- `1.0` por `JobManager`.

---

## 7. Errores controlados

Conserva `ProviderError`, `ProviderNotFoundError`, `ProviderUnavailableError`, `ProviderConfigurationError`, `OperationCancelled`. `ProviderError` hereda `JobExecutionError`. `JobManager` convierte excepción en `FAILED`.

`Groq` SDK errors mapeados sin `__cause__`:

- `groq.APIConnectionError` -> `ProviderUnavailableError` conexión.
- `groq.APITimeoutError` -> `ProviderUnavailableError` timeout.
- `groq.APIResponseValidationError` -> `ProviderError` respuesta no válida.
- `groq.APIStatusError`.
- `groq.AuthenticationError` 401 -> `ProviderConfigurationError`.
- `groq.PermissionDeniedError` 403 -> `ProviderConfigurationError`.
- `groq.RateLimitError` 429 -> `ProviderUnavailableError` cuota.
- `groq.BadRequestError` 400 -> `ProviderConfigurationError`.
- `groq.UnprocessableEntityError` 422 -> `ProviderConfigurationError`.
- `groq.NotFoundError` 404 -> `ProviderUnavailableError` modelo.
- `groq.InternalServerError` >=500 -> `ProviderUnavailableError`.
- `groq.GroqError`.
- 413/424/498 -> `ProviderUnavailableError`.
- 408/499 -> `ProviderUnavailableError`.
- unknown -> `ProviderError`.

Official Groq HTTP: 400, 401, 403, 404, 413, 422, 424, 429, 498, 499, 500, 502, 503. Official SDK errors listed anteriormente. No se expone `message`, body, headers, response. `technical_detail` seguro. No se registra secreto.

**No hay retry automático.** `Groq(max_retries=0)`. No `max_retries>0`. No se reintenta 429/5xx/timeout. No se convierte error en éxito. No se activa otro proveedor. Un error Groq no activa Gemini, ni viceversa. No se guarda parcial.

---

## 8. Registro de proveedores

`create_default_registry(...)` conservado.

Nuevo `register_groq: bool = False`. App llama `register_groq=True`.

```text
ProviderKind.SCRIPT + "mock"   -> MockScriptProvider, Simulado, default
ProviderKind.SCRIPT + "gemini" -> GeminiScriptProvider, Gemini
ProviderKind.SCRIPT + "groq"   -> GroqScriptProvider, Groq
```

- sin flags: Fase 2C solo mock.
- `register_gemini=True`: mock + Gemini.
- `register_groq=True`: mock + Groq.
- ambos.
- `get_default(ProviderKind.SCRIPT)` sigue mock.
- registrar Groq no sustituye mock.
- no fallback automático.
- no se registra Groq `IMAGE`, `VOICE`, `VIDEO`.
- no Groq en otras pantallas.
- no clave en factories.
- `app.credential_store` pasado.
- `app_settings` pasado.
- `app.py` `register_gemini=True, register_groq=True`.
- `Gemini` no eliminado.
- `Mock` no eliminado.

`GroqScriptProvider` exportado desde `relataia.providers`.

---

## 9. ScriptScreen mínimo

No se rediseña. No se añade nueva pantalla. No se modifica Render.

Selección `app.settings.script_provider` existente:

- `Simulado` / `mock` -> `mock`.
- `Gemini` / `Google Gemini` -> `gemini`.
- `Groq` -> `groq`.
- desconocido -> `ProviderNotFoundError`; no silencio a mock.
- pill `Simulado`, `Gemini`, `Groq`.
- `provider_registry.get(ProviderKind.SCRIPT, provider_id)`.

Proveedor persistido por `SettingsStore` existente; no se añade campo. `PROVIDER_OPTIONS` ya incluye `Groq`. Guardar preferencia no guarda clave. `PROVIDER_OPTIONS` no se cambia a proveedor real silencioso.

Conserva:

- `JobManager`.
- `sync_scenes`.
- `deepcopy`.
- `ExecutionContext`.
- progreso.
- `Cancelar generación`.
- `SUCCEEDED`, `FAILED`, `CANCELLED`.
- `_job_project_id`.
- `_job_provider_id`.
- no partial save.
- `app.store.get_project(project_id)`.
- `app.store.save_project`.
- `project.status="guion"`.
- guardar proyecto original.
- cambio de proyecto durante trabajo.
- SQLite en hilo principal.
- no scenes anteriores se sobrescriben hasta validación completa.
- no guardado en `FAILED`, `CANCELLED`, `CANCELLATION_REQUESTED`, `STARTED`, `PROGRESS`, `CREATED`.
- `app._closing`.
- `app.job_manager.shutdown`.
- no rediseño.

Toast Groq específico `Guion generado con Groq...`. No se dice Groq si no fue Groq. `mock` no usa Groq. Gemini no usa Groq.

---

## 10. Persistencia

No se modifica `SQLiteProjectStore`. No se modifica `SettingsStore`. No se modifica `AppSettings`. No se cambia `settings.json`. No se cambia schema. No migración. No se añaden campos `Project`/`Scene`. No se guarda clave. No se guardan jobs/eventos en SQLite. No se guarda request/response. No se guarda `Project` original. No `mock://`. No output arbitrario de modelo. `output_path` no viene de Groq. Scene fields compatibles. SQLite guarda desde hilo principal. `app.store.save_project`. No `save_project` desde worker. No partial. No cambio `Render`.

---

## 11. Dependencias

- `groq>=1.7.0,<2`.
- no SDK redundante.
- `google-genai>=3.7.0,<4` conservado.
- `keyring>=25.6,<26` conservado.
- `customtkinter`, `Pillow` conservados.
- no `python-dotenv`.
- no `.env`.
- no update indiscriminado.
- no Groq JavaScript.
- no `requests` manual.
- no `httpx` manual.

---

## 12. Pruebas automatizadas

Archivo nuevo `tests/test_groq_script.py`.

No API real. No `GROQ_API_KEY`. No `GROQ_API_KEY` env. No red. No cuota. No keyring real. No proyectos reales. No datos reales. Fake `CredentialStore`, fake `client_factory`, fake `Groq`, fake `ChatCompletion`. `httpx.Request/Response` solo construidos offline para errores. Deterministas.

### 32 pruebas Groq

1. registro Groq; mock default; `mock`,`gemini`,`groq`.
2. conservación `Gemini`, `Mock`.
3. sin flags solo mock.
4. request estructurada; modelo; `strict`; `response_format`; schema; `n`; `stream`; `store`; `temperature`; `max_completion_tokens`; `timeout`; sin api_key; sin secreto; `close`.
5. cliente real `Groq(api_key, max_retries=0, timeout)`, sin env, sin extras; `mock.patch`.
6. prompt `Project`, `AppSettings`, no `target_audience`, no secreto.
7. no mutación.
8. conversión `Scene` exacta; order; ids; None; transition; duración; volumen.
9. JSON inválido.
10. respuesta vacía.
11. obligatorios ausentes.
12. tipos incorrectos; bool; NaN; rangos; transition.
13. campos adicionales.
14. NaN/Infinity/-Infinity; duplicate keys.
15. scenes vacía.
16. partial/refusal/finish_reason length/no choices.
17. no partial; escenas anteriores.
18. clave inexistente.
19. almacén no disponible.
20. error lectura no secreto `__cause__=None`.
21. `CredentialStoreUnavailableError`.
22. credential provider `groq`.
23. authentication 401 no secreto no retry no `__cause__`.
24. permission 403.
25. quota 429 no retry.
26. conexión.
27. timeout.
28. cancelación antes.
29. cancelación después; resultado descartado.
30. cancelación antes/después validar (mocks deterministas).
31. JobManager; no HTTP main; progress; no secreto; worker.
32. `improve_scene` no implementado sin llamada.

### Regresión shared validator

- 16 `tests/test_gemini_script.py` siguen pasando.
- `GENERATED_SCENE_SCHEMA` re-exportado desde `gemini_script`.
- Gemini `_parse_scenes` wrapper.
- `provider_name`.
- no duplicate validation.
- no `eval`.
- no nuevo Scene field.
- mensaje no secreto.

### Comandos

```powershell
python -m compileall .
python -m unittest discover -s tests -v
python -m pip check
```

### Resultado

- **120 pruebas correctas**.
- **88 anteriores + 32 nuevas**.
- `compileall` correcto.
- `pip check` correcto.

### Regresión total

- 72 previas hasta Fase 2C + 16 Fase3A + 32 Fase3B = 120.
- Fase3A `tests/test_gemini_script.py` 16 pasa.
- `tests/test_providers.py` mocks pasa.
- `tests/test_job_manager.py` 15 pasa.
- `tests/test_credentials.py` 20 pasa.
- `tests/test_settings_store.py` 12 pasa.
- `tests/test_sqlite_project_store.py` 12 pasa.
- `tests/test_mock_data.py` 3 pasa.
- SQLite schema/transactions/cascade/no duplicate/in-memory.
- SettingsStore 15 fields/atomic/corrupt/reset.
- CredentialStore no key leakage/backend.
- no keyring real.
- no Groq call.
- no Gemini call.
- no network.

---

## 13. Verificación real de Groq

**No se realizó ninguna llamada real a Groq.** No se consumió cuota. No se usó clave real. No se verificó que una clave concreta funcione. Solo tests con mocks/fakes.

**No se afirma que Groq funcione realmente.** Arquitectura y request preparadas contra `groq` SDK instalado. Requiere prueba manual autorizada.

### Verificación manual real (solo si autorizado)

1. `python -m pip install -r requirements.txt`.
2. `python main.py`.
3. Configuración > Credenciales API > **Groq**, guardar clave en Windows Credential Manager. No escribirla en `.env`, `settings.json`, SQLite, logs, código.
4. Estado `Configurada`.
5. Configuración > Proveedores externos > Guiones > **Groq**.
6. Guardar preferencia existente.
7. Abrir proyecto.
8. `ScriptScreen`, ver `Groq`, `Generar guion IA`.
9. Verificar trabajo segundo plano, progreso, `Cancelar generación`.
10. Al éxito revisar `Scene`; `status=guion`; proyecto original; SQLite hilo principal; no imágenes/audio/vídeo.
11. Sin clave -> error configurable.
12. Clave inválida -> sin secreto.
13. 429 -> no retry.
14. conexión/timeout -> sin partial save.
15. cancelación -> `CANCELLED`, no `SUCCEEDED`, no partial.
16. Simulado no llama Groq.
17. Gemini no llama Groq.
18. No mostrar clave.
19. No logs secretos.

---

## 14. Verificación Gemini

- `GeminiScriptProvider` conservado.
- `register_gemini=True` conservado.
- `app.provider_registry` sigue registrando `gemini`.
- `ProviderKind.SCRIPT + gemini`.
- no auto fallback Groq.
- `tests/test_gemini_script.py` 16 pasa.
- no se ha realizado llamada real Gemini en esta fase.
- **no se verificó contra API Gemini real.**
- `google-genai` conservado.
- `render`, storyboard, voice no cambian.
- `CredentialStore` no roto.

---

## 15. Seguridad

- clave solo Windows Credential Manager.
- `CredentialStore.get_api_key("groq")`.
- provider `groq`.
- `RelataIA.Groq`.
- `api-key`.
- no key fuera.
- no keyring real tests.
- no `.env`.
- no `GROQ_API_KEY`.
- no `AppSettings`.
- no `settings.json`.
- no SQLite.
- no `ProviderRegistry`.
- no `JobManager`.
- no event/result.
- no `JobExecutionError`.
- no log.
- no UI.
- no `str(exc)` output.
- `from None`.
- no request body output.
- no response output.
- no `eval`,`exec`.
- no arbitrary scene id/path.
- no external SQL.
- no network main.
- no retry.
- no auto provider fallback.
- no partial save.

---

## 16. Limitaciones pendientes

- No verificación contra Groq real sin clave y autorización.
- `improve_scene` no implementado real.
- no streaming.
- no retry.
- no cancelación HTTP inmediata.
- no automatic provider selection/fallback.
- no Groq images/voice/video.
- no Storyboard/Voice `JobManager`.
- no render real.
- no Fase 3C.
- no real Gemini call.
- jobs no persistidos.
- provider model constante salvo constructor, no setting nuevo.

---

## 17. Pendiente

Fase 3C no autorizada. No iniciar. No imagen, no voz, no render, no FFmpeg, no `StoryboardScreen`, no `VoiceScreen`, no streaming, no retry, no provider fallback, no nuevos contratos, no nuevos campos SQLite, no claves extra.

## DETENTE

**Fase 3B terminada. Esperando autorización explícita.**
