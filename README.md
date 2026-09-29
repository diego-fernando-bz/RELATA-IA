# RelataIA

Aplicación de escritorio para Windows que transforma una idea en un video documental narrativo animado para TikTok, YouTube Shorts y otras plataformas verticales.

### Fase 3D.1 añadida

- `MockVoiceProvider` funcional sin contrato nuevo.
- `synthesize` produce WAV local PCM mono 16-bit 8kHz `.wav`, no voz humana/TTS.
- `ProviderRegistry` existente, `ProviderKind.VOICE + mock`, no duplicate/default change.
- `JobManager`, `ExecutionContext`, cancellation, safe `ProviderError`.
- no `Scene.audio_path`, no SQLite, no UI, no API/keys, no dependency, no Fase 3D.2.
- `docs/PHASE_3D_1.md`.

## Fase actual: FASE 4A — Arquitectura de montaje y composición de vídeo

RelataIA conserva todas las fases anteriores. La Fase 4A añade `CompositionBuilder`, `CompositionValidator`, `Composition`, `VideoProfile` y `CompositionScene` en `relataia/core/composition.py`, integradas en `RenderScreen` para preparar composiciones a partir de proyectos existentes usando `JobManager`. No se implementa renderizado real ni exportación MP4.

### Fase 1 conservada

- Interfaz CustomTkinter completa.
- Flujo simulado completo.
- No rediseño visual.
- No se eliminan funcionalidades.
- No conecta APIs reales.
- No genera imágenes reales.
- No genera voz real.
- No renderiza videos MP4 reales.
- No usa servicios de pago.
- Permite recorrer el flujo completo con proyectos de ejemplo.

### Fase 2A añadida

- `SQLiteProjectStore`.
- Base de datos automática en `data/relataia.db`.
- Tablas `projects`, `scenes`, `schema_migrations`.
- Clave foránea `scenes.project_id -> projects.id`.
- `ON DELETE CASCADE`.
- `PRAGMA foreign_keys = ON`.
- Transacciones.
- Consultas parametrizadas.
- Índices.
- `PRAGMA user_version`.
- `schema_migrations`.
- Preparación para migraciones futuras.
- Persistencia de todos los campos actuales de `Project` y `Scene`.
- `app.store` usa `SQLiteProjectStore` como almacenamiento principal.
- Se conserva `ProjectStore`.
- Se conserva `InMemoryProjectStore` para pruebas.
- Proyectos de demostración se siembran solo en instalación inicial con base vacía.
- No duplica demos al reiniciar.
- No sobrescribe proyectos del usuario.
- No guarda claves API.
- No conecta `Gemini`, `Groq`, `Pollinations`, `Edge TTS` ni `FFmpeg`.
- No comienza Fase 2B.

### Fase 2B.1 añadida

- `SettingsStore` en `relataia/core/settings_store.py`.
- Preferencias persistentes en `data/settings.json`.
- Los 15 campos de `AppSettings` se guardan y recuperan.
- Carga al arrancar; `app.settings` conserva la misma referencia.
- Solo se escribe al pulsar **Guardar configuración**.
- Validación por campo con valores predeterminados y avisos.
- Guardado atómico con archivo temporal, `fsync` y `os.replace`.
- JSON corrupto, vacío o ilegible no impide el arranque.
- Copia de recuperación `data/settings.corrupt.json` sin sobrescribir una existente.
- No se implementan claves API, proveedores reales ni Fase 2B.2/2C en esa fase.

### Fase 2B.2 añadida

- `CredentialStore` en `relataia/security/credentials.py`.
- Uso de `keyring` con Windows Credential Manager.
- Verificación estricta del backend `WinVaultKeyring`.
- Proveedores permitidos: Google Gemini y Groq.
- Guardar, consultar estado y eliminar credenciales.
- La interfaz nunca recupera ni muestra una clave guardada.
- Campo enmascarado con botón Mostrar/Ocultar solo para la escritura actual.
- Estados: `Configurada`, `No configurada` y `Almacén seguro no disponible`.
- Sin fallback a texto plano, archivos, SQLite o `settings.json`.
- Guardar una clave no conecta ni activa el proveedor.
- No se implementan llamadas HTTP, proveedores reales ni render en esa fase.

