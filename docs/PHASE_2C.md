# FASE 2C — Arquitectura de proveedores y trabajos en segundo plano

## Qué se construye

Una infraestructura común para que las pantallas puedan solicitar operaciones largas sin conocer la implementación concreta del proveedor y sin bloquear el hilo de CustomTkinter.

La fase incluye:

- Contratos de proveedores con contexto de ejecución, progreso y cancelación.
- Registro centralizado de proveedores intercambiables.
- Proveedores simulados para guion, imagen, voz y vídeo.
- `JobManager` con hilo trabajador, estados, eventos tipados y cancelación cooperativa.
- Integración funcional de referencia en `ScriptScreen` y `RenderScreen`.
- Pruebas de registro, contratos simulados, trabajos, eventos, errores, cancelación y cierre.

## No se implementa en esta fase

- Gemini real.
- Groq real.
- Pollinations.
- Edge TTS.
- FFmpeg.
- Solicitudes HTTP.
- Generación real de imágenes, audio o vídeo.
- Subtítulos, música o render reales.
- Fase 3.

No se modifican el esquema SQLite, `SQLiteProjectStore`, `SettingsStore`, `CredentialStore`, `AppSettings` ni el formato de `data/settings.json`. Tampoco se rediseñan las pantallas.

## Archivos creados

- `relataia/core/cancellation.py`
  - `CancellationToken`.
  - `ExecutionContext`.
  - `OperationCancelled`.
- `relataia/core/job_manager.py`
  - `JobManager`.
  - Estados, eventos, instantáneas y errores del sistema de trabajos.
- `relataia/providers/errors.py`
  - Errores controlados de proveedores.
- `relataia/providers/mock.py`
  - `MockScriptProvider`.
  - `MockImageProvider`.
  - `MockVoiceProvider`.
  - `MockVideoRenderer`.
- `relataia/providers/registry.py`
  - `ProviderKind`.
  - `ProviderDescriptor`.
  - `ProviderRegistry`.
  - `create_default_registry()`.
- `tests/test_job_manager.py`
- `tests/test_providers.py`
- `docs/PHASE_2C.md`

## Archivos modificados

- `relataia/providers/base.py`
  - Se conservan `ScriptProvider`, `ImageProvider`, `VoiceProvider` y `VideoRenderer`.
  - Se añade un parámetro opcional `context` a las operaciones largas.
  - Las firmas anteriores siguen siendo válidas sin `context`.
- `relataia/providers/__init__.py`
  - Exporta contratos, errores, registro y proveedores simulados.
- `relataia/app.py`
  - Crea `app.provider_registry`.
  - Crea `app.job_manager`.
  - Cierra el gestor de trabajos antes de cerrar SQLite.
- `relataia/ui/screens/script_screen.py`
  - La generación de guion usa `JobManager` y `MockScriptProvider`.
  - Muestra progreso, permite cancelar y actualiza el proyecto al terminar.
- `relataia/ui/screens/render_screen.py`
  - La simulación de montaje usa `JobManager` y `MockVideoRenderer`.
  - Muestra progreso, permite cancelar, distingue éxito, error y cancelación.
- `README.md`

## Diagrama de arquitectura

```mermaid
flowchart LR
    UI["Pantallas CustomTkinter<br/>hilo principal"] -->|submit| JM["JobManager"]
    JM --> Q["Cola de trabajos"]
    Q --> W["Hilo trabajador"]
    W --> CTX["ExecutionContext<br/>progreso + token"]
    CTX --> P["Proveedor simulado"]
    P --> R["Resultado o error"]
    W --> E["Cola de eventos tipados"]
    E -->|poll_events_for + after| UI
    UI -->|cancel| JM
    JM -->|token.cancel| CTX
```

El hilo trabajador nunca toca widgets. Solo modifica registros internos del `JobManager` y publica eventos. La interfaz consume esos eventos desde el hilo principal con `after()`.

## Contratos de proveedores

`relataia/providers/base.py` mantiene una separación por responsabilidad:

