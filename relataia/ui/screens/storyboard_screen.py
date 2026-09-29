from __future__ import annotations

import os
import re
import tempfile
import wave
import winsound
from copy import deepcopy
from pathlib import Path
from tkinter import filedialog
from uuid import uuid4

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageOps, UnidentifiedImageError

from ...core.job_manager import (
    JobEvent,
    JobEventType,
    JobNotFoundError,
    JobStateError,
)
from ...core.models import Project, Scene
from ...core.project_store import ProjectStoreError
from ...providers import ProviderConfigurationError, ProviderError, ProviderKind
from ..components import (
    Card,
    FieldLabel,
    GhostButton,
    HelperText,
    PrimaryButton,
    SecondaryButton,
    StatusPill,
    font,
    title_font,
)
from .base import BaseScreen

_SCENE_STATES = {
    "empty": "Sin imagen",
    "image": "Imagen lista",
    "pending": "Pendiente",
    "running": "Generando",
    "cancelling": "Cancelando",
    "failed": "Error",
    "cancelled": "Cancelado",
}

_AUDIO_STATES = {
    "empty": "Sin audio",
    "pending": "Generando",
    "running": "Generando",
    "cancelling": "Cancelando",
    "audio": "Audio disponible",
    "failed": "Error",
    "cancelled": "Cancelado",
}

_SUBTITLE_STATES = {
    "empty": "Sin subtítulos",
    "pending": "Generando",
    "running": "Generando",
    "cancelling": "Cancelando",
    "subtitle": "Subtítulos listos",
    "failed": "Error",
    "cancelled": "Cancelado",
}

IMPORT_FILETYPES = [
    ("Imágenes PNG/JPG/JPEG/WEBP", "*.png *.jpg *.jpeg *.webp"),
    ("PNG", "*.png"),
    ("JPEG", "*.jpg *.jpeg"),
    ("WEBP", "*.webp"),
]
SUPPORTED_IMPORT_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
SUPPORTED_IMPORT_FORMATS = {"PNG", "JPEG", "WEBP"}
MAX_IMPORT_BYTES = 50 * 1024 * 1024
MAX_IMPORT_DIMENSION = 16384
MAX_IMPORT_PIXELS = 50_000_000


