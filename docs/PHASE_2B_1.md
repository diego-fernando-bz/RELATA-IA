# FASE 2B.1 — Preferencias persistentes

## Qué se construye

Persistencia local de los 15 campos de `AppSettings` en `data/settings.json`, sin modificar el diseño de la interfaz ni el almacenamiento SQLite de proyectos.

## No se modifica

- No se reconstruye la app.
- No se cambia el diseño visual.
- No se eliminan funciones.
- No se modifica la base `data/relataia.db` ni `SQLiteProjectStore`.
- No se implementa keyring.
- No se guardan claves API ni credenciales.
- No se conecta Gemini, Groq, Pollinations, Edge TTS ni FFmpeg.
- No se implementa Fase 2B.2 ni Fase 2C.

## Archivos creados

- `relataia/core/settings_store.py`.
- `tests/test_settings_store.py`.
- `docs/PHASE_2B_1.md`.

## Archivos modificados

- `relataia/core/__init__.py`.
  - Exporta `SettingsStore`, `SettingsStoreError`, `default_settings` y `settings_to_dict`.
- `relataia/core/settings.py`.
  - Docstring actualizado; los campos y valores predeterminados no cambian.
- `relataia/app.py`.
  - Crea `app.settings_store = SettingsStore(data/settings.json)`.
  - Carga `app.settings` al arrancar.
  - Aplica `appearance_mode` recuperado.
  - Informa mediante `app.toast` si hubo valores inválidos.
  - Actualiza la etiqueta de fase de la barra lateral.
- `relataia/ui/screens/settings_screen.py`.
  - `save_settings` valida, persiste y solo actualiza `app.settings` si el guardado tuvo éxito.
  - `reset_settings` muta la instancia existente, sin reemplazarla.
  - El menú de apariencia admite `Dark`, `Light` y `System`.
  - Textos de la pantalla actualizados a persistencia local.
- `README.md`.

No se requiere nueva dependencia. Todo usa la librería estándar.

## Archivo persistido

```text
F:\RelataIA\data\settings.json
```

Se crea al guardar por primera vez. `data/` se crea si no existe.

### Formato

```json
{
  "appearance_mode": "Dark",
  "language": "es",
  "default_style": "Documental cinematográfico",
  "default_aspect_ratio": "9:16",
  "default_duration_seconds": 45,
  "script_provider": "Simulado",
  "image_provider": "Simulado",
  "voice_provider": "Simulado",
  "video_renderer": "Simulado",
  "ffmpeg_path": "ffmpeg",
  "output_dir": "C:\\Users\\Usuario\\Videos\\RelataIA",
  "voice_id": "mock-narrator",
  "subtitles_enabled": true,
  "music_enabled": true,
  "music_volume": 0.18
}
```

## Validación

Cada campo se valida de forma independiente. Un valor inválido no invalida el resto del archivo: se usa el predeterminado de ese campo y se registra un aviso.

| Campo | Regla |
| --- | --- |
| `appearance_mode` | `Dark`, `Light` o `System` (sin distinguir mayúsculas). |
| `language` | `es`, `en`, `pt`, `fr`, `de` o `it` (se normaliza a minúsculas). |
| `default_style` | Texto no vacío. |
| `default_aspect_ratio` | `9:16`, `16:9`, `1:1` o `4:5`. |
| `default_duration_seconds` | Entero entre 5 y 3600. |
| `script_provider` | Texto no vacío. |
| `image_provider` | Texto no vacío. |
| `voice_provider` | Texto no vacío. |
| `video_renderer` | Texto no vacío. |
| `ffmpeg_path` | Texto no vacío. |
| `output_dir` | Texto no vacío. |
| `voice_id` | Texto no vacío. |
| `subtitles_enabled` | Booleano real. |
| `music_enabled` | Booleano real. |
| `music_volume` | Número entre 0.0 y 1.0. |

Los campos ausentes usan su predeterminado con aviso. Las claves desconocidas se ignoran.

## Robustez

### Carga

- Archivo inexistente: valores predeterminados, sin aviso (primer arranque normal).
- JSON inválido, vacío o con una raíz que no sea objeto: valores predeterminados y copia de recuperación.
- Archivo ilegible (permisos, ruta que es un directorio, etc.): valores predeterminados, sin excepción.
- BOM UTF-8 tolerado.
- Codificación UTF-8.
- El original no se modifica durante la carga.

### Copia de recuperación

```text
F:\RelataIA\data\settings.corrupt.json
```

- Se crea con `shutil.copy2`.
- No se sobrescribe si ya existe.
- Solo se intenta para corrupción estructural (JSON inválido, vacío o raíz no objeto).
- No se crea para valores de campo inválidos.

### Guardado atómico

1. `mkdir(parents=True, exist_ok=True)`.
2. Serialización JSON con `ensure_ascii=False`.
3. `tempfile.mkstemp` en el mismo directorio.
4. `write`, `flush`, `os.fsync`.
5. `os.replace` sobre `settings.json`.
6. Eliminación del temporal ante error.
7. `SettingsStoreError` con mensaje comprensible si falla.

No se informa éxito si el guardado falló. `app.settings` solo se actualiza después de que el guardado haya funcionado.

## Integración con la aplicación

```python
base_dir = Path(__file__).resolve().parent.parent
self.settings_store = SettingsStore(base_dir / "data" / "settings.json")
self.settings = self.settings_store.load()
```

- La misma instancia `app.settings` se mantiene durante toda la sesión.
- `SettingsScreen.load_settings` lee de `app.settings`.
- `SettingsScreen.save_settings` construye una copia candidata, guarda y luego copia los valores en `app.settings`.
- `SettingsScreen.reset_settings` usa `SettingsStore.reset()` y copia los valores en la instancia existente.
- `SettingsStore.reset()` no escribe en disco; los valores se confirman al pulsar Guardar.
- `ctk.set_appearance_mode` se aplica con el modo cargado o guardado.

## Pruebas obligatorias

`tests/test_settings_store.py`, con `tempfile.TemporaryDirectory`, no toca `data/settings.json`:

1. `test_01_missing_file_returns_defaults`.
2. `test_02_save_and_reload_all_fields`.
3. `test_03_save_creates_directory_and_no_temp_files`.
4. `test_04_save_failure_raises_understandable_error`.
5. `test_05_corrupt_json_backup_and_original_preserved`.
6. `test_06_existing_backup_not_overwritten`.
7. `test_07_empty_file_and_non_object_json_are_recovered`.
8. `test_08_invalid_fields_fall_back_with_warnings`.
9. `test_09_validation_ranges_and_types`.
10. `test_10_unknown_keys_ignored_and_bom_supported`.
11. `test_11_unreadable_path_does_not_crash`.
12. `test_12_reset_returns_defaults_without_touching_disk`.

Se conservan las 15 pruebas de Fases 1 y 2A.

## Comandos

```powershell
python -m compileall .
python -m unittest discover -s tests -v
python -m pip check
python main.py
```

## Limitaciones intencionales

- Sin keyring ni cifrado de preferencias.
- Sin claves API ni credenciales.
- Sin proveedores reales.
- Sin cambios en SQLite.
- Sin Fase 2B.2 ni Fase 2C.
- `Restablecer` no borra el archivo hasta que el usuario guarda.
