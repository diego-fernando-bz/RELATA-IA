# FASE 2A — Sistema de almacenamiento SQLite

## Qué se construye

Persistencia local con SQLite conservando la aplicación de Fase 1, su diseño, su flujo simulado y el contrato `ProjectStore`.

## No se modifica

- No se reconstruye la app.
- No se cambia el diseño visual.
- No se eliminan funciones.
- No se elimina `InMemoryProjectStore`.
- No se modifican innecesariamente `Project` ni `Scene`.
- No se conecta Gemini, Groq, Pollinations, Edge TTS ni FFmpeg.
- No se implementa render real.
- No se guardan claves API.
- No se inicia Fase 2B.

## Archivos creados

- `docs/PHASE_2A.md`.
- `tests/test_sqlite_project_store.py`.

## Archivos modificados

- `relataia/core/project_store.py`.
  - `SQLiteProjectStore`.
  - `SQLiteProjectStoreError`.
  - `ProjectStoreError`.
  - `SCHEMA_VERSION`.
  - `MIGRATION_1_STATEMENTS`.
  - `_connection`.
  - `_initialize_schema`.
  - `_apply_migrations`.
  - `_save_project`.
  - `_insert_scene`.
  - `_scenes_for_project`.
  - `_row_to_project`.
  - `_row_to_scene`.
  - `seed`.
  - `seed_if_empty`.
  - `is_new_database`.
  - `schema_version`.
  - `get_schema_version`.
  - `close`.
  - `__enter__`, `__exit__`.
  - `ProjectStore` conservado.
  - `InMemoryProjectStore` conservado.
- `relataia/core/__init__.py`.
  - Exporta `SQLiteProjectStore`, `SQLiteProjectStoreError`, `ProjectStoreError`.
- `relataia/app.py`.
  - `app.store = SQLiteProjectStore(...)`.
  - Base `data/relataia.db`.
  - `seed_if_empty(... only_if_new=True)`.
  - `app.on_close` cierra store.
  - `app.open_demo_project` no sobrescribe proyectos.
  - No cambia pantallas.
- `relataia/core/mock_data.py`.
  - Corrige `project_demo_historia.output_path` a `""`.
  - No apunta a `C:\Users\Usuario\...` inexistente.
- `README.md`.
  - Fase 2A, SQLite, persistencia, pruebas.

No se requiere nueva dependencia. `sqlite3` es librería estándar.

## Base de datos

```text
F:\RelataIA\data\relataia.db
```

Se crea automáticamente. `data/` se crea si no existe.

### Tablas

#### `projects`

```sql
id TEXT PRIMARY KEY
name TEXT NOT NULL CHECK (length(trim(name)) > 0)
idea TEXT NOT NULL DEFAULT ''
style TEXT NOT NULL DEFAULT 'Documental cinematográfico'
duration_seconds INTEGER NOT NULL DEFAULT 45 CHECK (duration_seconds > 0)
aspect_ratio TEXT NOT NULL DEFAULT '9:16'
language TEXT NOT NULL DEFAULT 'es'
voice_id TEXT NOT NULL DEFAULT 'mock-narrator'
status TEXT NOT NULL DEFAULT 'borrador'
output_path TEXT NOT NULL DEFAULT ''
created_at TEXT NOT NULL
updated_at TEXT NOT NULL
```

#### `scenes`

```sql
id TEXT PRIMARY KEY
project_id TEXT NOT NULL
scene_order INTEGER NOT NULL CHECK (scene_order >= 1)
title TEXT NOT NULL CHECK (length(trim(title)) > 0)
narration TEXT NOT NULL DEFAULT ''
image_prompt TEXT NOT NULL DEFAULT ''
duration_seconds REAL NOT NULL DEFAULT 4.0 CHECK (duration_seconds >= 0)
image_path TEXT
audio_path TEXT
subtitles TEXT NOT NULL DEFAULT ''
transition TEXT NOT NULL DEFAULT 'Fundido'
music_volume REAL NOT NULL DEFAULT 0.18 CHECK (music_volume >= 0)
FOREIGN KEY (project_id) REFERENCES projects(id)
    ON DELETE CASCADE
    ON UPDATE CASCADE
UNIQUE (project_id, scene_order)
```

#### `schema_migrations`

```sql
version INTEGER PRIMARY KEY
name TEXT NOT NULL
applied_at TEXT NOT NULL
```

### Índices

- `idx_scenes_project_id`.
- `idx_scenes_project_order`.
- `idx_projects_updated_at`.
- `idx_projects_status`.
- Índices automáticos SQLite para `PRIMARY KEY` y `UNIQUE`.

### Control de versiones

- `SCHEMA_VERSION = 1`.
- `PRAGMA user_version = 1`.
- `schema_migrations(version=1, name='create_projects_and_scenes')`.
- `_apply_migrations` deja `current_version` y comentario para `if current_version < 2`.
- No hay migración 0→1 peligrosa porque `CREATE TABLE IF NOT EXISTS`.