### Fase 2C añadida

- `relataia/core/cancellation.py`: token cooperativo y contexto de ejecución.
- `relataia/core/job_manager.py`: trabajos en segundo plano, estados, progreso, eventos y cancelación.
- `relataia/providers/registry.py`: registro centralizado de proveedores.
- `relataia/providers/mock.py`: proveedores simulados de guion, imagen, voz y vídeo.
- `relataia/providers/errors.py`: errores controlados de proveedores.
- `app.provider_registry` y `app.job_manager` disponibles de forma centralizada.
- `ScriptScreen` y `RenderScreen` usan trabajos en segundo plano, muestran progreso y permiten cancelar.
- Los eventos se consumen con `after()` en el hilo principal; el hilo trabajador nunca modifica widgets.
- `StoryboardScreen` y `VoiceScreen` conservan sus acciones simuladas instantáneas y quedan preparadas para adoptar el mismo patrón.
- No se implementan Gemini, Groq, Pollinations, Edge TTS, FFmpeg, HTTP, imágenes reales, audio real ni vídeo real.
- No se avanza a la Fase 3.

### Fase 3A añadida

- `GeminiScriptProvider` real en `relataia/providers/gemini_script.py`.
- SDK oficial `google-genai` (`google-genai>=3.7.0,<4`, verificado `3.7.0`).
- Interactions API actual de Google Gemini: `genai.Client(api_key=...)` + `client.interactions.create(...)`.
- Modelo `gemini-4-hydrogen`.
- Salida estructurada JSON con `response_format`, validación propia y conversión a `Scene`.
- Clave **Google Gemini** exclusivamente mediante `CredentialStore.get_api_key("gemini")` y Windows Credential Manager `RelataIA.Gemini` / `api-key`.
- Nuevo método interno `CredentialStore.get_api_key`; no expone claves en UI, jobs, eventos, resultados, logs, SQLite, `settings.json`, `.env` ni documentación.
- `ProviderRegistry` conserva `mock` predeterminado y añade `gemini`; `app.provider_registry` se crea con `register_gemini=True`.
- Selección `app.settings.script_provider`: `Simulado`/`mock` → simulado; `Gemini` → real; desconocido no se sustituye silenciosamente.
- `ScriptScreen` usa `JobManager` para generación real; progreso, cancelación, error, no partial save, persistencia en proyecto original.
- `store=False`, `automatic_continuation=False`, timeout 60 s, `HttpRetryOptions(attempts=1)`, sin retry; cierra cliente.
- No se implementa `improve_scene` real en esta fase.
- No se modifica `RenderScreen`, `StoryboardScreen`, `VoiceScreen`, `SQLiteProjectStore`, `SettingsStore`, `AppSettings`, `CredentialStore.save/get_status/delete`, schema SQLite ni `settings.json`.
- No se implementa Groq, imagen, audio, vídeo, FFmpeg ni Fase 3B en Fase 3A.
- **No se ha realizado una llamada real a Gemini en pruebas automáticas.** Ver `docs/PHASE_3A.md`.

### Fase 3B añadida

- `GroqScriptProvider` real en `relataia/providers/groq_script.py`.
- SDK oficial `groq` (`groq>=1.7.0,<2`, verificado `1.7.0`).
- Método oficial `Groq(api_key=...)` + `client.chat.completions.create(...)`.
- Modelo production `openai/gpt-oss-20b`.
- Structured Outputs `response_format.type="json_schema"`, `strict=true`, `additionalProperties=false`.
- Clave **Groq** exclusivamente mediante `CredentialStore.get_api_key("groq")` y Windows Credential Manager `RelataIA.Groq` / `api-key`.
- `max_retries=0`, `timeout=60`, `max_completion_tokens=8192`, `n=1`, `stream=false`, `store=false`; no retry automático.
- `ProviderRegistry` conserva `mock`, añade `groq`, mantiene `gemini`; `app.provider_registry` crea `register_groq=True`.
- `mock` sigue predeterminado; no hay selección automática ni fallback entre proveedores.
- Selección `app.settings.script_provider`: `Simulado`, `Gemini`, `Groq`.
- `ScriptScreen` conserva `JobManager`, progreso, cancelación, no partial save, proyecto original, persistencia SQLite en hilo principal.
- Validación común `relataia/providers/script_validation.py`, reutilizada por Gemini y Groq.
- No se implementa `improve_scene` real para Groq.
- No se modifica `RenderScreen`, `StoryboardScreen`, `VoiceScreen`, SQLite, `SettingsStore`, `AppSettings`, schema, `CredentialStore`.
- No imagen, voz, vídeo, streaming, FFmpeg, Fase 3C.
- **No se ha realizado una llamada real a Groq en pruebas.** Ver `docs/PHASE_3B.md`.

