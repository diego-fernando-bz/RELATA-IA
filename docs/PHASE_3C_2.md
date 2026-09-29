# FASE 3C.2 — Imágenes Mock y persistencia por escena en Storyboard

## Resumen

Storyboard ahora puede:

- mostrar todas las escenas;
- editar y sincronizar `image_prompt`;
- mostrar `image_path` válido o placeholder;
- generar una imagen **individual por escena**;
- regenerar sin borrar imagen anterior;
- guardar la asociación en SQLite;
- recuperarla tras reiniciar;
- conservar proyectos antiguos;
- trabajar con varias escenas sin bloquear UI;
- mostrar estados/progreso, error y cancelación;
- usar `JobManager`;
- usar **exclusivamente `MockImageProvider` en esta fase**;
- mantener `GeminiImageProvider` registrado pero **no llamarlo**;
- mantener `Gemini` y `Groq` script providers sin cambios;
- conservar estilo actual, sin rediseño;
- cerrar sin callbacks `_poll_jobs` pendientes.

No se realizan llamadas reales, no se usan API keys, no se usa Internet, no se usa Cloudflare, no se usa imagen real de IA, no se añade voz/render/FFmpeg, no se comienza fase siguiente.

---

## Inspección realizada

Se inspeccionó código y docs previos, no se asumió informe correcto:

- `docs/PHASE_1.md`, `PHASE_3C_1.md`, resto.
- `Scene`, `Project`.
- `ProjectStore`, `SQLiteProjectStore`, `InMemoryProjectStore`.
- `ImageProvider`.
- `MockImageProvider`.
- `GeminiImageProvider`.
- `ProviderRegistry`.
- `JobManager`, `ExecutionContext`, `OperationCancelled`.
- `app.py`.
- `storyboard_screen.py`.
- UI components.
- `BaseScreen`.
- tests escenas/proyectos/proveedores/jobs.

Confirmado:

- `Scene.image_path` existe.
- `SQLite` `scenes.image_path TEXT NULL`.
- `_insert_scene` persiste `scene.image_path`.
- `_row_to_scene` recupera.
- `_save_project` reinserta; no se borran archivos de imagen.
- `schema_version=1`, no cambio.
- `MockImageProvider` histórico no creaba archivo; ahora adaptado.
- `GeminiImageProvider` no se usa.
- `JobManager` no se modifica.
- `CredentialStore` no se toca.

---

## Funcionalidad Storyboard

UI mínima sobre diseño actual. No reconstruye pantalla.

Por escena muestra:

- número.
- título.
- narration.
- `image_prompt`.
- imagen asociada.
- estado.
- `Generar imagen` / `Regenerar imagen`.
- `Cancelar`.
- progreso `int(...)`.
- placeholder si no imagen/no válida.
- `MOCK` en imagen local.
- `Imágenes Mock`.
- scrollable.
- `CTkImage`, Pillow, no deformar, `thumbnail`, `LANCZOS`, `ImageOps.exif_transpose`, `RGB`, fondo centrado, ratio preserved.

### `generate_scene_image`

1. sincroniza prompt editado desa escena.
2. guarda `prompt`.
3. relee proyecto y escena.
4. crea snapshot `deepcopy`.
5. obtiene `ProviderKind.IMAGE + "mock"`.
6. path nuevo.
7. `JobManager.submit("generate_image", ...)`.
8. no duplicate per scene.
9. no main network.
10. no widget worker.
11. `poll_events_for(job_id)` + `after(80)`.
12. main thread actualiza UI.

### `generate_images`

Preserva botón existente. `sync_prompts`, luego `_submit_scene` por cada escena. Un trabajo por escena. `JobManager` single worker, no main block. No automatic provider. No duplicate. No rename original methods. `regenerate_scene_image` preservado y alias.

### `cancel_generation`

`JobManager.cancel`. `CANCELLING`. No success. No output. No scene. No partial. No temp. Old preserved.

### Estado

`Pendiente`, `Generando`, `Cancelando`, `Imagen lista`, `Error`, `Cancelado`, `Sin imagen`, progress. `JobManager`: `PENDING`, `RUNNING`, `SUCCEEDED`, `FAILED`, `CANCELLING`, `CANCELLED`. `JobEvent`: `CREATED`, `STARTED`, `PROGRESS`, `SUCCEEDED`, `FAILED`, `CANCELLATION_REQUESTED`, `CANCELLED`. `JobEventType`, not text. `poll_events_for`, no worker widget. no sleep main.

### Proyecto durante job

- `project_id`, `scene_id`.
- snapshot.
- output.
- original project.
- `app._closing`.
- `_widget_exists`.
- `render` recreates widgets safely.
- no stale scene overwrite.
- re-read before SQLite.
- update only `image_path`.
- preserve edited `image_prompt`.
- no `image_path` invalid.
- no partial SQLite.
- no cancelled output.

---

## Proveedor Mock

`MockImageProvider` sin cambiar `ImageProvider`. provider `mock`, `Simulado`, default. No key/network/credential. No scene mutate. `_simulate`. `MOCK`, `NOT AI-GENERATED`, `MOCK IMAGE`, scene order/title. `MOCK · SCENE`. 