## Robustez

- `PRAGMA foreign_keys = ON` en cada conexión.
- `PRAGMA busy_timeout`.
- `PRAGMA synchronous = NORMAL`.
- `PRAGMA journal_mode = WAL`.
- `sqlite3.connect(timeout=...)`.
- `check_same_thread=False`.
- `row_factory = sqlite3.Row`.
- `conn.commit`.
- `conn.rollback`.
- `conn.close` en `finally`.
- `save_project` en una transacción.
- `scenes` se reescriben dentro de la transacción.
- `ON CONFLICT(id) DO UPDATE`, no `INSERT OR REPLACE`.
- No `INSERT OR REPLACE` porque con FK puede borrar hijos.
- No concatena SQL con datos de usuario.
- Todos los valores usan `?`.
- `PRAGMA user_version` no usa datos de usuario.
- `SQLiteProjectStoreError`.
- `_closed`.
- `close`.
- Context manager.

## Semántica de persistencia

`save_project(project)`:

1. `project.touch()`.
2. `INSERT ... ON CONFLICT(id) DO UPDATE`.
3. `DELETE FROM scenes WHERE project_id = ?`.
4. Reinserta `scenes`.
5. `commit`.

`get_project` reconstruye `Project` + `scenes`.

`list_projects` ordena `updated_at DESC, name COLLATE NOCASE, id`.

`delete_project` ejecuta `DELETE FROM projects`. `ON DELETE CASCADE` elimina escenas.

`InMemoryProjectStore` sigue funcionando para tests.

## Proyectos de demostración

`demo_projects()` conserva 3 proyectos. `app` usa:

```python
if self.store.is_new_database:
    self.store.seed_if_empty(demo_projects(), only_if_new=True)
```

Reglas:

- Instalación inicial con base vacía.
- No duplicar al reiniciar.
- No sobrescribir proyectos de usuario.
- `seed_if_empty` no siembra si `COUNT(*) != 0`.
- `only_if_new=True` no siembra en DB existente vacía porque usuario borró todo.
- `project_demo_historia.output_path=""`.
- No se presenta MP4 real.

## Compatibilidad con pantallas

No se modifican `DashboardScreen`, `ProjectWizardScreen`, `ScriptScreen`, `StoryboardScreen`, `VoiceScreen`, `RenderScreen`, `SettingsScreen`, `app.show_screen`, `app.open_project`, `app.toast`, `app.open_demo_project`, `app.on_close` visual ni `app.store` uso. Las pantallas siguen usando `app.store`.

`app.open_demo_project` no pasa `generate_demo=True` en Fase 2A para no reescribir escenas persistidas. `ProjectWizardScreen.create_project` sigue pasando `generate_demo=True` para proyectos nuevos sin escenas.

## Integridad por acción

- Crear proyecto: `save_project`.
- Modificar escena: `sync_scenes` + `save_project`.
- Cambiar narración: `save_project`.
- Modificar prompt: `save_project`.
- Eliminar escena: `_renumber` + `save_project`.
- Cambiar voz: `save_project`.
- Aprobar etapa: `status` + `save_project`.
- `app.open_project`.
- `app.open_demo_project` no guarda cambios al abrir.

## Pruebas obligatorias

`tests/test_sqlite_project_store.py`, con `tempfile.TemporaryDirectory`, no toca `data/relataia.db`:

1. `test_01_create_database`.
2. `test_02_create_project`.
3. `test_03_save_project`.
4. `test_04_retrieve_project`.
5. `test_05_persist_all_properties`.
6. `test_06_persist_all_scenes`.
7. `test_07_update_project`.
8. `test_08_delete_project`.
9. `test_09_cascade_delete_scenes`.
10. `test_10_reopen_connection`.
11. `test_11_no_duplicate_demo_projects`.
12. `test_12_in_memory_project_store`.

Se conservan las pruebas de Fase 1. En Windows, las pruebas cierran conexiones SQLite para permitir limpiar temporales.

## Cierre y reapertura

`app.on_close` llama `store.close()` y `destroy`. `SQLiteProjectStore` no mantiene conexiones abiertas; cada operación cierra. Al reabrir `RelataIAApp`, `SQLiteProjectStore` lee `data/relataia.db`, no re-siembra demos si DB no es nueva y `app.store.get_project` recupera proyectos.

## Comandos

```powershell
python -m compileall .
python -m unittest discover -s tests
python -m pip check
python main.py
```

## Limitaciones intencionales Fase 2A

- No FFmpeg.
- No Edge TTS.
- No proveedores IA.
- No render MP4 real.
- No claves API.
- No SQLite para `AppSettings`.
- No `asyncio` para operaciones SQLite; operaciones locales cortas.
- No `ProjectStore.close()` en protocolo; `app` usa `getattr`.
- No renombrar `scene_order`.
- No cambiar modelos.