### Fase 3C.1 añadida

- `GeminiImageProvider` real en `relataia/providers/gemini_image.py`.
- `ImageProvider` sin cambios.
- Modelo `gemini-nano-banana-2.1`, `client.interactions.create`, output `output_image.data` base64 + `mime_type`.
- No nueva dependencia; `google-genai`, `Pillow`.
- `ProviderKind.IMAGE + gemini`; `mock` sigue default; `MockImageProvider`.
- app `register_gemini_image=True`.
- clave **Google Gemini** existente `CredentialStore.get_api_key("gemini")`, `RelataIA.Gemini`, `api-key`; no `.env`, no `GEMINI_API_KEY`, no `GOOGLE_API_KEY`, no keyring changes.
- `output_path`, `.png/.jpg/.jpeg/.webp`, `Pillow`, temp + `os.replace`, output exists/non-empty/verified, no partial, no temp, no arbitrary scene path.
- `timeout=60`, `HttpRetryOptions(attempts=1)`, `stream=false`, `store=false`, no retry, no auto fallback, no startup HTTP, no HTTP main.
- cancellación cooperativa; no in-flight HTTP cancellation; `JobManager` patrón documentado.
- no Storyboard buttons, no `scene.image_path` save, no voice/audio/video/render, no Fase 3C.2.
- **No se ha realizado llamada real ni generación real con Gemini image API.** Ver `docs/PHASE_3C_1.md`.

### Fase 3C.2 añadida

- `MockImageProvider` adaptado: crea imágenes locales válidas `MOCK`, `NOT AI-GENERATED`, `.png/.jpg/.jpeg/.webp`, `Pillow`, temp + `os.replace`, no red/no key/no IA, no scene mutation.
- Storyboard por escena: ver/editar prompt, preview, placeholder, `Generar imagen`, `Regenerar imagen`, `Cancelar`, estado/progreso, Mock.
- `JobManager`, `ExecutionContext`, `poll_events_for`, `after`, main-thread UI; no duplicate scene, no main block, `on_close`.
- `JobManager.submit("generate_image",...)`, output unique `data/images/<project>/<scene>/image_<uuid>.png`.
- regeneration non-destructive: old `image_path`/file until new verified + SQLite success; no partial/temp; old not delete.
- `Scene.image_path` already persisted SQLite; no schema/migration; no image DB; existing NULL.
- `GeminiImageProvider` preserved not called; mock default; no auto selection/fallback; no `Gemini`/`Groq` changes.
- no voice/render/FFmpeg/Fase siguiente. `docs/PHASE_3C_2.md`.

### Fase 3D.2 añadida

- Storyboard `generate_scene_audio`, `cancel_audio`, `play_scene_audio`, `stop_audio`, states `Sin audio`, `Generando`, `Audio disponible`, `Error`, `Cancelado`, `Cancelando`.
- `JobManager.submit("generate_voice",...)`, `ExecutionContext`, `poll_events_for`, `after`, no worker widget, no main HTTP.
- `MockVoiceProvider` only active; no TTS, key, network, new dep.
- `data/audio/<safe_project_id>/<safe_scene_id>/audio_<uuid4>.wav`; `scene.audio_path` relative; `scene.image_path` preserved.
- no schema/migration/`Scene` changes; `audio_path` existing `scenes.audio_path`.
- regeneration no destructive; old output/reference preserved on failure/cancel; no partial/temp.
- WAV `wave` check; `winsound` `SND_ASYNC` + `SND_PURGE`, no blocking, no `winsound.Stop`, no hardware test.
- no music/render/subtitle sync/Fase 3E.
- `docs/PHASE_3D_2.md`.

### Fase 4A añadida

