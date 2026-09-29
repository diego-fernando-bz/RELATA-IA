# FASE 3D.1 — Arquitectura de voz narrativa y proveedor Mock

## Objetivo

Preparar arquitectura de voz narrativa sin conectar TTS real. `MockVoiceProvider` produce **WAV técnico local válido y reproducible**, no voz humana, no narración real, no síntesis AI, no servicio externo. `VoiceProvider` se conserva. `JobManager` sigue. No UI de audio. No schema SQLite. No keys. No Fase 3D.2.

---

## Inspección realizada

Se inspeccionó estado real:

- estructura.
- `VoiceProvider`.
- `MockScriptProvider`, `MockImageProvider`, `MockVideoRenderer`, `MockVoiceProvider`.
- `JobManager`, `ExecutionContext`, `CancellationToken`, eventos.
- `Project`, `Scene`.
- `ProjectStore`, `SQLiteProjectStore`.
- `ProviderRegistry`.
- Fase 2C, 3A, 3B, 3C.1, 3C.2.
- tests.
- `VoiceScreen` no modificada.
- `CredentialStore` no modificado.
- `AppSettings` no modificado.
- `SQLite` no modificado.

Contrato real:

```python
class VoiceProvider(Protocol):
    provider_id: str
    display_name: str
    def list_voices(self, language: str) -> list[str]: ...
    def synthesize(
        self,
        text: str,
        voice_id: str,
        output_path: Path,
        *,
        context: ExecutionContext | None = None,
    ) -> Path: ...
```

---

## Contrato `VoiceProvider`: ¿cambios?

**Sin modificar `relataia/providers/base.py`.** Es suficiente. No se añade `scene`, `output_format`, `sample_rate`, `language`, `speed`, `api_key`, etc. Texto + voice id + output + context. No se rompe `MockVoiceProvider` existente. No se cambia `ImageProvider`, `ScriptProvider`, `VideoRenderer`. No se cambia `Scene`. `scene.audio_path` no se escribe. No se cambia `JobManager`. No se añade dependencia. `list_voices` no tiene context; no es operación larga. `synthesize` context optional. `context.check_cancelled` se usa. no UI. no API. no key. no DB.

La Fase 3D.1 no necesita `scene.audio_path` persistence. No migración.

---

## Arquitectura

`MockVoiceProvider` `ProviderKind.VOICE + "mock"` en `ProviderRegistry`. No real TTS. `provider_id="mock"`, `display_name="Simulado"`. no duplicate. `create_default_registry` no args. default `mock`. no key. no auto provider. `app.provider_registry` existing. no `app` modifications. no `CredentialStore`. no `AppSettings`. no `SettingsStore`. no external `JobManager` extra threads. no UI. no render. no image. no music. no `RenderScreen`.

`synthesize`:

1. `active.check_cancelled()` before.
2. validate `text` non-empty `str`, `voice_id` non-empty `str`.
3. `output_path=Path(output_path)`.
4. `active.check_cancelled()`.
5. `_simulate` existing `steps`, `delay_seconds`, `report_progress`, cancellation.
6. `active.check_cancelled()`.
7. if `.wav`, `_write_mock_wav`.
8. `active.check_cancelled()`.
9. return `output_path` according contract.

`list_voices` existing `MOCK_VOICES`, `language` no filter, no real TTS. no new selection UI. Unknown voice id no real voice; non-empty accepted as Mock input. `mock-narrator`, `mock-male`, `mock-female`, `mock-neutral`, `mock-storyteller`.

### Legacy compatibility

Existing `MockVoiceProvider` `.bin` no-op output preserved. New WAV generated for `.wav`. no other extension invented. no `.bin` WAV. output requested. no `scene` output. no change test. no `MockImageProvider` no-file affected; no `MockVideoRenderer`; no script. no contract.

---

## `MockVoiceProvider` / WAV

Adapted in `relataia/providers/mock.py`. No real voice. 