class StoryboardScreen(BaseScreen):
    """Storyboard con imÃ¡genes por escena, JobManager y MockImageProvider."""

    def __init__(self, master: ctk.CTkBaseClass, app, **kwargs) -> None:
        super().__init__(master, app, **kwargs)
        self.project_id: str | None = None
        self.project: Project | None = None
        self.prompt_widgets: dict[str, ctk.CTkTextbox] = {}
        self.scene_widgets: dict[str, dict[str, object]] = {}
        self._jobs_by_scene: dict[str, str] = {}
        self._scene_for_job: dict[str, str] = {}
        self._project_for_job: dict[str, str] = {}
        self._output_for_job: dict[str, Path] = {}
        self._previous_for_job: dict[str, str | None] = {}
        self._scene_states: dict[str, str] = {}
        self._audio_jobs_by_scene: dict[str, str] = {}
        self._audio_scene_for_job: dict[str, str] = {}
        self._audio_project_for_job: dict[str, str] = {}
        self._audio_output_for_job: dict[str, Path] = {}
        self._audio_previous_for_job: dict[str, str | None] = {}
        self._audio_states: dict[str, str] = {}
        self._import_jobs_by_scene: dict[str, str] = {}
        self._import_scene_for_job: dict[str, str] = {}
        self._import_project_for_job: dict[str, str] = {}
        self._import_output_for_job: dict[str, Path] = {}
        self._import_previous_for_job: dict[str, str | None] = {}
        self._playing_scene_id: str | None = None
        self._subtitle_jobs_by_scene: dict[str, str] = {}
        self._subtitle_scene_for_job: dict[str, str] = {}
        self._subtitle_project_for_job: dict[str, str] = {}
        self._subtitle_output_for_job: dict[str, Path] = {}
        self._subtitle_previous_for_job: dict[str, str | None] = {}
        self._subtitle_states: dict[str, str] = {}
        self._poll_scheduled = False
        self._poll_after_id: str | None = None
        self.build()

    def build(self) -> None:
        root = ctk.CTkFrame(self, fg_color="transparent")
        root.grid(row=0, column=0, sticky="nsew", padx=24, pady=20)
        root.grid_columnconfigure(0, weight=1)
        root.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(root, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        header.grid_columnconfigure(0, weight=1)
        GhostButton(header, "Volver", image=self.app.icons.icon("chevron-left", 16), compound="left", command=lambda: self.app.show_screen("script", project_id=self.project_id), width=100).grid(
            row=0, column=0, sticky="w"
        )
        self.title_label = ctk.CTkLabel(header, text="Storyboard", font=title_font(20), text_color=self.theme.text, anchor="w")
        self.title_label.grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.subtitle_label = ctk.CTkLabel(header, text="Revisa prompts, orden y genera imÃ¡genes Mock por escena.", font=font(12), text_color=self.theme.text_muted, anchor="w")
        self.subtitle_label.grid(row=2, column=0, sticky="w", pady=(2, 0))

        actions = ctk.CTkFrame(header, fg_color="transparent")
        actions.grid(row=0, column=1, rowspan=3, sticky="e")
        SecondaryButton(actions, "Generar imÃ¡genes", image=self.app.icons.icon("sparkle", 17), compound="left", command=self.generate_images, width=160).grid(row=0, column=0, padx=(0, 8))
        PrimaryButton(actions, "Aprobar y continuar", image=self.app.icons.accent("chevron-right", 17), compound="right", command=self.approve, width=180).grid(row=0, column=1)

        toolbar = Card(root, theme=self.theme)
        toolbar.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        toolbar.grid_columnconfigure(1, weight=1)
        StatusPill(toolbar, "Mock Â· imÃ¡genes locales", kind="accent", theme=self.theme).grid(row=0, column=0, sticky="w", padx=12, pady=10)
        self.stats_label = ctk.CTkLabel(toolbar, text="", font=font(12), text_color=self.theme.text_muted, anchor="w")
        self.stats_label.grid(row=0, column=1, sticky="w", padx=8, pady=10)
        HelperText(toolbar, "SimulaciÃ³n local Â· no IA real Â· no API", theme=self.theme).grid(row=0, column=2, sticky="e", padx=12, pady=10)

        self.scroll = ctk.CTkScrollableFrame(root, fg_color="transparent", corner_radius=0)
        self.scroll.grid(row=2, column=0, sticky="nsew")
        self.scroll.grid_columnconfigure(0, weight=1)

    def on_show(self, *, project_id: str | None = None, **kwargs) -> None:
        if project_id:
            self.project_id = project_id
        self.load_project()

    def load_project(self) -> None:
        if not self.project_id:
            return
        project = self.app.store.get_project(self.project_id)
        if project is None:
            self.app.toast("No se encontrÃ³ el proyecto.", kind="danger")
            self.app.show_screen("dashboard")
            return
        self.project = project
        self.title_label.configure(text=f"Storyboard Â· {project.name}")
        self.render()

    def render(self) -> None:
        for child in self.scroll.winfo_children():
            child.destroy()
        self.prompt_widgets.clear()
        self.scene_widgets.clear()
        if self.project is None:
            return

        if not self.project.scenes:
            card = Card(self.scroll, theme=self.theme)
            card.grid(row=0, column=0, sticky="ew", pady=8)
            ctk.CTkLabel(card, text="No hay escenas. Vuelve al guion y genera escenas.", font=font(13), text_color=self.theme.text_muted).grid(
                row=0, column=0, padx=20, pady=22
            )
            return

        for index, scene in enumerate(self.project.scenes):
            self._render_scene(index, scene)

        self.stats_label.configure(text=f"{len(self.project.scenes)} escenas Â· {self.project.total_duration_seconds:.1f}s Â· formato {self.project.aspect_ratio}")
        self._schedule_poll()

    def _render_scene(self, index: int, scene: Scene) -> None:
        card = Card(self.scroll, theme=self.theme)
        card.grid(row=index, column=0, sticky="ew", pady=7)
        card.grid_columnconfigure(1, weight=1)

        preview = ctk.CTkLabel(
            card,
            text="",
            image=self._image_for_scene(scene, (132, 224)),
            width=132,
            height=224,
            fg_color=self.theme.surface_alt,
            corner_radius=10,
        )
        preview.grid(row=0, column=0, rowspan=4, sticky="n", padx=14, pady=14)

        body = ctk.CTkFrame(card, fg_color="transparent")
        body.grid(row=0, column=1, sticky="nsew", padx=(0, 14), pady=12)
        body.grid_columnconfigure(0, weight=1)

        top = ctk.CTkFrame(body, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew")
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(top, text=f"{scene.order:02d} Â· {scene.title}", font=title_font(15), text_color=self.theme.text, anchor="w").grid(row=0, column=0, sticky="w")
        StatusPill(top, f"{scene.duration_seconds:.1f}s", kind="muted", theme=self.theme).grid(row=0, column=1, sticky="e")

        ctk.CTkLabel(body, text=scene.narration, font=font(12), text_color=self.theme.text_muted, anchor="w", justify="left", wraplength=760).grid(
            row=1, column=0, sticky="w", pady=(5, 8)
        )

        FieldLabel(body, "Prompt de imagen", theme=self.theme).grid(row=2, column=0, sticky="w", pady=(2, 3))
        prompt = ctk.CTkTextbox(
            body,
            height=72,
            font=font(12),
            fg_color=self.theme.surface_alt,
            border_color=self.theme.border,
            border_width=1,
            text_color=self.theme.text,
            corner_radius=10,
            wrap="word",
        )
        prompt.insert("1.0", scene.image_prompt)
        prompt.grid(row=3, column=0, sticky="ew")
        self.prompt_widgets[scene.id] = prompt

        controls = ctk.CTkFrame(body, fg_color="transparent")
        controls.grid(row=4, column=0, sticky="ew", pady=(8, 0))
        controls.grid_columnconfigure(0, weight=1)
        state = self._scene_states.get(scene.id, self._scene_state(scene))
        status_label = HelperText(controls, self._status_text(scene.id, state), theme=self.theme)
        status_label.grid(row=0, column=0, sticky="w")
        button_label = "Regenerar imagen" if scene.image_path else "Generar imagen"
        button = SecondaryButton(
            controls,
            button_label,
            image=self.app.icons.icon("refresh" if scene.image_path else "sparkle", 14),
            compound="left",
            command=lambda s=scene: self.generate_scene_image(s),
            width=170,
            height=30,
        )
        button.grid(row=0, column=1, sticky="e", padx=(6, 0))
        cancel_button = SecondaryButton(controls, "Cancelar", command=lambda s=scene.id: self.cancel_generation(s), width=90, height=30)
        cancel_button.grid(row=0, column=2, sticky="e", padx=(6, 0))
        cancel_button.grid_remove()
        import_button = SecondaryButton(
            controls,
            "Importar imagen",
            command=lambda s=scene.id: self.import_scene_image(s),
            width=150,
            height=30,
        )
        import_button.grid(row=0, column=3, sticky="e", padx=(6, 0))

        audio_controls = ctk.CTkFrame(body, fg_color="transparent")
        audio_controls.grid(row=5, column=0, sticky="ew", pady=(8, 0))
        audio_controls.grid_columnconfigure(0, weight=1)
        audio_state = self._audio_states.get(scene.id, self._audio_state(scene))
        audio_status = HelperText(audio_controls, _AUDIO_STATES.get(audio_state, audio_state), theme=self.theme)
        audio_status.grid(row=0, column=0, sticky="w")
        audio_button = SecondaryButton(
            audio_controls,
            "Regenerar audio" if self._is_valid_audio_for_scene(scene) else "Generar audio",
            command=lambda s=scene.id: self.generate_scene_audio(s),
            width=160,
            height=30,
        )
        audio_button.grid(row=0, column=1, sticky="e", padx=(6, 0))
        audio_cancel = SecondaryButton(audio_controls, "Cancelar audio", command=lambda s=scene.id: self.cancel_audio(s), width=120, height=30)
        audio_cancel.grid(row=0, column=2, sticky="e", padx=(6, 0))
        audio_cancel.grid_remove()
        audio_play = SecondaryButton(audio_controls, "Reproducir", command=lambda s=scene.id: self.play_scene_audio(s), width=100, height=30)
        audio_play.grid(row=1, column=1, sticky="e", padx=(6, 0), pady=(4, 0))
        audio_stop = SecondaryButton(audio_controls, "Detener", command=self.stop_audio, width=100, height=30)
        audio_stop.grid(row=1, column=2, sticky="e", padx=(6, 0), pady=(4, 0))

        # Subtítulos
        subtitle_controls = ctk.CTkFrame(body, fg_color="transparent")
        subtitle_controls.grid(row=6, column=0, sticky="ew", pady=(8, 0))
        subtitle_controls.grid_columnconfigure(0, weight=1)
        subtitle_state = self._subtitle_states.get(scene.id, self._subtitle_state(scene))
        subtitle_status = HelperText(subtitle_controls, _SUBTITLE_STATES.get(subtitle_state, subtitle_state), theme=self.theme)
        subtitle_status.grid(row=0, column=0, sticky="w")
        subtitle_button = SecondaryButton(
            subtitle_controls,
            "Regenerar subtítulos" if self._has_subtitle_text(scene) else "Generar subtítulos",
            command=lambda s=scene.id: self.generate_scene_subtitles(s),
            width=160,
            height=30,
        )
        subtitle_button.grid(row=0, column=1, sticky="e", padx=(6, 0))
        subtitle_cancel = SecondaryButton(subtitle_controls, "Cancelar subtítulos", command=lambda s=scene.id: self.cancel_subtitles(s), width=120, height=30)
        subtitle_cancel.grid(row=0, column=2, sticky="e", padx=(6, 0))
        subtitle_cancel.grid_remove()
        subtitle_text = ctk.CTkTextbox(
            subtitle_controls,
            height=54,
            font=font(11),
            fg_color=self.theme.surface_alt,
            border_color=self.theme.border,
            text_color=self.theme.text,
            corner_radius=10,
            wrap="word",
        )
        subtitle_text.insert("1.0", scene.subtitles or "")
        subtitle_text.grid(row=1, column=0, columnspan=3, sticky="ew", padx=(0, 0), pady=(4, 0))
        self.subtitle_widgets[scene.id] = subtitle_text

        self.scene_widgets[scene.id] = {
            "card": card,
            "preview": preview,
            "status": status_label,
            "button": button,
            "cancel": cancel_button,
            "import_button": import_button,
            "audio_status": audio_status,
            "audio_button": audio_button,
            "audio_cancel": audio_cancel,
            "audio_play": audio_play,
            "audio_stop": audio_stop,
            "subtitle_status": subtitle_status,
            "subtitle_button": subtitle_button,
            "subtitle_cancel": subtitle_cancel,
            "subtitle_text": subtitle_text,
        }
        self._refresh_scene_widgets(scene.id)
        self._refresh_audio_widgets(scene.id)
        self._refresh_subtitle_widgets(scene.id)

    # ------------------------------------------------------------------
    # GeneraciÃ³n Mock con JobManager
    # ------------------------------------------------------------------

    def generate_images(self) -> None:
        if self.project is None:
            return
        self.sync_prompts()
        project = self.app.store.get_project(self.project.id) if self.project.id else None
        scenes = list((project or self.project).scenes)
        for scene in scenes:
            self._submit_scene(scene)

    def generate_scene_image(self, scene: Scene) -> None:
        """Genera una imagen Mock individual para una escena."""
        self._sync_single_prompt(scene.id)
        project = self.app.store.get_project(self.project.id) if self.project and self.project.id else None
        if project is None:
            self.app.toast("No se encontrÃ³ el proyecto.", kind="danger")
            return
        current = self._scene_by_id(project, scene.id)
        if current is None:
            self.app.toast("No se encontrÃ³ la escena.", kind="danger")
            return
        self._submit_scene(current)

    def regenerate_scene_image(self, scene: Scene) -> None:
        """Conserva nombre histÃ³rico; regenera sin borrar la imagen anterior."""
        self.generate_scene_image(scene)

    def cancel_generation(self, scene_id: str) -> None:
        job_id = self._jobs_by_scene.get(scene_id)
        if job_id is None:
            return
        try:
            self.app.job_manager.cancel(job_id)
        except (JobStateError, JobNotFoundError) as exc:
            self.app.toast(str(exc), kind="warning")
            return
        self._scene_states[scene_id] = "cancelling"
        self._refresh_scene_widgets(scene_id)

    def _submit_scene(self, scene: Scene) -> None:
        if self.project is None or not self.project.id:
            return
        scene_id = scene.id
        if scene_id in self._jobs_by_scene or scene_id in self._import_jobs_by_scene:
            self.app.toast("Esa escena ya tiene una generaciÃ³n en curso.", kind="warning")
            return

        try:
            provider = self.app.provider_registry.get(ProviderKind.IMAGE, "mock")
        except ProviderError as exc:
            self.app.toast(exc.user_message, kind="danger")
            self._scene_states[scene_id] = "failed"
            self._refresh_scene_widgets(scene_id)
            return

        project_id = self.project.id
        previous_image = scene.image_path
        scene_snapshot = deepcopy(scene)
        output_path = self._new_output_path(project_id, scene_id)

        def run_image(context):
            return provider.generate_image(scene_snapshot, output_path, context=context)

        try:
            job_id = self.app.job_manager.submit("generate_image", run_image)
        except Exception:
            self._scene_states[scene_id] = "failed"
            self._refresh_scene_widgets(scene_id)
            self.app.toast("No se pudo iniciar la generaciÃ³n de imagen.", kind="danger")
            return

        self._jobs_by_scene[scene_id] = job_id
        self._scene_for_job[job_id] = scene_id
        self._project_for_job[job_id] = project_id
        self._output_for_job[job_id] = output_path
        self._previous_for_job[job_id] = previous_image
        self._scene_states[scene_id] = "pending"
        self._refresh_scene_widgets(scene_id)
        self._schedule_poll()

    # ------------------------------------------------------------------
    # Importación propia de imágenes, no destructiva
    # ------------------------------------------------------------------

    def import_scene_image(self, scene_id: str) -> None:
        """Importa PNG/JPG/JPEG/WEBP desde Windows mediante diálogo nativo."""
        if self.app._closing:
            return
        if self.project is None or not self.project.id:
            self.app.toast("No se encontró el proyecto.", kind="danger")
            return
        if scene_id in self._jobs_by_scene or scene_id in self._import_jobs_by_scene:
            self.app.toast("Esa escena ya tiene una operación de imagen en curso.", kind="warning")
            return

        project = self.app.store.get_project(self.project.id)
        scene = self._scene_by_id(project, scene_id) if project is not None else None
        if project is None or scene is None:
            self.app.toast("No se encontró la escena.", kind="danger")
            return

        selected = filedialog.askopenfilename(
            parent=self,
            title="Importar imagen para la escena",
            filetypes=IMPORT_FILETYPES,
        )
        # Cancelar el selector no produce cambios ni error.
        if not selected:
            return

        source_path = Path(selected)
        project_id = project.id
        previous_image = scene.image_path
        previous_audio = scene.audio_path

        try:
            source_suffix = source_path.suffix.lower()
            if source_suffix not in SUPPORTED_IMPORT_EXTENSIONS:
                raise ProviderConfigurationError(
                    "Formato no admitido. Usa PNG, JPG, JPEG o WEBP.",
                    technical_detail="unsupported_import_format",
                )
        except ProviderConfigurationError as exc:
            self.app.toast(exc.user_message, kind="danger")
            return

        output_path = self._new_import_path(project_id, scene_id, source_suffix)

        def run_import(context):
            return _import_image(
                source_path=source_path,
                output_path=output_path,
                context=context,
            )

        try:
            job_id = self.app.job_manager.submit("import_image", run_import)
        except Exception:
            self.app.toast("No se pudo iniciar la importación.", kind="danger")
            self._remove_unassociated_output(output_path, previous_image)
            return

        self._scene_states[scene_id] = "running"
        self._import_jobs_by_scene[scene_id] = job_id
        self._import_scene_for_job[job_id] = scene_id
        self._import_project_for_job[job_id] = project_id
        self._import_output_for_job[job_id] = output_path
        self._import_previous_for_job[job_id] = previous_image
        # `previous_audio` no se usa: no se toca `scene.audio_path`.
        self._refresh_scene_widgets(scene_id)
        self._schedule_poll()

    # ------------------------------------------------------------------
    # Audio Mock por escena
    # ------------------------------------------------------------------

    def generate_scene_audio(self, scene_id: str) -> None:
        if self.project is None or not self.project.id:
            self.app.toast("No se encontrÃ³ el proyecto.", kind="danger")
            return
        if scene_id in self._audio_jobs_by_scene:
            self.app.toast("Esa escena ya tiene un audio en generaciÃ³n.", kind="warning")
            return

        project = self.app.store.get_project(self.project.id)
        scene = self._scene_by_id(project, scene_id) if project is not None else None
        if project is None or scene is None:
            self.app.toast("No se encontrÃ³ la escena.", kind="danger")
            return
        if not scene.narration.strip():
            self._audio_states[scene_id] = "failed"
            self._refresh_audio_widgets(scene_id)
            self.app.toast("El texto narrativo de la escena no puede estar vacÃ­o.", kind="warning")
            return

        try:
            provider = self.app.provider_registry.get(ProviderKind.VOICE, "mock")
        except ProviderError as exc:
            self.app.toast(exc.user_message, kind="danger")
            self._audio_states[scene_id] = "failed"
            self._refresh_audio_widgets(scene_id)
            return

        project_id = project.id
        previous_audio = scene.audio_path
        scene_snapshot = deepcopy(scene)
        output_path = self._new_audio_path(project_id, scene_id)
        voice_id = project.voice_id.strip() or "mock-narrator"

        def run_audio(context):
            return provider.synthesize(scene_snapshot.narration, voice_id, output_path, context=context)

        try:
            job_id = self.app.job_manager.submit("generate_voice", run_audio)
        except Exception:
            self._audio_states[scene_id] = "failed"
            self._refresh_audio_widgets(scene_id)
            self.app.toast("No se pudo iniciar la generaciÃ³n de audio.", kind="danger")
            return

        self._audio_jobs_by_scene[scene_id] = job_id
        self._audio_scene_for_job[job_id] = scene_id
        self._audio_project_for_job[job_id] = project_id
        self._audio_output_for_job[job_id] = output_path
        self._audio_previous_for_job[job_id] = previous_audio
        self._audio_states[scene_id] = "pending"
        self._refresh_audio_widgets(scene_id)
        self._schedule_poll()

    def cancel_audio(self, scene_id: str) -> None:
        job_id = self._audio_jobs_by_scene.get(scene_id)
        if job_id is None:
            return
        try:
            self.app.job_manager.cancel(job_id)
        except (JobStateError, JobNotFoundError) as exc:
            self.app.toast(str(exc), kind="warning")
            return
        self._audio_states[scene_id] = "cancelling"
        self._refresh_audio_widgets(scene_id)

    def generate_scene_subtitles(self, scene_id: str) -> None:
        if self.project is None or not self.project.id:
            self.app.toast("No se encontrÃ³ el proyecto.", kind="danger")
            return
        if scene_id in self._subtitle_jobs_by_scene:
            self.app.toast("Esa escena ya tiene subtítulos en generaciÃ³n.", kind="warning")
            return

        project = self.app.store.get_project(self.project.id)
        scene = self._scene_by_id(project, scene_id) if project is not None else None
        if project is None or scene is None:
            self.app.toast("No se encontrÃ³ la escena.", kind="danger")
            return
        if not scene.narration.strip():
            self._subtitle_states[scene_id] = "failed"
            self._refresh_subtitle_widgets(scene_id)
            self.app.toast("El texto narrativo de la escena no puede estar vacÃ­o.", kind="warning")
            return

        project_id = project.id
        previous_subtitles = scene.subtitles or ""
        scene_snapshot = deepcopy(scene)

        def run_subtitles(context):
            from relataia.core.subtitles import SubtitleGenerator
            generator = SubtitleGenerator()
            return generator.generate(scene_snapshot, project_id)

        self._subtitle_states[scene_id] = "pending"
        self._refresh_subtitle_widgets(scene_id)
        try:
            job_id = self.app.job_manager.submit("generate_subtitles", run_subtitles)
        except Exception:
            self._subtitle_states[scene_id] = "failed"
            self._refresh_subtitle_widgets(scene_id)
            self.app.toast("No se pudo iniciar la generaciÃ³n de subtítulos.", kind="danger")
            return

        self._subtitle_jobs_by_scene[scene_id] = job_id
        self._subtitle_scene_for_job[job_id] = scene_id
        self._subtitle_project_for_job[job_id] = project_id
        self._subtitle_previous_for_job[job_id] = previous_subtitles
        self._schedule_poll()

    def cancel_subtitles(self, scene_id: str) -> None:
        job_id = self._subtitle_jobs_by_scene.get(scene_id)
        if job_id is None:
            return
        try:
            self.app.job_manager.cancel(job_id)
        except (JobStateError, JobNotFoundError) as exc:
            self.app.toast(str(exc), kind="warning")
            return
        self._subtitle_states[scene_id] = "cancelling"
        self._refresh_subtitle_widgets(scene_id)

    def play_scene_audio(self, scene_id: str) -> None:
        scene = self._scene_by_id(self.project, scene_id)
        if scene is None or not self._is_valid_audio_for_scene(scene):
            self.app.toast("No hay un archivo WAV vÃ¡lido para reproducir.", kind="warning")
            self._refresh_audio_widgets(scene_id)
            return
        audio_path = self._audio_file(scene)
        try:
            self.stop_audio()
            winsound.PlaySound(
                str(audio_path),
                winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
            )
            self._playing_scene_id = scene_id
        except (OSError, RuntimeError):
            self.stop_audio()
            self.app.toast("No se pudo reproducir el audio.", kind="danger")
            return
        self.app.toast("Reproduciendo audio Mock.", kind="info")

    def stop_audio(self) -> None:
        try:
            winsound.PlaySound(None, winsound.SND_PURGE)
        except (OSError, RuntimeError):
            pass
        self._playing_scene_id = None

    # ------------------------------------------------------------------
    # Consumo seguro de eventos en el hilo principal
    # ------------------------------------------------------------------

    def _schedule_poll(self) -> None:
        if self._poll_scheduled:
            return
        if not self._jobs_by_scene and not self._audio_jobs_by_scene and not self._import_jobs_by_scene:
            return
        self._poll_scheduled = True
        self._poll_after_id = self.after(80, self._poll_jobs)

    def _poll_jobs(self) -> None:
        self._poll_after_id = None
        self._poll_scheduled = False
        if getattr(self.app, "_closing", False):
            return
        if not self._widget_exists():
            return

        for job_id in list(self._scene_for_job.keys()):
            if not self._jobs_by_scene.get(self._scene_for_job[job_id]) == job_id:
                continue
            for event in self.app.job_manager.poll_events_for(job_id):
                self._apply_job_event(event)

        for job_id in list(self._import_scene_for_job.keys()):
            if self._import_jobs_by_scene.get(self._import_scene_for_job[job_id]) != job_id:
                continue
            for event in self.app.job_manager.poll_events_for(job_id):
                self._apply_import_event(event)

        for job_id in list(self._audio_scene_for_job.keys()):
            if self._audio_jobs_by_scene.get(self._audio_scene_for_job[job_id]) != job_id:
                continue
            for event in self.app.job_manager.poll_events_for(job_id):
                self._apply_audio_event(event)

        if self._jobs_by_scene or self._audio_jobs_by_scene or self._import_jobs_by_scene:
            self._schedule_poll()

    def on_close(self) -> None:
        self._cancel_poll()
        self.stop_audio()

    def _cancel_poll(self) -> None:
        if self._poll_after_id is not None:
            try:
                self.after_cancel(self._poll_after_id)
            except Exception:
                pass
        self._poll_after_id = None
        self._poll_scheduled = False

    def _apply_job_event(self, event: JobEvent) -> None:
        job_id = event.job_id
        scene_id = self._scene_for_job.get(job_id)
        if scene_id is None:
            return

        if event.type == JobEventType.STARTED:
            self._scene_states[scene_id] = "running"
            self._refresh_scene_widgets(scene_id)
            return
        if event.type == JobEventType.PROGRESS:
            self._scene_states[scene_id] = "running"
            widgets = self.scene_widgets.get(scene_id)
            status = widgets.get("status") if widgets else None
            if isinstance(status, ctk.CTkLabel):
                status.configure(text=f"Generandoâ€¦ {int(event.progress * 100)}%")
            return
        if event.type == JobEventType.CANCELLATION_REQUESTED:
            self._scene_states[scene_id] = "cancelling"
            self._refresh_scene_widgets(scene_id)
            return
        if event.type == JobEventType.SUCCEEDED:
            self._complete_generation(job_id)
            return
        if event.type == JobEventType.FAILED:
            self._fail_generation(job_id, event.error)
            return
        if event.type == JobEventType.CANCELLED:
            self._cancel_generation(job_id)
            return

    def _apply_import_event(self, event: JobEvent) -> None:
        job_id = event.job_id
        scene_id = self._import_scene_for_job.get(job_id)
        if scene_id is None:
            return
        if event.type == JobEventType.STARTED or event.type == JobEventType.PROGRESS:
            self._scene_states[scene_id] = "running"
            self._refresh_scene_widgets(scene_id)
            return
        if event.type == JobEventType.CANCELLATION_REQUESTED:
            self._scene_states[scene_id] = "cancelling"
            self._refresh_scene_widgets(scene_id)
            return
        if event.type == JobEventType.SUCCEEDED:
            self._complete_import(job_id)
            return
        if event.type == JobEventType.FAILED:
            self._fail_import(job_id, event.error)
            return
        if event.type == JobEventType.CANCELLED:
            self._cancel_import_event(job_id)
            return

    def _complete_import(self, job_id: str) -> None:
        scene_id = self._import_scene_for_job.get(job_id)
        project_id = self._import_project_for_job.get(job_id)
        output_path = self._import_output_for_job.get(job_id)
        previous_image = self._import_previous_for_job.get(job_id)
        if scene_id is None or project_id is None or output_path is None:
            self._finish_import(job_id, scene_id, failed=True)
            return

        if not self._is_valid_image(output_path):
            self._remove_unassociated_output(output_path, previous_image)
            self.app.toast("La imagen importada no se pudo verificar. Se conserva la anterior.", kind="danger")
            self._finish_import(job_id, scene_id, failed=True)
            return

        project = self.app.store.get_project(project_id)
        scene = self._scene_by_id(project, scene_id) if project is not None else None
        if project is None or scene is None:
            self._remove_unassociated_output(output_path, previous_image)
            self.app.toast("No se pudo localizar el proyecto/escena. Se conserva la anterior.", kind="danger")
            self._finish_import(job_id, scene_id, failed=True)
            return

        old_value = scene.image_path
        scene.image_path = self._relative_resource_path(output_path)
        try:
            self.app.store.save_project(project)
        except (ProjectStoreError, OSError, ValueError) as exc:
            scene.image_path = old_value
            self._remove_unassociated_output(output_path, previous_image)
            self.app.toast(f"No se pudo guardar en SQLite: {type(exc).__name__}. Se conserva la anterior.", kind="danger")
            self._finish_import(job_id, scene_id, failed=True)
            return

        if self.project is not None and self.project.id == project_id:
            self.project = project
        self._scene_states[scene_id] = "image"
        self._finish_import(job_id, scene_id, failed=False)
        self.app.toast("Imagen importada y guardada.", kind="success")
        self._refresh_scene(scene_id)

    def _fail_import(self, job_id: str, message: str | None) -> None:
        scene_id = self._import_scene_for_job.get(job_id)
        output_path = self._import_output_for_job.get(job_id)
        previous_image = self._import_previous_for_job.get(job_id)
        if output_path is not None:
            self._remove_unassociated_output(output_path, previous_image)
        if scene_id is not None:
            self._scene_states[scene_id] = "failed"
        self.app.toast(message or "No se pudo importar la imagen. Se conserva la anterior.", kind="danger")
        self._finish_import(job_id, scene_id, failed=True)

    def _cancel_import_event(self, job_id: str) -> None:
        scene_id = self._import_scene_for_job.get(job_id)
        output_path = self._import_output_for_job.get(job_id)
        previous_image = self._import_previous_for_job.get(job_id)
        if output_path is not None:
            self._remove_unassociated_output(output_path, previous_image)
        if scene_id is not None:
            self._scene_states[scene_id] = "cancelled"
        self.app.toast("Importación cancelada. No se modificó la imagen anterior.", kind="info")
        self._finish_import(job_id, scene_id, failed=False)

    def _finish_import(self, job_id: str, scene_id: str | None, *, failed: bool) -> None:
        self._import_scene_for_job.pop(job_id, None)
        self._import_project_for_job.pop(job_id, None)
        self._import_output_for_job.pop(job_id, None)
        self._import_previous_for_job.pop(job_id, None)
        if scene_id is not None and self._import_jobs_by_scene.get(scene_id) == job_id:
            self._import_jobs_by_scene.pop(scene_id, None)
            if self._scene_states.get(scene_id) not in {"image", "cancelled"}:
                self._scene_states[scene_id] = "failed" if failed else self._scene_state(self._scene_by_id(self.project, scene_id))
            self._refresh_scene_widgets(scene_id)

    def _apply_audio_event(self, event: JobEvent) -> None:
        job_id = event.job_id
        scene_id = self._audio_scene_for_job.get(job_id)
        if scene_id is None:
            return
        if event.type == JobEventType.STARTED:
            self._audio_states[scene_id] = "running"
            self._refresh_audio_widgets(scene_id)
            return
        if event.type == JobEventType.PROGRESS:
            self._audio_states[scene_id] = "running"
            widgets = self.scene_widgets.get(scene_id)
            status = widgets.get("audio_status") if widgets else None
            if isinstance(status, ctk.CTkLabel):
                status.configure(text=f"Generando… {int(event.progress * 100)}%")
            return
        if event.type == JobEventType.CANCELLATION_REQUESTED:
            self._audio_states[scene_id] = "cancelling"
            self._refresh_audio_widgets(scene_id)
            return
        if event.type == JobEventType.SUCCEEDED:
            self._complete_audio(job_id)
            return
        if event.type == JobEventType.FAILED:
            self._fail_audio(job_id, event.error)
            return
        if event.type == JobEventType.CANCELLED:
            self._cancel_audio_event(job_id)
            return

    def _complete_generation(self, job_id: str) -> None:
        scene_id = self._scene_for_job.get(job_id)
        project_id = self._project_for_job.get(job_id)
        output_path = self._output_for_job.get(job_id)
        previous_image = self._previous_for_job.get(job_id)
        if scene_id is None or project_id is None or output_path is None:
            self._finish_job(job_id, scene_id, failed=True)
            return

        if not self._is_valid_image(output_path):
            self._remove_unassociated_output(output_path, previous_image)
            self.app.toast("La imagen generada no existe o no es vÃ¡lida. Se conserva la anterior.", kind="danger")
            self._finish_job(job_id, scene_id, failed=True)
            return

        project = self.app.store.get_project(project_id)
        scene = self._scene_by_id(project, scene_id) if project is not None else None
        if project is None or scene is None:
            self._remove_unassociated_output(output_path, previous_image)
            self.app.toast("No se pudo localizar el proyecto/escena. Se conserva la imagen anterior.", kind="danger")
            self._finish_job(job_id, scene_id, failed=True)
            return

        old_value = scene.image_path
        scene.image_path = str(output_path.resolve())
        try:
            self.app.store.save_project(project)
        except (ProjectStoreError, OSError, ValueError) as exc:
            scene.image_path = old_value
            self._remove_unassociated_output(output_path, previous_image)
            self.app.toast(f"No se pudo guardar en SQLite: {type(exc).__name__}. Se conserva la anterior.", kind="danger")
            self._finish_job(job_id, scene_id, failed=True)
            return

        if self.project is not None and self.project.id == project_id:
            self.project = project
        self._scene_states[scene_id] = "image"
        self._finish_job(job_id, scene_id, failed=False)
        self.app.toast("Imagen Mock generada y guardada.", kind="success")
        self._refresh_scene(scene_id)

    def _fail_generation(self, job_id: str, message: str | None) -> None:
        scene_id = self._scene_for_job.get(job_id)
        output_path = self._output_for_job.get(job_id)
        previous_image = self._previous_for_job.get(job_id)
        if output_path is not None:
            self._remove_unassociated_output(output_path, previous_image)
        if scene_id is not None:
            self._scene_states[scene_id] = "failed"
        self.app.toast(message or "No se pudo generar la imagen. Se conserva la anterior.", kind="danger")
        self._finish_job(job_id, scene_id, failed=True)

    def _cancel_generation(self, job_id: str) -> None:
        scene_id = self._scene_for_job.get(job_id)
        output_path = self._output_for_job.get(job_id)
        previous_image = self._previous_for_job.get(job_id)
        if output_path is not None:
            self._remove_unassociated_output(output_path, previous_image)
        if scene_id is not None:
            self._scene_states[scene_id] = "cancelled"
        self.app.toast("GeneraciÃ³n cancelada. No se modificÃ³ la imagen anterior.", kind="info")
        self._finish_job(job_id, scene_id, failed=False)

    def _complete_audio(self, job_id: str) -> None:
        scene_id = self._audio_scene_for_job.get(job_id)
        project_id = self._audio_project_for_job.get(job_id)
        output_path = self._audio_output_for_job.get(job_id)
        previous_audio = self._audio_previous_for_job.get(job_id)
        if scene_id is None or project_id is None or output_path is None:
            self._finish_audio(job_id, scene_id, failed=True)
            return

        if not self._is_valid_audio(output_path):
            self._remove_unassociated_audio(output_path, previous_audio, project_id)
            self.app.toast("El WAV generado no existe o está dañado. Se conserva el audio anterior.", kind="danger")
            self._finish_audio(job_id, scene_id, failed=True)
            return

        project = self.app.store.get_project(project_id)
        scene = self._scene_by_id(project, scene_id) if project is not None else None
        if project is None or scene is None:
            self._remove_unassociated_audio(output_path, previous_audio, project_id)
            self.app.toast("No se pudo localizar el proyecto/escena. Se conserva el audio anterior.", kind="danger")
            self._finish_audio(job_id, scene_id, failed=True)
            return

        old_value = scene.audio_path
        scene.audio_path = self._relative_audio_path(output_path, project_id)
        try:
            self.app.store.save_project(project)
        except (ProjectStoreError, OSError, ValueError) as exc:
            scene.audio_path = old_value
            self._remove_unassociated_audio(output_path, previous_audio, project_id)
            self.app.toast(f"No se pudo guardar en SQLite: {type(exc).__name__}. Se conserva el audio anterior.", kind="danger")
            self._finish_audio(job_id, scene_id, failed=True)
            return

        if self.project is not None and self.project.id == project_id:
            self.project = project
        self._audio_states[scene_id] = "audio"
        self._finish_audio(job_id, scene_id, failed=False)
        self.app.toast("Audio Mock generado y guardado.", kind="success")
        self._refresh_audio_widgets(scene_id)

    def _fail_audio(self, job_id: str, message: str | None) -> None:
        scene_id = self._audio_scene_for_job.get(job_id)
        output_path = self._audio_output_for_job.get(job_id)
        previous_audio = self._audio_previous_for_job.get(job_id)
        project_id = self._audio_project_for_job.get(job_id, "")
        if output_path is not None:
            self._remove_unassociated_audio(output_path, previous_audio, project_id)
        if scene_id is not None:
            self._audio_states[scene_id] = "failed"
        self.app.toast(message or "No se pudo generar el audio. Se conserva el anterior.", kind="danger")
        self._finish_audio(job_id, scene_id, failed=True)

    def _cancel_audio_event(self, job_id: str) -> None:
        scene_id = self._audio_scene_for_job.get(job_id)
        output_path = self._audio_output_for_job.get(job_id)
        previous_audio = self._audio_previous_for_job.get(job_id)
        project_id = self._audio_project_for_job.get(job_id, "")
        if output_path is not None:
            self._remove_unassociated_audio(output_path, previous_audio, project_id)
        if scene_id is not None:
            self._audio_states[scene_id] = "cancelled"
        self.app.toast("Generación de audio cancelada. No se modificó el audio anterior.", kind="info")
        self._finish_audio(job_id, scene_id, failed=False)

    def _finish_audio(self, job_id: str, scene_id: str | None, *, failed: bool) -> None:
        self._audio_scene_for_job.pop(job_id, None)
        self._audio_project_for_job.pop(job_id, None)
        self._audio_output_for_job.pop(job_id, None)
        self._audio_previous_for_job.pop(job_id, None)
        if scene_id is not None and self._audio_jobs_by_scene.get(scene_id) == job_id:
            self._audio_jobs_by_scene.pop(scene_id, None)
            if self._audio_states.get(scene_id) not in {"audio", "cancelled"}:
                scene = self._scene_by_id(self.project, scene_id)
                self._audio_states[scene_id] = "failed" if failed else self._audio_state(scene)
            self._refresh_audio_widgets(scene_id)

    def _apply_subtitle_event(self, event: JobEvent) -> None:
        job_id = event.job_id
        scene_id = self._subtitle_scene_for_job.get(job_id)
        if scene_id is None:
            return
        if event.type == JobEventType.STARTED:
            self._subtitle_states[scene_id] = "running"
            self._refresh_subtitle_widgets(scene_id)
            return
        if event.type == JobEventType.PROGRESS:
            self._subtitle_states[scene_id] = "running"
            widgets = self.scene_widgets.get(scene_id)
            status = widgets.get("subtitle_status") if widgets else None
            if isinstance(status, ctk.CTkLabel):
                status.configure(text=f"Generando… {int(event.progress * 100)}%")
            return
        if event.type == JobEventType.CANCELLATION_REQUESTED:
            self._subtitle_states[scene_id] = "cancelling"
            self._refresh_subtitle_widgets(scene_id)
            return
        if event.type == JobEventType.SUCCEEDED:
            self._complete_subtitle(job_id)
            return
        if event.type == JobEventType.FAILED:
            self._fail_subtitle(job_id, event.error)
            return
        if event.type == JobEventType.CANCELLED:
            self._cancel_subtitle_event(job_id)
            return

    def _complete_subtitle(self, job_id: str) -> None:
        scene_id = self._subtitle_scene_for_job.get(job_id)
        project_id = self._subtitle_project_for_job.get(job_id)
        if scene_id is None or project_id is None:
            self._finish_subtitle(job_id, scene_id, failed=True)
            return

        project = self.app.store.get_project(project_id)
        scene = self._scene_by_id(project, scene_id) if project is not None else None
        if project is None or scene is None:
            self._finish_subtitle(job_id, scene_id, failed=True)
            return

        job_result = self.app.job_manager.get_job_or_none(job_id)
        if job_result is None or job_result.result is None:
            self._finish_subtitle(job_id, scene_id, failed=True)
            return

        subtitle_entries = job_result.result
        if not isinstance(subtitle_entries, list) or not subtitle_entries:
            self._finish_subtitle(job_id, scene_id, failed=True)
            return

        # Save subtitles to project store
        scene.subtitles = "\n".join(e.text for e in subtitle_entries)
        try:
            self.app.store.save_project(project)
        except (ProjectStoreError, OSError, ValueError) as exc:
            self.app.toast(f"No se pudo guardar en SQLite: {type(exc).__name__}.", kind="danger")
            self._finish_subtitle(job_id, scene_id, failed=True)
            return

        if self.project is not None and self.project.id == project_id:
            self.project = project
        self._subtitle_states[scene_id] = "subtitle"
        self._finish_subtitle(job_id, scene_id, failed=False)
        self.app.toast("Subtítulos generados y guardados.", kind="success")
        self._refresh_subtitle_widgets(scene_id)

    def _fail_subtitle(self, job_id: str, message: str | None) -> None:
        scene_id = self._subtitle_scene_for_job.get(job_id)
        if scene_id is not None:
            self._subtitle_states[scene_id] = "failed"
        self.app.toast(message or "No se pudo generar los subtítulos.", kind="danger")
        self._finish_subtitle(job_id, scene_id, failed=True)

    def _cancel_subtitle_event(self, job_id: str) -> None:
        scene_id = self._subtitle_scene_for_job.get(job_id)
        if scene_id is not None:
            self._subtitle_states[scene_id] = "cancelled"
        self.app.toast("Generación de subtítulos cancelada.", kind="info")
        self._finish_subtitle(job_id, scene_id, failed=False)

    def _finish_subtitle(self, job_id: str, scene_id: str | None, *, failed: bool) -> None:
        self._subtitle_scene_for_job.pop(job_id, None)
        self._subtitle_project_for_job.pop(job_id, None)
        self._subtitle_output_for_job.pop(job_id, None)
        self._subtitle_previous_for_job.pop(job_id, None)
        if scene_id is not None and self._subtitle_jobs_by_scene.get(scene_id) == job_id:
            self._subtitle_jobs_by_scene.pop(scene_id, None)
            if self._subtitle_states.get(scene_id) not in {"subtitle", "cancelled"}:
                scene = self._scene_by_id(self.project, scene_id)
                self._subtitle_states[scene_id] = "failed" if failed else self._subtitle_state(scene)
            self._refresh_subtitle_widgets(scene_id)

    def _remove_unassociated_audio(
        self,
        output_path: Path,
        previous_audio: str | None,
        project_id: str,
    ) -> None:
        try:
            if previous_audio:
                previous = self._audio_file_from_path(previous_audio, project_id)
                if output_path.resolve() == previous.resolve():
                    return
            if output_path.is_file():
                output_path.unlink(missing_ok=True)
        except OSError:
            pass

    def _finish_job(self, job_id: str, scene_id: str | None, *, failed: bool) -> None:
        self._scene_for_job.pop(job_id, None)
        self._project_for_job.pop(job_id, None)
        self._output_for_job.pop(job_id, None)
        self._previous_for_job.pop(job_id, None)
        if scene_id is not None and self._jobs_by_scene.get(scene_id) == job_id:
            self._jobs_by_scene.pop(scene_id, None)
            if self._scene_states.get(scene_id) not in {"image", "cancelled"}:
                self._scene_states[scene_id] = "failed" if failed else self._scene_state(self._scene_by_id(self.project, scene_id))
            self._refresh_scene_widgets(scene_id)

    def _remove_unassociated_output(self, output_path: Path, previous_image: str | None) -> None:
        try:
            if previous_image and output_path.resolve() == Path(previous_image).resolve():
                return
            if output_path.is_file():
                output_path.unlink(missing_ok=True)
        except OSError:
            pass

    def _refresh_scene(self, scene_id: str) -> None:
        if self.project is None:
            return
        scene = self._scene_by_id(self.project, scene_id)
        if scene is None:
            return
        widgets = self.scene_widgets.get(scene_id)
        if not widgets:
            return
        preview = widgets.get("preview")
        if isinstance(preview, ctk.CTkLabel):
            preview.configure(image=self._image_for_scene(scene, (132, 224)))
        button = widgets.get("button")
        if isinstance(button, ctk.CTkButton):
            button.configure(text="Regenerar imagen" if scene.image_path else "Generar imagen")
        subtitle_button = widgets.get("subtitle_button")
        if isinstance(subtitle_button, ctk.CTkButton):
            subtitle_button.configure(
                text="Regenerar subtítulos" if self._has_subtitle_text(scene) else "Generar subtítulos"
            )
        self._refresh_scene_widgets(scene_id)

    def _refresh_scene_widgets(self, scene_id: str) -> None:
        widgets = self.scene_widgets.get(scene_id)
        if not widgets or not self._widget_exists():
            return
        state = self._scene_states.get(scene_id, "empty")
        active = scene_id in self._jobs_by_scene or scene_id in self._import_jobs_by_scene
        status = widgets.get("status")
        if isinstance(status, ctk.CTkLabel):
            status.configure(text=self._status_text(scene_id, state))
        cancel = widgets.get("cancel")
        if isinstance(cancel, ctk.CTkButton):
            if active and state != "cancelling":
                cancel.grid()
                cancel.configure(state="normal")
            elif active and state == "cancelling":
                cancel.grid()
                cancel.configure(state="disabled")
            else:
                cancel.grid_remove()
        button = widgets.get("button")
        if isinstance(button, ctk.CTkButton):
            button.configure(state="disabled" if active else "normal")
        import_button = widgets.get("import_button")
        if isinstance(import_button, ctk.CTkButton):
            import_button.configure(state="disabled" if active else "normal")
        subtitle_button = widgets.get("subtitle_button")
        if isinstance(subtitle_button, ctk.CTkButton):
            subtitle_button.configure(state="disabled" if active else "normal")

    def _refresh_audio_widgets(self, scene_id: str) -> None:
        widgets = self.scene_widgets.get(scene_id)
        if not widgets or not self._widget_exists():
            return
        scene = self._scene_by_id(self.project, scene_id)
        state = self._audio_states.get(scene_id, self._audio_state(scene))
        active = scene_id in self._audio_jobs_by_scene
        status = widgets.get("audio_status")
        if isinstance(status, ctk.CTkLabel):
            status.configure(text=_AUDIO_STATES.get(state, state))
        button = widgets.get("audio_button")
        if isinstance(button, ctk.CTkButton):
            button.configure(
                state="disabled" if active else "normal",
                text="Regenerar audio" if self._is_valid_audio_for_scene(scene) else "Generar audio",
            )
        cancel = widgets.get("audio_cancel")
        if isinstance(cancel, ctk.CTkButton):
            if active and state != "cancelling":
                cancel.grid(); cancel.configure(state="normal")
            elif active and state == "cancelling":
                cancel.grid(); cancel.configure(state="disabled")
            else:
                cancel.grid_remove()
        play = widgets.get("audio_play")
        if isinstance(play, ctk.CTkButton):
            play.configure(state="normal" if self._is_valid_audio_for_scene(scene) else "disabled")

    def _refresh_subtitle_widgets(self, scene_id: str) -> None:
        widgets = self.scene_widgets.get(scene_id)
        if not widgets or not self._widget_exists():
            return
        scene = self._scene_by_id(self.project, scene_id)
        state = self._subtitle_states.get(scene_id, self._subtitle_state(scene))
        active = scene_id in self._subtitle_jobs_by_scene
        status = widgets.get("subtitle_status")
        if isinstance(status, ctk.CTkLabel):
            status.configure(text=_SUBTITLE_STATES.get(state, state))
        button = widgets.get("subtitle_button")
        if isinstance(button, ctk.CTkButton):
            button.configure(
                state="disabled" if active else "normal",
                text="Regenerar subtítulos" if self._has_subtitle_text(scene) else "Generar subtítulos",
            )
        cancel = widgets.get("subtitle_cancel")
        if isinstance(cancel, ctk.CTkButton):
            if active and state != "cancelling":
                cancel.grid(); cancel.configure(state="normal")
            elif active and state == "cancelling":
                cancel.grid(); cancel.configure(state="disabled")
            else:
                cancel.grid_remove()

    def _status_text(self, scene_id: str, state: str) -> str:
        if scene_id in self._jobs_by_scene and state not in {"running", "pending", "cancelling"}:
            state = "pending"
        return _SCENE_STATES.get(state, state)

    def _scene_state(self, scene: Scene | None) -> str:
        if scene is not None and scene.image_path and self._is_valid_image(self._image_file(scene)):
            return "image"
        return "empty"

    def _audio_state(self, scene: Scene | None) -> str:
        return "audio" if self._is_valid_audio_for_scene(scene) else "empty"

    def _subtitle_state(self, scene: Scene | None) -> str:
        if scene is not None and scene.subtitles and scene.subtitles.strip():
            return "subtitle"
        return "empty"

    def _has_subtitle_text(self, scene: Scene | None) -> bool:
        return scene is not None and bool(scene.subtitles and scene.subtitles.strip())

    def _image_file(self, scene: Scene) -> Path:
        if not scene.image_path:
            return Path("__missing__.png")
        path = Path(scene.image_path)
        if not path.is_absolute():
            path = Path(getattr(self.app, "base_dir", Path.cwd())) / path
        return path

    def _is_valid_audio_for_scene(self, scene: Scene | None) -> bool:
        return scene is not None and self._is_valid_audio(self._audio_file(scene))

    def _audio_file(self, scene: Scene) -> Path:
        base_dir = Path(getattr(self.app, "base_dir", Path.cwd()))
        return self._audio_file_from_path(scene.audio_path, self.project.id if self.project else "")

    def _audio_file_from_path(self, audio_path: str | None, project_id: str) -> Path:
        base_dir = Path(getattr(self.app, "base_dir", Path.cwd()))
        if not audio_path:
            return Path("__missing__.wav")
        path = Path(audio_path)
        if path.is_absolute():
            return path
        return (base_dir / path).resolve()

    def _scene_by_id(self, project: Project | None, scene_id: str) -> Scene | None:
        if project is None:
            return None
        return next((scene for scene in project.scenes if scene.id == scene_id), None)

    def _widget_exists(self) -> bool:
        try:
            return bool(self.winfo_exists())
        except Exception:
            return False

    # ------------------------------------------------------------------
    # Prompts persistentes
    # ------------------------------------------------------------------

    def sync_prompts(self) -> None:
        if self.project is None:
            return
        for scene in self.project.scenes:
            self._sync_single_prompt(scene.id, render=False)
        self.app.store.save_project(self.project)

    def _sync_single_prompt(self, scene_id: str, *, render: bool = True) -> None:
        if self.project is None:
            return
        scene = self._scene_by_id(self.project, scene_id)
        widget = self.prompt_widgets.get(scene_id)
        if scene is not None and widget is not None:
            scene.image_prompt = widget.get("1.0", "end").strip()
            self.app.store.save_project(self.project)
        if render:
            self._refresh_scene(scene_id)

    def approve(self) -> None:
        if self.project is None:
            return
        self.sync_prompts()
        self.project.status = "voz"
        self.app.store.save_project(self.project)
        self.app.show_screen("voice", project_id=self.project.id)

    # ------------------------------------------------------------------
    # Almacenamiento organizado y no destructivo
    # ------------------------------------------------------------------

    def _new_output_path(self, project_id: str, scene_id: str) -> Path:
        image_root = self._image_root()
        scene_dir = image_root / _safe_component(project_id, "project") / _safe_component(scene_id, "scene")
        scene_dir.mkdir(parents=True, exist_ok=True)
        return scene_dir / f"image_{uuid4().hex}.png"

    def _image_root(self) -> Path:
        base_dir = Path(getattr(self.app, "base_dir", Path.cwd()))
        return base_dir / "data" / "images"

    def _new_import_path(self, project_id: str, scene_id: str, suffix: str) -> Path:
        image_root = self._image_root()
        scene_dir = image_root / _safe_component(project_id, "project") / _safe_component(scene_id, "scene")
        scene_dir.mkdir(parents=True, exist_ok=True)
        extension = suffix.lower()
        return scene_dir / f"import_{uuid4().hex}{extension}"

    def _relative_resource_path(self, output_path: Path) -> str:
        base_dir = Path(getattr(self.app, "base_dir", Path.cwd())).resolve()
        try:
            return output_path.resolve().relative_to(base_dir).as_posix()
        except ValueError:
            return output_path.resolve().as_posix()

    def _new_audio_path(self, project_id: str, scene_id: str) -> Path:
        audio_root = self._audio_root()
        scene_dir = audio_root / _safe_component(project_id, "project") / _safe_component(scene_id, "scene")
        scene_dir.mkdir(parents=True, exist_ok=True)
        return scene_dir / f"audio_{uuid4().hex}.wav"

    def _audio_root(self) -> Path:
        base_dir = Path(getattr(self.app, "base_dir", Path.cwd()))
        return base_dir / "data" / "audio"

    def _relative_audio_path(self, output_path: Path, project_id: str) -> str:
        base_dir = Path(getattr(self.app, "base_dir", Path.cwd())).resolve()
        try:
            return output_path.resolve().relative_to(base_dir).as_posix()
        except ValueError:
            return output_path.resolve().as_posix()

    # ------------------------------------------------------------------
    # Carga segura con Pillow
    # ------------------------------------------------------------------

    def _image_for_scene(self, scene: Scene, size: tuple[int, int]) -> ctk.CTkImage:
        image = self._load_scene_image(scene, size)
        if image is None:
            image = self._placeholder_image(scene, size)
        return ctk.CTkImage(light_image=image, dark_image=image, size=size)

    def _load_scene_image(self, scene: Scene, size: tuple[int, int]) -> Image.Image | None:
        if not scene.image_path:
            return None
        path = self._image_file(scene)
        if not path.is_file():
            return None
        try:
            with Image.open(path) as source:
                normalized = ImageOps.exif_transpose(source).convert("RGB").copy()
            width, height = size
            normalized.thumbnail((width, height), Image.Resampling.LANCZOS)
            canvas = Image.new("RGB", size, "#101827")
            canvas.paste(normalized, ((width - normalized.width) // 2, (height - normalized.height) // 2))
            normalized.close()
            return canvas
        except (OSError, ValueError):
            return None

    def _placeholder_image(self, scene: Scene, size: tuple[int, int]) -> Image.Image:
        width, height = size
        image = Image.new("RGB", size, "#101827")
        draw = ImageDraw.Draw(image)
        for y in range(height):
            ratio = y / max(1, height - 1)
            draw.line([(0, y), (width, y)], fill=(8 + int(4 * ratio), 14 + int(12 * ratio), 28 + int(30 * ratio)))
        accent = (0, 229, 255)
        draw.rectangle((12, 12, width - 12, height - 12), outline=(34, 50, 74), width=1)
        draw.line((12, height - 42, width - 12, height - 42), fill=accent, width=1)
        draw.ellipse((width // 2 - 22, height // 2 - 30, width // 2 + 22, height // 2 + 14), outline=accent, width=2)
        draw.polygon([(width // 2 - 8, height // 2 - 8), (width // 2 + 12, height // 2 + 2), (width // 2 - 8, height // 2 + 12)], fill=accent)
        draw.text((14, height - 30), f"{scene.order:02d}", fill=(154, 169, 188))
        return image

    @staticmethod
    def _is_valid_image(path: Path) -> bool:
        try:
            if not path.is_file() or path.stat().st_size <= 0:
                return False
            with Image.open(path) as image:
                image.verify()
            with Image.open(path) as image:
                image.load()
            return True
        except (OSError, ValueError):
            return False

    @staticmethod
    def _is_valid_audio(path: Path) -> bool:
        try:
            if not path.is_file() or path.stat().st_size <= 44:
                return False
            with wave.open(str(path), "rb") as wav:
                if wav.getnframes() <= 0:
                    return False
                return bool(wav.readframes(min(1, wav.getnframes())))
        except (OSError, ValueError, wave.Error):
            return False


def _import_image(
    *,
    source_path: Path,
    output_path: Path,
    context,
) -> Path:
    """Copia/procesa una imagen propia sin modificar el original."""
    context.check_cancelled()

    source_path = source_path.resolve()
    output_path = output_path.resolve()
    if not source_path.is_file():
        raise ProviderConfigurationError("El archivo seleccionado no existe.", technical_detail="missing_source")
    if source_path.suffix.lower() not in SUPPORTED_IMPORT_EXTENSIONS:
        raise ProviderConfigurationError("Formato no admitido. Usa PNG, JPG, JPEG o WEBP.", technical_detail="unsupported_import_format")
    if source_path == output_path:
        raise ProviderConfigurationError("La copia interna no puede sobrescribir el archivo original.", technical_detail="source_equals_output")
    if output_path.exists():
        raise ProviderConfigurationError("La ruta de salida ya existe; no se sobrescribe.", technical_detail="output_exists")
    try:
        if source_path.stat().st_size > MAX_IMPORT_BYTES:
            raise ProviderConfigurationError("La imagen supera el tamaño máximo permitido.", technical_detail="source_too_large")
    except OSError as exc:
        raise ProviderConfigurationError("No se puede leer el archivo seleccionado.", technical_detail=type(exc).__name__) from None

    try:
        with Image.open(source_path) as source:
            source_format = source.format
            if source_format not in SUPPORTED_IMPORT_FORMATS:
                raise ProviderConfigurationError("Formato no admitido o imagen incompatible.", technical_detail="unsupported_image_format")
            if source.width <= 0 or source.height <= 0:
                raise ProviderConfigurationError("La imagen tiene dimensiones no válidas.", technical_detail="invalid_dimensions")
            if source.width > MAX_IMPORT_DIMENSION or source.height > MAX_IMPORT_DIMENSION:
                raise ProviderConfigurationError("La imagen supera las dimensiones máximas permitidas.", technical_detail="dimensions_too_large")
            if source.width * source.height > MAX_IMPORT_PIXELS:
                raise ProviderConfigurationError("La imagen supera el límite de píxeles permitido.", technical_detail="pixels_too_large")
            source.verify()
    except ProviderConfigurationError:
        raise
    except (OSError, ValueError, UnidentifiedImageError) as exc:
        raise ProviderConfigurationError("La imagen está dañada o no se puede leer.", technical_detail=type(exc).__name__) from None

    context.check_cancelled()
    try:
        with Image.open(source_path) as source:
            source.load()
            oriented = ImageOps.exif_transpose(source)
            mode = "RGB" if source_format == "JPEG" else ("RGBA" if source.mode in {"RGBA", "LA", "P"} else "RGB")
            converted = oriented.convert(mode)
    except (OSError, ValueError, UnidentifiedImageError) as exc:
        raise ProviderConfigurationError("No se pudo procesar la imagen.", technical_detail=type(exc).__name__) from None

    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ProviderConfigurationError("No se pudo crear el directorio de destino.", technical_detail=type(exc).__name__) from None
    temp_path: Path | None = None
    try:
        fd, temp_name = tempfile.mkstemp(prefix=f".{output_path.name}.", suffix=".tmp", dir=str(output_path.parent))
        os.close(fd)
        temp_path = Path(temp_name)

        image_format = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}[output_path.suffix.lower()]
        if image_format == "JPEG":
            converted.save(temp_path, format="JPEG", quality=95, subsampling=0, optimize=False)
        else:
            converted.save(temp_path, format=image_format, optimize=False)

        if not temp_path.is_file() or temp_path.stat().st_size <= 0:
            raise OSError("copia temporal vacía")
        context.check_cancelled()
        os.replace(temp_path, output_path)
        temp_path = None
        # Verificar resultado antes de devolver éxito.
        with Image.open(output_path) as saved:
            saved.verify()
        with Image.open(output_path) as saved:
            saved.load()
        context.check_cancelled()
        return output_path
    except (OSError, ValueError, UnidentifiedImageError, KeyError) as exc:
        raise ProviderConfigurationError("No se pudo guardar una copia interna completa.", technical_detail=type(exc).__name__) from None
    finally:
        converted.close()
        if oriented is not converted:
            try:
                oriented.close()
            except Exception:
                pass
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass


def _safe_component(value: str, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("._")
    cleaned = re.sub(r"_+", "_", cleaned)
    if not cleaned or cleaned in {".", ".."}:
        return fallback
    return cleaned