- `relataia/core/composition.py`: `VideoProfile`, `CompositionScene`, `Composition`, `CompositionBuilder`, `CompositionValidator`.
- `build_comcomposition(project, profile)` y `validate_composition(composition)` funciones de conveniencia.
- Duración de escena: audio real si existe, `duration_seconds` de escena, `project.duration_seconds / num_scenes`, o `4.0s` por defecto.
- Validación de imágenes (Pillow) y audios (`wave`).
- `RenderScreen`: `get_default(ProviderKind.VIDEO)`, progreso, `submit("generate_...")`, eventos `CREATED`/`STARTED`/`PROGRESS`/`SUCCEEDED`/`FAILED`/`CANCELLED`, `after(80)`, poll, `app._closing`.
- No renderizado real MP4, no FFmpeg, no esquema SQLite, no nuevas dependencias.
- `docs/PHASE_4A.md`.

## Tecnologías

- Python 3.11+ (probado con Python 3.13)
- CustomTkinter
- Pillow
- keyring con Windows Credential Manager
- `google-genai` SDK oficial de Gemini (solo Fase 3A, texto)
- `groq` SDK oficial de Groq (solo Fase 3B, texto)
- SQLite mediante `sqlite3` de la librería estándar
- Arquitectura preparada para Gemini/Groq, Pollinations, Edge TTS y FFmpeg en fases posteriores.

## Estructura

```text
RelataIA/
├─ main.py
├─ requirements.txt
├─ README.md
├─ docs/
│  ├─ PHASE_1.md
│  ├─ PHASE_2A.md
│  ├─ PHASE_2B_1.md
│  ├─ PHASE_2B_2.md
│  ├─ PHASE_2C.md
│  ├─ PHASE_3A.md
│  ├─ PHASE_3B.md
│  ├─ PHASE_3C_1.md
│  ├─ PHASE_3C_2.md
│  ├─ PHASE_3D_1.md
│  ├─ PHASE_3D_2.md
│  └─ PHASE_4A.md
├─ data/
│  ├─ relataia.db                 # se crea automáticamente; no incluir en git
│  └─ settings.json               # se crea al guardar; no incluir en git
├─ relataia/
│  ├─ __init__.py
│  ├─ app.py
│  ├─ core/
│  │  ├─ __init__.py
│  │  ├─ cancellation.py
│  │  ├─ composition.py
│  │  ├─ job_manager.py
│  │  ├─ mock_data.py
│  │  ├─ models.py
│  │  ├─ project_store.py
│  │  ├─ settings.py
│  │  └─ settings_store.py
│  ├─ providers/
│  │  ├─ __init__.py
│  │  ├─ base.py
│  │  ├─ errors.py
│  │  ├─ gemini_image.py
│  │  ├─ gemini_script.py
│  │  ├─ groq_script.py
│  │  ├─ mock.py
│  │  ├─ registry.py
│  │  └─ script_validation.py
│  ├─ security/
│  │  ├─ __init__.py
│  │  └─ credentials.py
│  └─ ui/
│     ├─ __init__.py
│     ├─ components.py
│     ├─ icons.py
│     ├─ theme.py
│     └─ screens/
│        ├─ __init__.py
│        ├─ base.py
│        ├─ dashboard.py
│        ├─ project_wizard.py
│        ├─ render_screen.py
│        ├─ script_screen.py
│        ├─ settings_screen.py
│        ├─ storyboard_screen.py
│        └─ voice_screen.py
└─ tests/
   ├─ test_credentials.py
   ├─ test_composition.py
   ├─ test_gemini_image.py
   ├─ test_gemini_script.py
   ├─ test_groq_script.py
   ├─ test_storyboard_audio.py
   ├─ test_storyboard_image_import.py
   ├─ test_storyboard_images.py
   ├─ test_voice_provider.py
   ├─ test_job_manager.py
   ├─ test_mock_data.py
   ├─ test_providers.py
   ├─ test_settings_store.py
   └─ test_sqlite_project_store.py
```

## Ejecución en Windows

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Si `python` no se reconoce, usa `py`:

```powershell
py -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
py main.py
```

Al arrancar, `RelataIAApp` crea `data/relataia.db` automáticamente. Si la base está vacía y es una instalación inicial, inserta los tres proyectos de demostración. No se vuelven a insertar al reiniciar.

