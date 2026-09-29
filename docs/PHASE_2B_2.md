# FASE 2B.2 — Gestión segura de credenciales API

## Qué se construye

Almacenamiento seguro de claves API para Google Gemini y Groq mediante `keyring` y **Windows Credential Manager**. La interfaz permite introducir, mostrar u ocultar durante la escritura, guardar, eliminar y consultar el estado de una credencial.

Guardar una clave **no conecta** ni activa el proveedor. No hay llamadas HTTP ni proveedores reales en esta fase.

## No se modifica

- No se reconstruye la aplicación.
- No se rediseña la pantalla de Configuración.
- No se modifica `SQLiteProjectStore`, `InMemoryProjectStore` ni `ProjectStore`.
- No se modifica `SettingsStore` ni `AppSettings`.
- No se añaden claves API a `settings.json` ni a `settings_to_dict()`.
- No se guardan credenciales en SQLite.
- No se implementa fallback inseguro.
- No se implementan Gemini, Groq, HTTP, Pollinations, Edge TTS, FFmpeg ni render.
- No se avanza a la Fase 2C.

## Archivos creados

- `relataia/security/__init__.py`.
- `relataia/security/credentials.py`.
- `tests/test_credentials.py`.
- `docs/PHASE_2B_2.md`.

## Archivos modificados

- `requirements.txt`.
  - Añade `keyring>=25.6,<26`.
- `relataia/app.py`.
  - Crea `app.credential_store = CredentialStore()`.
  - El arranque continúa funcionando si keyring no está instalado o el backend no es seguro.
- `relataia/ui/screens/settings_screen.py`.
  - Nueva sección **Credenciales API**.
  - Bloques independientes para Google Gemini y Groq.
  - Campo enmascarado, Mostrar/Ocultar, Guardar, Eliminar e indicador de estado.
  - Actualización de estados al abrir la pantalla, guardar y eliminar.
  - Botones Guardar/Eliminar deshabilitados si el almacén no está disponible.
- `README.md`.

## Dependencia

```text
keyring>=25.6,<26
```

Instalada y probada con `keyring 25.7.0` en Python 3.13 / Windows. No se actualizaron otras dependencias.

En Windows, keyring utiliza `pywin32-ctypes` para acceder a Windows Credential Manager.

## Arquitectura de CredentialStore

`relataia.security.credentials.CredentialStore` solo gestiona credenciales. No importa `AppSettings` ni `SettingsStore`.

### API

- `is_available() -> bool`
  - Comprueba que la plataforma sea Windows.
  - Importa keyring de forma diferida.
  - Consulta `keyring.get_keyring()`.
  - Acepta únicamente el backend `keyring.backends.Windows.WinVaultKeyring`.
  - Rechaza backends nulos, de archivo, de texto plano, encadenados o desconocidos.
  - Nunca lanza una excepción hacia el arranque de la aplicación.

- `save(provider, api_key) -> None`
  - Valida proveedor permitido.
  - Rechaza claves vacías o solo espacios.
  - Elimina espacios al principio y al final.
  - Exige backend seguro verificado.
  - Llama a `keyring.set_password`.
  - No devuelve la clave.

- `get_status(provider) -> CredentialStatus`
  - Devuelve `CONFIGURED`, `NOT_CONFIGURED` o `UNAVAILABLE`.
  - Nunca devuelve el contenido de la clave.
  - Usa keyring solo para comprobar existencia; el valor se descarta inmediatamente.
  - Si la consulta falla, devuelve `UNAVAILABLE` en lugar de afirmar que no está configurada.

- `delete(provider) -> bool`
  - Exige backend seguro verificado.
  - Elimina la credencial con `keyring.delete_password`.
  - Devuelve `False` si keyring informa que la credencial no existía.
  - Propaga un `CredentialError` genérico ante otros fallos.

### Proveedores e identificadores

| Proveedor | Servicio keyring | Usuario |
| --- | --- | --- |
| Google Gemini | `RelataIA.Gemini` | `api-key` |
| Groq | `RelataIA.Groq` | `api-key` |

Los identificadores son estables y específicos de RelataIA.

### Errores

- `CredentialError`: error genérico y seguro.
- `CredentialStoreUnavailableError`: almacén seguro no disponible.
- `InvalidCredentialError`: clave vacía o inválida.
- `UnknownProviderError`: proveedor no permitido.

Los mensajes no incluyen la clave. En los fallos de keyring solo se registra el tipo de excepción, nunca su contenido. Las excepciones originales no se encadenan para evitar que un traceback pueda exponer datos sensibles.

## Verificación del backend

La comprobación es estricta:

```python
type(backend).__module__.lower() == "keyring.backends.windows"
type(backend).__name__ == "WinVaultKeyring"
```

No se acepta automáticamente cualquier backend que keyring considere disponible.

Si la verificación falla:

