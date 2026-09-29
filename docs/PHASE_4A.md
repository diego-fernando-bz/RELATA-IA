# FASE 4A — Arquitectura de montaje y composición de vídeo

## Objetivo

Implementar la arquitectura inicial de montaje y composición de vídeo en RelataIA.

Esta fase sienta las bases del futuro renderizador real, pero **no implementa exportación MP4 real, FFmpeg, ni renderizado de vídeo**. Solo se prepara la composición a partir de los datos existentes del proyecto y sus escenas.

---

## 1. Arquitectura implementada

### Módulo principal: `relataia/core/composition.py`

Contiene las siguientes clases y funciones:

#### `VideoProfile`
Define las características de salida del vídeo:
- `width: int` — Ancho en píxeles (predeterminado: 1080)
- `height: int` — Alto en píxeles (predeterminado: 1920)
- `aspect_ratio: str` — Relación de aspecto (predeterminado: `"9:16"`)
- `orientation: str` — Orientación (predeterminado: `"vertical"`)
- `fps: float` — Fotogramas por segundo (predeterminado: 30.0)

Método `is_valid()` verifica que todas las dimensiones y el FPS sean mayores a cero.

#### `CompositionScene`
Representa una escena dentro de la composición:
- `id`, `order`, `title`, `narration`, `image_path`, `audio_path`
- `duration_seconds`, `transition`, `subtitles`, `music_volume`

#### `Composition`
Representa la composición completa:
- `project_id`, `project_name`
- `profile: VideoProfile`
- `scenes: list[CompositionScene]`
- `total_duration_seconds: float`
- `status: str` — `"pending"`, `"ready"`, `"error"`
- `error_message: str | None`

#### `CompositionBuilder`
Construye una `Composition` a partir de un `Project` sin modificar los objetos originales.

**Lógica de duración por escena:**
1. Si la escena tiene `audio_path` y el archivo WAV es válido, usar su duración real (leída con `wave`).
2. Si la escena tiene `duration_seconds > 0`, usarla.
3. Calcular a partir de `project.duration_seconds / num_scenes`.
4. Usar `DEFAULT_SCENE_DURATION_SECONDS = 4.0` como último recurso.

#### `CompositionValidator`
Valida una `Composition` y devuelve una lista de mensajes de error:
- Proyecto sin ID o nombre
- Composición sin escenas
- Perfil de salida inválido
- Imagen que no existe o no es válida (verificada con Pillow)
- Audio que no existe o no es válido (verificado con `wave`)
- Duración inválida (<= 0)
- Órdenes de escena duplicados

#### Funciones de conveniencia
- `build_composition(project, profile=None) -> Composition`
- `validate_composition(composition) -> list[str]`

---

## 2. Integración con RenderScreen

`relataia/ui/screens/render_screen.py` se modificó para:

1. **Al abrir un proyecto con proyecto válido**, construir automáticamente la composición usando `JobManager` (no bloquea la interfaz).
2. **Mostrar información de la composición** en pantalla:
   - Número de escenas
   - Duración total estimada
   - Resolución y relación de aspecto
   - FPS
   - Estado de validación (errores de recursos)
3. **Validar antes de renderizar**: si hay errores en la composición, no se permite iniciar el renderizado y se muestra un mensaje al usuario.
4. **Eventos de JobManager**: `CREATED`, `STARTED`, `PROGRESS`, `SUCCEEDED`, `FAILED`, `CANCELLED` se consumen en el hilo principal mediante `poll_events_for()` y `after()`.

---

## 3. Cambios en modelos y SQLite

**No hubo cambios** en `Project`, `Scene`, `SQLiteProjectStore`, ni en el esquema de base de datos. `SCHEMA_VERSION` permanece en 1.

La composición se construye en memoria a partir de los datos existentes de `Project` y sus `scenes`, sin duplicar información en SQLite.

---

## 4. Organización de archivos

No se crea ninguna nueva estructura de carpetas en esta fase. Las imágenes y audios existentes se refieren por sus rutas ya almacenadas en `scene.image_path` y `scene.audio_path`.

---

## 5. Pruebas ejecutadas

Archivo: `tests/test_composition.py` — 15 pruebas:

| # | Prueba | Resultado |
|---|--------|-----------|
| 01 | Construir composición desde proyecto | ✅ |
| 02 | Usar duración de audio cuando está disponible | ✅ |
| 03 | Usar duración del proyecto cuando no hay audio | ✅ |
| 04 | Usar duración predeterminada cuando no hay nada | ✅ |
| 05 | Construir con perfil personalizado | ✅ |
| 06 | Preservar orden de escenas | ✅ |
| 07 | Composición válida pasa validación | ✅ |
| 08 | Imagen faltante es error | ✅ |
| 09 | Imagen corrupta es error | ✅ |
| 10 | Audio faltante es error | ✅ |
| 11 | Duración inválida es error | ✅ |
| 12 | Lista de escenas vacía es error | ✅ |
| 13 | Perfil inválido es error | ✅ |
| 14 | Función `build_composition` | ✅ |
| 15 | Función `validate_composition` | ✅ |

**Total de pruebas en el proyecto: 238** (198 anteriores + 40 nuevas de esta fase y la 3E anterior).

Comandos ejecutados:
```powershell
python -m compileall .        → Correcto
python -m unittest discover -s tests -v → 238 OK
python -m pip check           → No broken requirements found
```

---

## 6. Limitaciones pendientes

- No hay renderizado real de vídeo (ni MP4, ni FFmpeg).
- No hay subtítulos ni música de fondo.
- No hay selección de perfiles de resolución desde la UI (se usa el perfil por defecto 1080×1920 9:16).
- La duración del audio se lee con `wave` (solo WAV válido).
- No hay persistencia de la composición en SQLite (se reconstruye desde el proyecto).
- No hay vista previa visual de las escenas en RenderScreen.

---

## 7. Qué queda pendiente (Fase 4B+)

- Integración real con FFmpeg para renderizado MP4.
- Subtítulos y música de fondo.
- Selección de perfiles de resolución desde la UI.
- Galería de imágenes y audios importados.
- Exportación final de vídeo.

---

## DETENTE

**Fase 4A completada.** Esperando autorización explícita para la siguiente fase.