## Persistencia SQLite

`app.store` es `SQLiteProjectStore`.

```text
F:\RelataIA\data\relataia.db
```

`ProjectStore` permanece como contrato. Las pantallas siguen usando `app.store`; no conocen SQLite.

`Project` y `Scene` no se eliminan ni se rompen. SQLite persiste todos los campos actuales:

- Proyecto: `id`, `name`, `idea`, `style`, `duration_seconds`, `aspect_ratio`, `language`, `voice_id`, `status`, `output_path`, `created_at`, `updated_at`, `scenes`.
- Escena: `id`, `order`, `title`, `narration`, `image_prompt`, `duration_seconds`, `image_path`, `audio_path`, `subtitles`, `transition`, `music_volume`.

`scenes` usa `scene_order`. `order` se mapea sin cambiar el modelo.

## Preferencias persistentes

`app.settings` es un `AppSettings` cargado al arrancar mediante `SettingsStore`.

```text
F:\RelataIA\data\settings.json
```

- Se guardan los 15 campos de `AppSettings`.
- La escritura ocurre solo al pulsar **Guardar configuración**.
- `Restablecer` devuelve los valores predeterminados en memoria; se confirman al guardar.
- La misma instancia `app.settings` se conserva al guardar y al restablecer.
- Los valores inválidos o ausentes usan el predeterminado de ese campo y generan un aviso.
- Las claves desconocidas se ignoran.
- El guardado es atómico: temporal en el mismo directorio, `flush`, `fsync` y `os.replace`.
- Si el JSON está corrupto, vacío o ilegible, la app arranca con valores predeterminados y conserva `data/settings.corrupt.json` (sin sobrescribir una copia previa).
- No se guardan claves API ni credenciales en este archivo.

## Credenciales API

`app.credential_store` es un `CredentialStore`.

- Las claves se guardan con `keyring` en **Windows Credential Manager**.
- Solo se acepta el backend `keyring.backends.Windows.WinVaultKeyring`.
- Se rechazan backends nulos, de archivo, de texto plano, encadenados o no reconocidos.
- Proveedores permitidos: `gemini` y `groq`.
- La interfaz nunca recupera ni muestra una clave ya guardada; `CredentialStore.get_api_key` es interno para proveedores, no para la UI.
- Los campos de la pantalla de Configuración nunca se rellenan con claves existentes.
- Al guardar: se valida, se escribe en el almacén seguro, se limpia el campo, se vuelve a enmascarar y se actualiza el estado.
- Al eliminar: se pide confirmación y se actualiza el estado.
- Si el backend seguro no está disponible, la app sigue funcionando y deshabilita Guardar/Eliminar.
- Las claves nunca se escriben en `settings.json`, SQLite, `.env`, logs, consola, archivos temporales ni documentación.
- Guardar una clave **no** conecta Gemini ni Groq. Las llamadas reales quedan para una fase posterior.

## Proveedores y trabajos en segundo plano

### Contratos

`relataia/providers/base.py` mantiene:

- `ScriptProvider`.
- `ImageProvider`.
- `VoiceProvider`.
- `VideoRenderer`.

Las operaciones largas aceptan un `ExecutionContext` opcional con `check_cancelled()` y `report_progress()`. Las firmas anteriores siguen funcionando sin ese contexto.

### Registro

`app.provider_registry` es un `ProviderRegistry`.

- Registra fábricas por tipo e identificador.
- Obtiene proveedores sin que las pantallas conozcan implementaciones concretas.
- Comprueba disponibilidad.
- Convierte proveedores desconocidos o fábricas fallidas en errores controlados.
- `create_default_registry()` sin argumentos registra `mock` para guion, imagen, voz y vídeo.
- En la app, `register_gemini=True` añade `gemini` y `register_groq=True` añade `groq` para guion sin sustituir `mock`.

### JobManager

`app.job_manager` ejecuta trabajos en un hilo trabajador.

