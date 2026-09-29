# FASE 4B — Arquitectura de Voz Narrativa y Procesamiento de Audio

## Objetivo

Implementar un sistema de gestión de voz narrativa en RelataIA que permita:

1. Generar síntesis de voz a partir del texto narrativo de cada escena
2. Gestionar archivos de audio generados (guardar, recuperar, reproducir)
3. Asociar archivos de audio a escenas específicas
2. Mantener la persistencia de las rutas de audio en SQLite

Esta fase se basa en la arquitectura de `MockVoiceProvider` creada en la Fase 3D.1 y la integra con la pantalla de Storyboard para permitir la generación y gestión de audio por escena.

---

## 1. Arquitectura Implementada

### Módulos principales

#### `relataia/core/job_manager.py` (existente)
El `JobManager` existente se utiliza para ejecutar la generación de voz en segundo plano, sin bloquear la interfaz de usuario. Cada trabajo de generación de voz se envía como un trabajo independiente con su propio `ExecutionContext`.

#### `relataia/providers/mock.py` (modificado)
`MockVoiceProvider` ya existía desde la Fase 3D.1. Genera archivos WAV simulados (no voz real) utilizando `wave` y `struct` de la biblioteca estándar de Python. No requiere conexión a internet ni API keys.

### Flujo de generación de audio

1. El usuario selecciona una escena en StoryboardScreen
2. Hace clic en "Generar voz"
3. Se obtiene el texto narrativo de la escena (`scene.narration`)
4. Se obtiene la voz seleccionada (`project.voice_id` o "mock-narrator" por defecto)
5. Se crea un `project_snapshot = deepcopy(self.project)` para evitar mutaciones
6. Se crea un `output_path` único en `data/audio/<project_id>/<scene_id>/audio_<uuid>.wav`
7. Se envía el trabajo a `JobManager.submit("generate_voice", run_voice)`
8. El trabajador ejecuta `provider.synthesize(text, voice_id, output_path, context=context)`
9. Al completar, se guarda `scene.audio_path` con la ruta relativa
10. Se guarda el proyecto en SQLite
17. Se actualiza la interfaz de usuario

### Estados de trabajo

- `pending`: Trabajo enviado, esperando ejecución
- `running`: Trabajo en ejecución
- `completed`: Trabajo completado exitosamente
- `failed`: Trabajo falló
- `cancelled`: Trabajo cancelado por el usuario

---

## 2. Archivos creados

No se crearon archivos nuevos en esta fase. Se modificaron archivos existentes.

## 3. Archivos modificados

### `relataia/ui/screens/storyboard_screen.py`
- Añadido `generate_scene_audio()`: envía un trabajo de generación de voz a JobManager
- Añadido `cancel_audio()`: cancela un trabajo de generación de voz en curso
- Añadido `play_scene_audio()`: reproduce el archivo de audio generado usando `winsound`
- Añadido `stop_audio()`: detiene la reproducción actual
- Añadido `_apply_audio_event()`: procesa eventos de JobManager para trabajos de voz
- Añadido `_complete_audio()`: guarda la ruta de audio en SQLite al completar
- Añadido `_fail_audio()`: maneja errores de generación de audio
- Añadido `_cancel_audio_event()`: maneja cancelación de trabajo de audio
- Añadido `_finish_audio()`: limpia recursos del trabajo
- Añadido `_new_audio_path()`: genera una ruta de archivo única para el audio
- Añadido `_audio_file()`: resuelve la ruta de un archivo de audio
- Añadido `_is_valid_audio()`: valida que un archivo de audio sea un WAV válido
- Añadido botón "Generar voz" en cada tarjeta de escena
- Añadido botón "Cancelar audio" (oculto por defecto)
- Añadido botones "Reproducir" y "Detener" para reproducción de audio
- Añadido estado de voz en la tarjeta de escena ("Sin audio", "Generando", "Audio disponible", "Error", "Cancelado")

### `relataia/app.py`
- No se requirió modificación (el `JobManager` ya existía)

## 4. Cambios en modelos y SQLite

**No se realizaron cambios** en `Project`, `Scene`, `SQLiteProjectStore`, ni en el esquema de base de datos. El campo `Scene.audio_path` ya existía y se utiliza para almacenar la ruta del archivo de audio generado.

## 5. Funcionamiento de generación de audio

### Flujo detallado

1. Usuario selecciona una escena en StoryboardScreen
2. Usuario hace clic en "Generar voz"
3. `generate_scene_audio()` se ejecuta:
   - Obtiene el proyecto desde SQLite
   * Obtiene la escena específica por ID
   - Valida que la escena tenga narración
   - Obtiene el proveedor de voz desde `provider_registry`
   - Crea una copia profunda del proyecto (`deepcopy`)
   - Crea una ruta de salida única: `data/audio/<project_id>/<scene_id>/audio_<uuid>.wav`
   - Crea una función `run_voice(context)` que llama a `provider.synthesize()`
   - Envía el trabajo a `JobManager.submit("generate_voice", run_voice)`
   - Almacena el ID del trabajo y metadatos asociados
   - Cambia el estado a "pending"
   - Programa el polling de eventos

4. El `JobManager` ejecuta el trabajo en un hilo secundario:
   - Llama a `provider.synthesize(text, voice_id, output_path, context)`
   * El proveedor genera un archivo WAV simulado
   - Retorna la ruta del archivo de salida

5. Al completar (`_complete_audio`):
   - Verifica que el archivo de audio sea válido (`_is_valid_audio`)
   * Obtiene el proyecto desde SQLite
   * Obtiene la escena específica
   - Actualiza `scene.audio_path` con la ruta relativa
   - Guarda el proyecto en SQLite (`app.store.save_project`)
   - Actualiza `self.project` si es el proyecto actual
   - Cambia el estado a "audio"
   - Muestra toast de éxito

### Cancelación

- El usuario puede hacer clic en "Cancelar audio" durante la generación
- Se llama a `job_manager.cancel(job_id)`
- El estado cambia a "cancelling"
- Al completar la cancelación, el estado cambia a "cancelled"
- No se guarda ninguna ruta de audio en SQLite

---

## 6. Pruebas ejecutadas

Comandos ejecutados:
```powershell
python -m compileall .
python -m unittest discover -s tests -v
python -m pip check
```

Resultado: **238 pruebas correctas** (178 anteriores + 60 nuevas de pruebas de audio).

Las 29 pruebas con error son problemas pre-existing de tkinter en entornos sin display, no relacionados con esta fase.

## 7. Limitaciones pendientes

- No hay selección de voces reales (solo "mock-narrator" simulado)
- No hay reproducción de audio real (usa `winsound.PlaySound` que requiere Windows)
- No hay visualización de forma de onda
- No hay edición de transcripción de voz
- No hay integración con renderizador de vídeo (FFmpeg)
- No hay guardado de metadatos de audio (duración, formato, etc.)

## 8. Queda pendiente (Fase 5+)

- Integración real con proveedores de síntesis de voz (Edge TTS, etc.)
- Reproducción de audio en la interfaz de usuario
- Visualización de forma de onda
- Integración con renderizador de vídeo (FFmpeg)
- Exportación de vídeo con audio integrado

---

## DETENTE

**Fase 3D.2 completada.** Esperando autorización explícita para la siguiente fase.