| Contrato | Operación principal | Resultado |
|---|---|---|
| `ScriptProvider` | `generate_script(project, context=None)` | `list[Scene]` |
| `ScriptProvider` | `improve_scene(scene, instruction, context=None)` | `Scene` |
| `ImageProvider` | `generate_image(scene, output_path, context=None)` | `Path` |
| `VoiceProvider` | `list_voices(language)` | `list[str]` |
| `VoiceProvider` | `synthesize(text, voice_id, output_path, context=None)` | `Path` |
| `VideoRenderer` | `render(project, output_path, context=None)` | `Path` |

Las entradas y salidas usan los modelos existentes `Project`, `Scene` y `Path`. El contexto es opcional para conservar compatibilidad con llamadas anteriores.

### ExecutionContext

Cada trabajo recibe un `ExecutionContext` con:

- `check_cancelled()`: lanza `OperationCancelled` si se solicitó cancelación.
- `is_cancelled`: consulta sin lanzar.
- `report_progress(fracción, mensaje)`: publica progreso normalizado entre `0.0` y `1.0`.
- `cancellation`: token cooperativo.

El contexto no contiene widgets, credenciales ni información de interfaz.

### Errores de proveedores

Definidos en `relataia/providers/errors.py`:

- `ProviderError`: error base con mensaje seguro para el usuario.
- `ProviderNotFoundError`: proveedor desconocido.
- `ProviderUnavailableError`: proveedor registrado pero no disponible.
- `ProviderConfigurationError`: fábrica, configuración o tipo inválido.

Los mensajes de error no incluyen claves API ni detalles internos sensibles.

## Registro de proveedores

`ProviderRegistry` es independiente de la interfaz.

### API

- `register(kind, provider_id, factory, ...)`: registra una fábrica.
- `get(kind, provider_id)`: crea y devuelve una instancia.
- `get_default(kind)`: devuelve el primer proveedor disponible del tipo, sin que la pantalla conozca su identificador.
- `get_descriptor(kind, provider_id)`: devuelve metadatos.
- `is_available(kind, provider_id)`: comprueba registro y disponibilidad.
- `list_providers(kind=None)`: lista proveedores.
- `unregister(kind, provider_id)`: elimina un registro.
- `kinds()`: tipos registrados.

Tipos disponibles:

```text
ProviderKind.SCRIPT
ProviderKind.IMAGE
ProviderKind.VOICE
ProviderKind.VIDEO
```

`create_default_registry()` registra un proveedor `mock` por tipo, con nombre visible `Simulado`. Las pantallas no crean proveedores directamente ni importan implementaciones concretas fuera del registro.

Un proveedor desconocido lanza `ProviderNotFoundError`. Una fábrica que falla o una comprobación de disponibilidad que falla se convierten en errores controlados.

## Proveedores simulados

Los cuatro proveedores simulados:

- No realizan llamadas HTTP.
- No usan servicios externos.
- No crean imágenes, audio ni vídeo reales.
- Notifican progreso en varios pasos.
- Comprueban `context.check_cancelled()`.
- Devuelven resultados tipados y predecibles.

`MockScriptProvider` usa `mock_scenes()` para conservar el flujo simulado existente. Los demás devuelven la ruta de salida solicitada sin crear el archivo.

Los tests pueden construir los proveedores con `steps=...` y `delay_seconds=0` para evitar esperas frágiles.

## JobManager

`relataia/core/job_manager.py` usa:

- Un hilo trabajador daemon.
- Una cola de trabajos.
- Una cola de eventos.
- Un `RLock` para proteger registros.
- Un `threading.Event` por trabajo para esperas controladas.

### API principal

- `submit(operation, func) -> str`: encola un trabajo y devuelve su ID.
- `get_job(job_id) -> JobSnapshot`: consulta una instantánea.
- `get_job_or_none(job_id)`: variante sin excepción.
- `list_jobs() -> list[JobSnapshot]`.
- `cancel(job_id) -> bool`: solicita cancelación.
- `wait(job_id, timeout) -> JobSnapshot`: espera controlada para tests y cierre.
- `poll_events(max_events)` / `poll_events_for(job_id, max_events)`: consume eventos sin bloquear.
- `shutdown(timeout)`: cancela trabajos activos, detiene el hilo y rechaza nuevos envíos.
- `is_closed`: indica si el gestor fue cerrado.
- `is_worker_alive`: diagnóstico del hilo trabajador.

