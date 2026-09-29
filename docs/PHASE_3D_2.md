# FASE 3D.2 — Gestión de audio narrativo por escena

## 1. Objetivos

Integrar audio Mock por escena en **Storyboard**. `MockVoiceProvider` genera WAV local. Cada escena conserva `audio_path`. Usuario puede generar, regenerar, reproducir, ver estado, no perder old, reabrir. No TTS real/no provider redesign. No Fase 3E. No Fase posterior. No schema migration. 

---

## 2. Inspección realizada

Se inspeccionó estado real, no se asumió informes:

- proyecto.
- `VoiceProvider`.
- `MockVoiceProvider` Fase 3D.1.
- `JobManager`, `ExecutionContext`, `CancellationToken`, eventos.
- `StoryboardScreen`.
- `VoiceScreen`.
- `Scene`, `Project`, `ProjectStore`, `SQLiteProjectStore`.
- imágenes `image_path`.
- schema SQLite.
- `app`.
- tests.

Confirmado `Scene.audio_path: str | None`. `SQLite` `scenes.audio_path TEXT NULL`. `_insert_scene` persiste. `_row_to_scene` recupera. `_save_project` no borra archivos, reinserta `audio_path`. `image_path`. `schema_version=1`. `VoiceScreen`. `winsound`. 

No se necesita añadir `audio_path`. No cambiar modelo. No migrar. `ProjectStore`. no `Path` model; `Scene.audio_path` string `None`. `scene.image_path`. no key. no `AppSettings`. no `CredentialStore`.

---

## 3. Persistencia / cambios SQLite

**Sin cambios en SQLite, schema o modelos.** No `SCHEMA_VERSION`. No migración. No `audio_path` nuevo; ya Fase 3D.1. `Scene.audio_path`. `SQLiteProjectStore` no modificado. no `image_path`. no DB. no `settings`. no key. 

`scene.audio_path` string relativa:
`data/audio/<safe_project_id>/<safe_scene_id>/audio_<uuid4>.wav`.
- `Path.as_posix`.
- `base_dir`.
- no rutas absolutas innecesarias; existing absolute audio_path puede leer; no convertir old.
- safe components no `..`, no slash.
- `mkdir`.
- unique.
- no `narration` filename.
- no arbitrary.
- no `scene.audio_path` used as output provider; app output.
- old projects `NULL`.
- invalid `mock://audio` not valid audio.
- missing/corrupt not audio.
- no image loss.
- no old audio delete.
- no other projects.
- output temp `MockVoiceProvider`, no `.tmp`.
- no partial SQLite; transaction.
- old output remains until new verified + `save_project`.
- no new output if SQLite failure.
- no `mock://audio` new.
- images unaffected.

`app.audio_dir`. 

---

## 4. Arquitectura

`StoryboardScreen` no rediseño. 

Image jobs existing `_jobs_by_scene`, `_scene_for_job`; audio separate `_audio_jobs_by_scene`, `_audio_scene_for_job`, `_audio_project_for_job`, `_audio_output_for_job`, `_audio_previous_for_job`, `_audio_states`. 
No duplicate per scene. Multiple scenes. no duplicate jobs. no conflicts. no `JobManager` change. 
`_schedule_poll`, `_poll_jobs`. 
`_apply_audio_event`. 
main thread UI; no worker widget; no HTTP main; `winsound` async; no extra audio thread; no app close callback. 
`app._closing`; `_widget_exists`; `_cancel_poll`; `on_close` stop audio. 
no key. no real. no API. no `VoiceScreen` duplicate. no `Render`. no audio sync. no real music. 

### `VoiceScreen`

Not redesign. No second manager. Fase 3D.2 audio management in Storyboard. 
Minimal fix: `VoiceScreen.generate_voice` no longer writes `mock://audio`, preserves `scene.audio_path`, only `voice_id`, `subtitles`, status; status valid file. no real. no MockVoice call. no key. no schema. 
No `VoiceScreen` playback changes; not phase. no claim. 

---

## 5. Audio Mock

Uses `MockVoiceProvider` `ProviderKind.VOICE + "mock"`; `provider.synthesize(scene.narration, voice_id, output_path, context=context)`. 
No real. no `MockVoice` subclass. no key. no network. 
WAV output path `.wav`. 
`voice_id` `project.voice_id` fallback `mock-narrator`; `MockVoiceProvider` no real selection. 
Only mock voice registered. no `EdgeTTS`, `ElevenLabs`, `Loquendo`, no TTS, no new `AppSettings`, no UI controls. 

`JobManager.submit("generate_voice", run_audio)`. 
`JobManager` existing. `ExecutionContext`. `OperationCancelled`. no extra worker. no `JobManager` mod. no UI widget. no key. 

`provider_registry.get(VOICE,"mock")`. no auto selection. no silent fallback. no auto provider. no `get_default` change. 

---

## 6. Flujo generación

1. scene exists.
2. `narration.strip` no empty.
3. project exists.
4. no duplicate.
5. previous `audio_path`.
6. `deepcopy(scene)`.
7. `previous`.
8. new `output_path`.
9. `MockVoiceProvider.synthesize`.
10. `JobManager`.
11. no UI before persistence.
12. `SUCCEEDED`.
13. `_is_valid_audio`.
14. re-read project/scene.
15. `scene.audio_path` relative.
16. `app.store.save_project(project)`.
17. SQLite transaction.
18. update project/UI.
19. old not delete.
20. no partial.

`image_path` preserved. no other scene changes. no `image`. no prompt edit? Storyboard currently sync image prompts before image jobs; audio snapshot uses current saved. no `audio`. no `scene` mutation worker. 