Output `.png/.jpg/.jpeg/.webp`. app `.png`. `Pillow`. `Image.new`, `ImageDraw`. no invented font. temp `.tmp`. `mkstemp`, close, `os.replace`, no temp. output check. no partial. no real AI. No `.bin` output; legacy `.bin` no-op preserves old `MockImageProvider` test. App only `.png`.

`GeminiImageProvider` unaffected. no auto fallback. no keyring.

---

## Persistencia y organización

`app.base_dir/data/images/<safe_project_id>/<safe_scene_id>/image_<uuid4>.png`. app `image_dir`, base_dir. `_safe_component`. no `..`, slash, unsafe. no `scene.image_path` output. no SQLite blobs. no delete old. no deletion other projects. `Path(scene.image_path).is_file` display. 

**No DB change. No migration. schema v1.** `scenes.image_path`. `image_path` string/NULL. existing NULL projects. no images in DB. no `Scene`. no `AppSettings`. no `settings.json`. no new fields. `image_path` persisted by `save_project`. No render uses yet. no new output format DB. no old image overwrite. no previous deletion. 

### Regeneration non-destructive

1. read `previous_image`.
2. `scene.image_path` unchanged while running.
3. new unique `output_path`.
4. Mock verifies temp + output.
5. `JobManager.SUCCEEDED`.
6. validate output.
7. re-read.
8. set new only.
9. `save_project`.
10. only then `image_path=new`.
SQLite transaction. `previous_image` remains. output old not deleted. no partial. 

**SQLite failure:** no new association; scene reset; new output removed; old image file/DB preserved. **Provider failure/cancel:** no association; output/temp cleanup; previous preserved. **Output invalid:** no success; previous preserved. no partial. 

---

## Errores

`ProviderError`, `JobManager`, `ProjectStoreError`, `SQLiteProjectStoreError`, `OperationCancelled`. safe. no secret. no API. `FAILED`, `CANCELLED`. app stable. no `image_path` invalid. no temp. no partial. no throw app. no key. no API call. `Pillow` invalid no crash.

---

## Arquitectura proveedor

`provider_registry.get(ProviderKind.IMAGE,"mock")`. no automatic selection. `GeminiImageProvider` preserved. no Cloudflare. no key. no call. `app.settings.image_provider` not changed. no new API settings. no fallback. no `CredentialStore`. no change `CredentialStore`. no `GeminiScriptProvider`, `GroqScriptProvider`. no `JobManager` change. no `ImageProvider` change. 

---

## Archivos creados

- `docs/PHASE_3C_2.md`
- `tests/test_storyboard_images.py`

## Archivos modificados

- `relataia/providers/mock.py` — `MockImageProvider` produce imagen local válida atómica; mock no IA.
- `relataia/ui/screens/storyboard_screen.py` — generación/regeneración, estados, `JobManager`, SQLite, previews, no duplicate, cancellation, storage, close.
- `relataia/ui/screens/base.py` — `on_close`.
- `relataia/app.py` — `base_dir`, `image_dir`, close screens before destroy.
- `tests/test_gemini_image.py` — actualiza assertion mock ahora crea imagen; **test no eliminado**.
- `README.md`.

No `requirements.txt`, no SQLite migration, no `CredentialStore`, no `AppSettings`, no `settings.json`, no `providers/base.py`, no `gemini_image.py`, no Gemini/Groq, no `Render`/`Voice`, no `ProjectStore` code. no new dependency. 

---

## Pruebas

`tests/test_storyboard_images.py`, 19 tests + adapted mock test + existing 144. no Internet/keyring/real API. temp. no real project DB changes. no output repo. no key. 

Cubre:

1. mock valid.
2. output formats.
3. cancellation.
4. no scene mutation/no output confusion.
5. SQLite persistence/reopen.
6. old NULL.
7. schema no change/no image DB.
8. safe organized path.
9. render no/with image.
10. invalid placeholder.
11. JobManager Mock + SQLite + restart.
12. regeneration + old preserved.
13. failure + old.
14. cancel no change/no temp.
15. no duplicate.
16. multiple scenes.
17. prompt sync.
18. `regenerate_scene_image`.
19. `Gemini` registered but not called.

Regression GeminiImage, GeminiScript, Groq, Mock, JobManager, SQLite, SettingsStore, credentials.

Commands:

```powershell
python -m compileall .
python -m unittest discover -s tests -v
python -m pip check
```

### Resultado

- **163 tests** = 144 + 19.
- `compileall` correcto.
- `pip check` correcto.
- app startup/Storyboard checked.
- no API real/no keyring real/no output artifacts.

CustomTkinter test shutdown can emit Tcl `invalid command name ...<lambda>` internal callbacks on `root.destroy`, no test failure; our `_poll_jobs` is cancelled via `on_close`. 

---

## Limitaciones

- Mock no AI quality.
- no real Gemini this phase.
- no Cloudflare.
- no new provider selection.
- no image editing/review.
- no `scene.image_path` used render.
- no generated image cleanup old.
- no SQLite transaction combining file + DB atomically (old + verified output + SQLite transaction, no partial association, old kept).
- no file DB rollback after external deletion.
- no `JobManager` persistence.
- no `JobManager` change.
- no schema.
- no Storyboard automatic retry.
- no progress percentage provider API (mock reports).
- no `image_path` invalid cleanup old.
- no Fase siguiente.

## Pendiente

No real provider use; no render; no voice; no FFmpeg; no MP4; no Fase siguiente. **DETENTE.**