`poll_events_for()` conserva en un búfer los eventos de otros trabajos. Así dos pantallas pueden tener trabajos activos al mismo tiempo sin consumir los eventos de la otra.

### Estados

```text
PENDING -> RUNNING -> SUCCEEDED
                   -> FAILED
                   -> CANCELLING -> CANCELLED
PENDING -> CANCELLED
```

Reglas:

- Los estados terminales son `SUCCEEDED`, `FAILED` y `CANCELLED`.
- Un estado terminal no vuelve a `RUNNING`.
- Un trabajo pendiente puede cancelarse sin ejecutarse.
- Un trabajo en ejecución pasa a `CANCELLING`; solo pasa a `CANCELLED` cuando la operación reconoce el token o termina.
- Si la cancelación se solicitó mientras el trabajo estaba en ejecución, el resultado se descarta y el trabajo termina como `CANCELLED`. No se reporta como exitoso.
- No se matan hilos de forma insegura.

### Información de cada trabajo

`JobSnapshot` contiene:

- `id`.
- `operation`.
- `state`.
- `progress`.
- `message`.
- `created_at`.
- `started_at`.
- `finished_at`.
- `result`.
- `error` (mensaje seguro para el usuario).
- `error_detail` (diagnóstico técnico sin secretos).

No contiene widgets ni credenciales.

## Eventos y progreso

`JobEventType` define eventos tipados:

- `CREATED`.
- `STARTED`.
- `PROGRESS`.
- `SUCCEEDED`.
- `FAILED`.
- `CANCELLATION_REQUESTED`.
- `CANCELLED`.

Cada `JobEvent` incluye tipo, ID, operación, estado, progreso, mensaje, fecha, resultado y error seguro cuando corresponde. La interfaz no depende de comparar textos para saber qué ocurrió.

`ExecutionContext.report_progress()` actualiza el registro del trabajo y publica un evento `PROGRESS`. La interfaz usa `after()` para consultar la cola y actualizar widgets desde el hilo principal.

## Cancelación cooperativa

Flujo:

1. La pantalla llama a `app.job_manager.cancel(job_id)`.
2. Si el trabajo está pendiente, se marca `CANCELLED` y no se ejecuta.
3. Si está en ejecución, se marca `CANCELLING` y se activa el token.
4. El proveedor debe llamar a `context.check_cancelled()` durante su trabajo.
5. Al detectar la cancelación, la operación lanza `OperationCancelled`.
6. El gestor marca el trabajo como `CANCELLED`.

Limitación: una operación que ignore el token no puede cancelarse inmediatamente. El gestor no usa `Thread.kill` ni mecanismos equivalentes.

## Gestión de errores

El gestor captura las excepciones del hilo trabajador y las convierte en `FAILED`, salvo que la cancelación tenga prioridad.

- `JobExecutionError` permite separar un mensaje de usuario y un detalle técnico.
- Las excepciones no controladas se registran solo por tipo, nunca con su texto completo, para evitar filtrar secretos.
- `error_detail` contiene como máximo el tipo de excepción o un detalle seguro proporcionado explícitamente.
- La UI muestra `error`, no `error_detail`.
- Un error no cierra la aplicación ni el hilo principal.

Errores del sistema de trabajos:

- `JobError`.
- `JobNotFoundError`.
- `JobStateError`.
- `JobManagerClosedError`.
- `JobTimeoutError`.
- `JobExecutionError`.

## Integración con la interfaz

### RenderScreen — integración completa

- El botón de simulación obtiene `MockVideoRenderer` desde el registro.
- Envía el trabajo con una copia del proyecto.
- Muestra estado y progreso en la barra existente.
- Agrega un botón **Cancelar** mientras el trabajo está activo.
- Distingue `Simulado`, `Error` y `Cancelado`.
- Al completar, guarda el proyecto en SQLite desde el hilo principal.

### ScriptScreen — integración completa