- output `.wav`.
- WAV **PCM**, mono, 16-bit little endian, sample width 2, sample rate 8000 Hz, 1 channel.
- `wave`.
- `nframes=6000`, duration `0.75` seconds.
- deterministic two short sine tones (`440Hz` then `660Hz`), amplitude `0.2`, no speech.
- technical demo only; `MOCK` class, not voice. no TTS. no human. no narrative claim.
- `wave.open`, set channels/sample width/framerate, `writeframes`.
- verify channels/sample width/rate/nframes/read data.
- `tempfile.mkstemp`, same dir `.tmp`, close fd.
- output parent `mkdir(parents=True, exist_ok=True)`.
- `os.replace` atomic.
- output verified non-empty `size > 44`.
- `wave` reread temp.
- no `wave` `.tmp` considered success.
- temp `unlink(missing_ok=True)` finally.
- no incomplete `.wav`.
- `ProviderConfigurationError` invalid inputs.
- `ProviderError` safe writing `from None`, no `str(exc)`.
- `OperationCancelled`.
- no secrets/no keys/no network/no real API. no real voice. no additional dependency. no `wave` external.
- output on cancellation after `os.replace` removed if replaced; temp removed. no incomplete. no success. existing output handling no intentional partial. 

No `time.sleep` main; `_simulate` worker if called; JobManager. provider no own thread. no UI.

---

## Cancelación / JobManager

`ExecutionContext`, `CancellationToken`. `active.check_cancelled`. `_simulate`. `_write_mock_wav`. `OperationCancelled`. no `Thread.kill`. no `async`. no own worker. no UI. no key.

`JobManager.submit("mock_voice", lambda context: provider.synthesize(..., output_path, context=context))`. `JobManager` converts errors `FAILED`, cancellation `CANCELLED`, no success. no widgets. no key. `JobSnapshot` no key. no event key. no partial result. no extra thread. no persistence. no `JobManager` modification. no `CredentialStore`.

Cancellation checks before/during/after. `_simulate`, output parent, WAV frames chunks, temp verification, before `os.replace`, after `os.replace`. If cancellation after writing no `SUCCEEDED`. no incomplete. no partial `audio_path`. no app update. 

---

## Errores

`ProviderConfigurationError` for invalid. `ProviderError` safe writing. `OperationCancelled`. `JobManager`. no `Credential...`. no API. no key. no `eval`. no unsafe. no `__cause__`. no `str(exc)`. no `Path` injection. no output success invalid. 

---

## Archivos

### Created
- `docs/PHASE_3D_1.md`
- `tests/test_voice_provider.py`

### Modified
- `relataia/providers/mock.py`
  - functional `MockVoiceProvider`, `_write_mock_wav`, safe WAV atomic temp.
- `README.md`
No other. no `requirements`. no `VoiceProvider`. no `JobManager`. no `CredentialStore`. no `Scene`. no SQLite. no `VoiceScreen`. no `AppSettings`. no `SettingsStore`. no `Render`. no images. no real TTS.

---

## Pruebas

`python -m compileall .`, `python -m unittest discover -s tests -v`, `pip check`. local deterministic no net/keyring/real API. no key. 

15 tests `tests/test_voice_provider.py`:

1 registration/contract.
2 valid reproducible WAV.
3 no temp.
4 create dir.
5 output path + legacy `.bin`.
6 invalid text/voice.
7 unknown mock voice no API.
8 write error + cleanup.
9 cancellation before.
10 during.
11 after write cleanup.
12 JobManager no extra main.
13 JobManager cancellation.
14 no regressions.
15 `Scene.audio_path` no write.

Regression 163 +15 = **178**. no old test removed. no test changes. no output.

## Verificación final

Recorded actual commands. No real call. no key. no API. app startup checked. registry checked. WAV generation checked. `wave.open/readframes` checked. no schema. no data images. 

## Limitaciones

- technical WAV not speech.
- no real TTS.
- no provider selection UI.
- no voice config.
- no `scene.audio_path` persistence.
- no audio player.
- no `Storyboard`/`VoiceScreen` integration.
- no `JobManager` change.
- no schema.
- no real keys/API.
- no `render`.
- no `music`.
- no `subtitles`.
- no `Gemini`/`Groq` changes.
- no Fase 3D.2.
- `.wav` only for new mock; legacy `.bin` no-op preserved; no output conversion other.
- cancellation cooperative; no remote/immediate kill (no remote anyway).
- no old output atomic backup; no partial success.
- no voice quality.

## Pendiente

Fase 3D.2 no autorizada. no UI. no real provider. no keys. no DB. no `audio_path`. no render. **DETENTE.**
