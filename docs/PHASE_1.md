# FASE 1 — Diseño de la interfaz gráfica

## Qué se construye

Interfaz profesional oscura con CustomTkinter para RelataIA. Esta fase no integra APIs ni renderiza video; usa datos simulados para validar el recorrido completo.

## Pantallas

- `dashboard`: panel de proyectos, estadísticas, proyectos recientes, nuevo proyecto y proyecto de ejemplo.
- `wizard`: creación de proyecto con nombre, idea, estilo, formato, duración, idioma y voz.
- `script`: generación simulada de guion, edición de escenas, título, narración, prompt visual, duración, transición, añadir/quitar escena y aprobar.
- `storyboard`: storyboard simulado, placeholders visuales, edición de prompts, regenerar imagen simulada y aprobar.
- `voice`: voz simulada, velocidad, volumen, margen para subtítulos, estado por escena y aprobar.
- `render`: preview simulado, subtítulos, música, volumen, transición, salida MP4, progreso y exportación simulada. No crea MP4 real.
- `settings`: configuración en memoria, apariencia, valores por defecto, proveedores, rutas, subtítulos y música.

## Decisiones técnicas

- `ProjectStore` permite reemplazar `InMemoryProjectStore` por `SQLiteProjectStore`.
- `ScriptProvider`, `ImageProvider`, `VoiceProvider` y `VideoRenderer` permiten integrar Gemini/Groq, Pollinations, Edge TTS y FFmpeg sin reescribir la UI.
- La paleta se centraliza en `relataia.ui.theme.Theme`.
- Los iconos se dibujan en runtime con Pillow; no hay assets externos obligatorios.
- Las fuentes usan `Segoe UI`, con fallback automático del sistema en Windows.
- No se almacenan claves API en Fase 1.

## Cómo ejecutar

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Revisión lógica

- Navegación por pantallas sin eliminar funcionalidad previa.
- `BaseScreen.on_show` estandariza recarga por `project_id`.
- `sync_scenes` sincroniza widgets editables antes de guardar.
- `StatCard.set_value` evita `configure(value=...)` sobre `CTkFrame`.
- `project_id` se mantiene para abrir escenas desde la barra lateral.
- `app.toast` centraliza mensajes de estado.
- La simulación de render usa `after` y no bloquea la UI.
- `StoryboardScreen` genera placeholders con Pillow sin archivos externos.
- `SettingsScreen` no guarda claves ni persistencia real.
- `RenderScreen` no afirma haber creado MP4; indica `Simulado`.
- `safe_filename` sanitiza el nombre de salida sin usarlo en Fase 1.

## Compatibilidad futura

La Fase 1 no crea base de datos ni proveedores reales. No se eliminarán métodos; se añadirán implementaciones compatibles con `ProjectStore` y los protocolos de `relataia.providers`.