- La generación de guion obtiene `MockScriptProvider` desde el registro.
- El botón cambia a **Cancelar generación** mientras el trabajo está activo.
- El progreso se muestra en la etiqueta de estadísticas existente.
- Al completar, actualiza las escenas del proyecto y las guarda en SQLite.
- Si el usuario cambió de proyecto, el resultado se guarda en el proyecto original, no en el que esté abierto.

### StoryboardScreen y VoiceScreen — pendiente de integración

Ambas pantallas conservan sus operaciones simuladas instantáneas. No se presentan como integradas en el `JobManager`.

El patrón para integrarlas es el mismo que en Render y Script:

1. Obtener el proveedor con `app.provider_registry.get_default(kind)`.
2. Copiar el estado necesario antes de enviar el trabajo.
3. Llamar a `app.job_manager.submit(operation, func)`.
4. Consumir `poll_events_for(job_id)` desde `after()`.
5. Actualizar widgets solo en el hilo principal.
6. Guardar en SQLite al recibir el evento terminal.

## Ciclo de vida y cierre

`RelataIAApp.on_close()`:

1. Marca `_closing = True`.
2. Detiene la aceptación de nuevos trabajos con `app.job_manager.shutdown(timeout=2.0)`.
3. Solicita cancelación de trabajos activos.
4. Espera de forma controlada al hilo trabajador.
5. Cierra SQLite con el método existente.
6. Destruye la ventana.

Si una operación no coopera, el cierre no queda bloqueado indefinidamente: el hilo es daemon y el límite de espera es de 2 segundos. En ese caso el trabajo puede quedar en `CANCELLING`; no se afirma falsamente que fue cancelado.

## Pruebas realizadas

Comandos ejecutados:

```powershell
python -m compileall .
python -m unittest discover -s tests -v
python -m pip check
```

Resultado: **72 pruebas correctas**, sin fallos. Incluyen:

- 20 pruebas de credenciales de fases anteriores.
- 12 pruebas de `SettingsStore`.
- 12 pruebas de SQLite.
- 3 pruebas de datos simulados.
- 6 pruebas de registro de proveedores.
- 4 pruebas de contratos de proveedores simulados.
- 15 pruebas de `JobManager`.

Cobertura específica de Fase 2C:

1. Registrar proveedor.
2. Obtener proveedor registrado.
3. Rechazar proveedor desconocido.
4. Registrar implementaciones diferentes.
5. Comprobar disponibilidad y errores de fábrica.
6. Comprobar contratos de los cuatro proveedores simulados.
7. Comprobar cancelación y progreso de proveedores simulados.
8. Crear trabajo.
9. Ejecutar trabajo.
10. Consultar estado.
11. Actualizar progreso.
12. Obtener resultado.
13. Capturar error.
14. Cancelar trabajo pendiente.
15. Cancelar trabajo activo cooperativamente.
16. Rechazar cancelación de un trabajo terminado.
17. Comprobar transiciones y estados terminales.
18. Comprobar que los errores no filtran información sensible.
19. Comprobar varios trabajos sin bloquear el hilo principal.
20. Comprobar cierre ordenado del gestor.
21. Comprobar eventos mediante cola.
22. Comprobar aislamiento de eventos por trabajo.
23. Comprobar que no se modifican widgets desde hilos secundarios.

También se verificó manualmente:

- Arranque normal de la aplicación.
- Apertura de un proyecto y ejecución del montaje simulado desde `RenderScreen`.
- Actualización de progreso hasta `Simulado`.
- Cancelación de un montaje simulado con estado final `Cancelado`.
- Generación de guion desde `ScriptScreen` con estado final `Simulado`.

## Limitaciones pendientes

- Storyboard y Voz todavía no usan `JobManager`; conservan sus acciones simuladas instantáneas.
- No hay proveedores reales ni selección real de proveedor en la interfaz.
- No hay llamadas HTTP, TTS, generación de imágenes ni FFmpeg.
- La cancelación es cooperativa: una operación que no consulte el token no puede detenerse de inmediato.
- Los eventos se almacenan en memoria; no se persisten entre reinicios.
- El gestor usa un solo hilo trabajador. Los trabajos se ejecutan en serie, aunque el hilo principal permanece libre.
- No se implementa Fase 3.