### Regeneración no destructiva

- old `scene.audio_path` unchanged while job.
- new unique.
- old file not deleted.
- failure/cancel no new association.
- `old_value` restored on SQLite error.
- output new removed.
- no temp.
- no partial.
- no old.
- no `image`. 

### Cancelación

`JobManager.cancel`.
`CANCELLING` -> `CANCELLED`.
no `SUCCEEDED`.
no partial `audio_path`.
old.
`MockVoiceProvider` cleanup temp/output.
no incomplete.
no close. 

### Pendiente / error close

`app.job_manager.shutdown(timeout=2)`. screen `on_close`, stop audio. no events. no widgets. no keyring. no partial. no crash. 

---

## 7. Estados UI

Storyboard scene:

- image existing.
- **Audio: `Sin audio`, `Generando`, `Audio disponible`, `Error`, `Cancelado`.** `Cancelando`. 
- `Generar audio` / `Regenerar audio`.
- `Cancelar audio`.
- `Reproducir`.
- `Detener`.
- `JobManager` `PENDING`, `RUNNING`, `SUCCEEDED`, `FAILED`, `CANCELLING`, `CANCELLED`.
- `JobEvent` `CREATED`, `STARTED`, `PROGRESS`, `SUCCEEDED`, `FAILED`, `CANCELLATION_REQUESTED`, `CANCELLED`.
- progress `int`. no widget worker. no real status if invalid. 
- no `AudioProvider` real. no fake `mock://`. no fake success. 
- actual `wave` verify. 

---

## 8. Reproducción

No new dependency. **`winsound` standard library on Windows 11.** 
`wave` verify `nframes`, `readframes`, file size. 
`winsound.PlaySound(str(path), SND_FILENAME | SND_ASYNC | SND_NODEFAULT)`.
- `SND_ASYNC`.
- no main block.
- no `winsound.Stop` (not API); stop = `PlaySound(None, SND_PURGE)`.
- `winsound.PlaySound(None, SND_PURGE)`. no `winsound.Stop`.
- missing invalid no call.
- catch `OSError`, `RuntimeError`, no crash.
- stop resources `stop_audio`, `on_close`.
- `_playing_scene_id`.
- only one. no pause.
- no `sleep`.
- no `async`.
- `winsound` Windows; app Windows. no Linux requirement.
- actual physical hardware not tested; tests mock `winsound`. 

---

## 9. Errores

`JobManager` `FAILED`, `CANCELLED`. `ProviderError`. `ProjectStoreError`, `SQLiteProjectStoreError`. `OperationCancelled`. `wave.Error`. `winsound`. no key. 
- empty text `FAILED` no job if Storyboard checks; provider `ProviderConfigurationError`.
- missing project/scene.
- no provider.
- `ProviderError`.
- `MockVoiceProvider` output `ProviderError`.
- invalid WAV.
- SQLite `ProjectStoreError`, restore old, no output.
- missing output.
- play.
- close.
No crash. no partial. no success invalid. no key. no `__cause__`. no raw. no network. 

---

## 10. Archivos

### Created
- `docs/PHASE_3D_2.md`
- `tests/test_storyboard_audio.py`

### Modified
- `relataia/ui/screens/storyboard_screen.py` — audio controls/jobs/events/status/WAV check/winsound/regeneration/safe output/on_close.
- `relataia/app.py` — `audio_dir`.
- `relataia/ui/screens/voice_screen.py` — no `mock://audio`, preserve generated `audio_path`, no second manager.
- `relataia/ui/screens/storyboard_screen.py`; `README.md`.
No `requirements`. no schema. no `Scene`. no `MockVoiceProvider` Fase3D.1 logic. no `JobManager`. no `VoiceProvider`. no `CredentialStore`. no `SettingsStore`. no `Render`. no `Gemini`/`Groq`. no `MockImage`. no `MockScript`. no `MockVideo`. no key. no migration. 

---

## 11. Pruebas

`python -m compileall .`, `python -m unittest discover -s tests -v`, `python -m pip check`. local deterministic no net/no key/no hardware/no real TTS. `winsound` mocked. no SQLite real test. no output. no output. 

20 tests `tests/test_storyboard_audio.py`:
1 schema `audio_path`.
2 old.
3 generate.
4 reopen.
5 invalid.
6 regen/fail.
7 cancel.
8 cancel after write.
9 empty.
10 missing.
11 missing/corrupt.
12 safe path.
13 no duplicate/multi.
14 worker.
15 playback.
16 missing.
17 playback error.
18 only mock.
19 regression.
20 states.

### Regression
15 Fase3D.1 + storyboard images + all. **198 total vs 178 previous**. no removed. no real. no key. no output. CTk internal `invalid command name` noise no failures. 

### Migration test
Schema 1, old NULL, no migration, no image loss, `audio_path`, reopen. 

### Application test
startup/shutdown checked. no external. 

---

## 12. Limitaciones

- Mock WAV no human speech.
- no TTS real.
- no provider selection UI new.
- no voice effects.
- no `VoiceScreen` playback new.
- no `VoiceScreen` audio generation new.
- no `scene.audio_path` playback `VoiceScreen`.
- no subtitle sync.
- no render.
- no music/effects.
- no MP4.
- no `SND_PURGE` guaranteed hardware test.
- no no-crash unknown WAV corner.
- no JobManager persistence.
- no old output backup restoration on cancellation after atomic `os.replace` before SQLite; old file remains; not associated; no partial. (Mock provider cancellation removes new output if not persisted; no old replace output; new unique.)
- no image import.
- no Fase 3E.

## Pendiente

No real TTS, no key, no `render`, no Fase 3E. **DETENTE.**