- `submit(operation, func)` devuelve un ID sin bloquear la interfaz.
- Estados: `PENDING`, `RUNNING`, `SUCCEEDED`, `FAILED`, `CANCELLING`, `CANCELLED`.
- Cada trabajo guarda progreso, mensajes, fechas, resultado y error seguro.
- Los eventos tipados se consumen con `poll_events_for()` desde `after()`.
- La cancelación es cooperativa mediante un token.
- Un trabajo pendiente puede cancelarse sin ejecutarse.
- Si se cancela un trabajo activo, el resultado se descarta y no se reporta como éxito.
- Al cerrar la aplicación se cancelan los trabajos activos y se espera un máximo de 2 segundos.

### Proveedores simulados

- `MockScriptProvider` genera escenas de ejemplo.
- `MockImageProvider` devuelve una ruta simulada sin crear archivo.
- `MockVoiceProvider` devuelve una ruta simulada sin generar audio.
- `MockVideoRenderer` devuelve una ruta simulada sin crear MP4.
- Todos notifican progreso y respetan la cancelación.
- No realizan llamadas HTTP ni usan servicios externos.

### Proveedores reales de guiones

- `GeminiScriptProvider`: `gemini`, `gemini-4-hydrogen`, `google-genai`.
- `GroqScriptProvider`: `groq`, `openai/gpt-oss-20b`, `groq`.
- `MockScriptProvider`: `mock`, `Simulado`, predeterminado.
- No hay fallback automático.

### Integración mínima

- `RenderScreen`: trabajo de montaje simulado con progreso, éxito, error y botón Cancelar.
- `ScriptScreen`: generación `Simulado`, `Gemini` o `Groq` con progreso, cancelación y no partial save.
- `StoryboardScreen` y `VoiceScreen`: conservan sus acciones instantáneas; el patrón está documentado en `docs/PHASE_2C.md`.

## Pruebas

```powershell
python -m unittest discover -s tests
python -m compileall .
python -m pip check
```

Pruebas SQLite obligatorias en `tests/test_sqlite_project_store.py`, usando bases temporales. No modifican `data/relataia.db`.

Pruebas de preferencias en `tests/test_settings_store.py`, usando directorios temporales. No modifican `data/settings.json`.

Pruebas de credenciales en `tests/test_credentials.py`, con mocks de keyring y bases temporales. No acceden a credenciales reales de Windows ni escriben en `settings.json` ni en SQLite.

Pruebas de proveedores en `tests/test_providers.py`: registro, disponibilidad, errores, contratos simulados, progreso y cancelación.

Pruebas de `GeminiScriptProvider` en `tests/test_gemini_script.py`, con SDK mockeado; no API real, no clave real.

Pruebas de `GroqScriptProvider` en `tests/test_groq_script.py`, 32 tests con SDK mockeado; no API real, no `GROQ_API_KEY`, no cuota.

Pruebas de `GeminiImageProvider` en `tests/test_gemini_image.py`, 24 tests con SDK mockeado y `Pillow`; no API real.

Pruebas de trabajos en `tests/test_job_manager.py`: estados, transiciones, resultados, errores seguros, cancelación pendiente y activa, eventos, aislamiento de eventos, concurrencia y cierre ordenado. Usan sincronización con eventos y no dependen de esperas largas ni de servicios externos.

Resultado actual: **238 pruebas correctas**.

## Notas de arquitectura

- `relataia.core.models` contiene `Project` y `Scene`.
- `relataia.core.project_store.ProjectStore` define persistencia.
- `SQLiteProjectStore` implementa `ProjectStore`.
- `InMemoryProjectStore` se conserva.
- `relataia.core.mock_data` mantiene proyectos de demostración.
- `relataia.core.settings_store.SettingsStore` persiste las preferencias en JSON; no guarda secretos.
- `relataia.security.credentials.CredentialStore` gestiona claves API con keyring y no conoce `AppSettings`.
- `relataia.providers.base` define `ScriptProvider`, `ImageProvider`, `VoiceProvider` y `VideoRenderer`.
- `relataia.providers.registry` desacopla las pantallas de las implementaciones concretas.
- `relataia.core.job_manager` ejecuta trabajos y publica eventos; no contiene widgets ni credenciales.
- La UI no llama directamente a proveedores externos ni modifica widgets desde hilos secundarios.
- No guardar claves API en el repositorio.
- En Fase 2C no se implementa FFmpeg, Edge TTS, Gemini, Groq, Pollinations ni render real; Fase 3A añade únicamente Gemini para guiones.