- `is_available()` devuelve `False`.
- `save()` y `delete()` lanzan `CredentialStoreUnavailableError`.
- `get_status()` devuelve `UNAVAILABLE`.
- La pantalla muestra `Almacén seguro no disponible`.
- Guardar y Eliminar quedan deshabilitados.
- El resto de la aplicación sigue funcionando.

## Integración en Configuración

La sección **Credenciales API** mantiene el estilo visual existente:

- Una tarjeta con dos bloques independientes.
- Google Gemini y Groq.
- Campo `CTkEntry` enmascarado con `•`.
- Botón Mostrar/Ocultar que solo cambia la visibilidad de lo que el usuario está escribiendo.
- Botón Guardar.
- Botón Eliminar.
- `StatusPill` para el estado.

### Al abrir la pantalla

1. Comprueba la disponibilidad del backend.
2. Consulta el estado de Gemini.
3. Consulta el estado de Groq.
4. Actualiza los indicadores.
5. No recupera claves para mostrarlas.
6. No rellena los campos con credenciales existentes.

### Al guardar

1. Lee el campo.
2. Rechaza claves vacías.
3. Llama a `CredentialStore.save`.
4. Si funciona: limpia el campo, vuelve a enmascararlo y actualiza el estado a `Configurada`.
5. Si falla: no afirma que se guardó y muestra un mensaje seguro.
6. La clave no se registra en logs ni se muestra en mensajes.

### Al eliminar

1. Pide confirmación con un diálogo.
2. Llama a `CredentialStore.delete`.
3. Limpia el campo y lo enmascara de nuevo.
4. Actualiza el estado a `No configurada`.
5. Si la credencial no existía, informa sin provocar un error inesperado.

### Estados

| Estado | Significado |
| --- | --- |
| `Configurada` | Existe una credencial y el backend seguro está disponible. |
| `No configurada` | El backend seguro está disponible, pero no hay credencial. |
| `Almacén seguro no disponible` | Keyring no está instalado, no es Windows, el backend no es seguro o no pudo verificarse. |

## Reglas de seguridad aplicadas

- Las claves no se guardan en `data/settings.json`.
- Las claves no se guardan en SQLite.
- Las claves no se guardan en `.env`, archivos temporales ni configuración.
- Las claves no se escriben en logs ni consola.
- Las claves no se incluyen en mensajes de error.
- Las claves no se devuelven a la interfaz después de guardarse.
- No se crean copias de respaldo.
- No se cifran claves manualmente para almacenarlas en archivos.
- No se usan variables globales para conservar claves.
- No hay almacenamiento alternativo inseguro.
- No se registran excepciones de keyring que puedan contener la clave.

## Pruebas

`tests/test_credentials.py` usa mocks de keyring y directorios temporales. No accede a credenciales reales de Windows.

1. Backend seguro disponible.
2. Backend no disponible.
3. Backend de texto plano rechazado.
4. Backend nulo rechazado.
5. Backend no reconocido o encadenado rechazado.
6. Guardado correcto con limpieza de espacios.
7. Rechazo de clave vacía.
8. Rechazo de proveedor desconocido.
9. Estado configurado.
10. Estado no configurado.
11. Eliminación correcta.
12. Eliminación de credencial inexistente.
13. Error de keyring al guardar.
14. Error de keyring al eliminar.
15. Mensajes y logs sin la clave.
16. Clave ausente de `settings.json`.
17. Clave ausente de SQLite y de su esquema.
18. La interfaz no recupera claves existentes.
19. El campo se limpia y se enmascara después de guardar.
20. La interfaz sigue funcionando con el backend no disponible.

## Verificación ejecutada

- `python -m compileall .`: correcto.
- `python -m unittest discover -s tests -v`: 47 pruebas correctas.
- `python -m pip check`: sin dependencias rotas.
- Arranque real de la aplicación: correcto.
- Backend real de este equipo: `keyring.backends.Windows.WinVaultKeyring`.
- `CredentialStore.is_available()` real: `True`.
- Consulta de estado real de Gemini y Groq: `No configurada`, sin escribir credenciales.
- Guardado, limpieza del campo, enmascarado, eliminación y estado no disponible: verificados con backend falso en la interfaz real.
- `data/settings.json` no se creó durante las pruebas.
- SQLite permaneció intacto.

No se guardó, leyó ni eliminó ninguna credencial real de Windows. La escritura y eliminación reales en Windows Credential Manager solo se probaron mediante mocks.

## Limitaciones conocidas

- Guardar una clave no conecta ni activa Gemini o Groq.
- No hay llamadas HTTP ni proveedores reales.
- No hay verificación de la validez de la clave contra el proveedor.
- No hay cifrado adicional propio: se delega en Windows Credential Manager.
- En sistemas que no sean Windows, la gestión de credenciales queda deshabilitada.
- La existencia de una credencial se comprueba con la API de keyring, que internamente puede leer el valor; el valor se descarta de inmediato y nunca se devuelve.
- La escritura real en Windows Credential Manager no se ejercitó con una clave real en esta fase.
