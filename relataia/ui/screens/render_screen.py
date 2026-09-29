from __future__ import annotations

import re
from copy import deepcopy
from pathlib import Path

import customtkinter as ctk

from ...core.composition import (
    Composition,
    CompositionBuilder,
    CompositionValidator,
    VideoProfile,
)
from ...core.job_manager import (
    JobEvent,
    JobEventType,
    JobNotFoundError,
    JobStateError,
)
from ...core.models import Project
from ...providers import ProviderError, ProviderKind
from ..components import (
    Card,
    FieldLabel,
    GhostButton,
    HelperText,
    PrimaryButton,
    SecondaryButton,
    SectionTitle,
    StatusPill,
    font,
    title_font,
)
from .base import BaseScreen


class RenderScreen(BaseScreen):
    """Pantalla de montaje, subtítulos, música y exportación simulada."""

    def __init__(self, master: ctk.CTkBaseClass, app, **kwargs) -> None:
        super().__init__(master, app, **kwargs)
        self.project_id: str | None = None
        self.project: Project | None = None
        self.composition: Composition | None = None
        self._rendering = False
        self._job_id: str | None = None
        self._render_project_id: str | None = None
        self._render_output: str | None = None
        self._polling = False
        self.build()

    def build(self) -> None:
        root = ctk.CTkFrame(self, fg_color="transparent")
        root.grid(row=0, column=0, sticky="nsew", padx=24, pady=20)
        root.grid_columnconfigure(0, weight=1)
        root.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(root, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        header.grid_columnconfigure(0, weight=1)
        GhostButton(header, "Volver", image=self.app.icons.icon("chevron-left", 16), compound="left", command=lambda: self.app.show_screen("voice", project_id=self.project_id), width=100).grid(
            row=0, column=0, sticky="w"
        )
        self.title_label = ctk.CTkLabel(header, text="Montaje y exportación", font=title_font(20), text_color=self.theme.text, anchor="w")
        self.title_label.grid(row=1, column=0, sticky="w", pady=(8, 0))
        ctk.CTkLabel(header, text="Revisa preview, subtítulos, música y salida MP4.", font=font(12), text_color=self.theme.text_muted, anchor="w").grid(
            row=2, column=0, sticky="w", pady=(2, 0)
        )
        self.status_pill = StatusPill(header, "Listo", kind="accent", theme=self.theme)
        self.status_pill.grid(row=0, column=1, rowspan=3, sticky="e")

        main = ctk.CTkFrame(root, fg_color="transparent")
        main.grid(row=1, column=0, sticky="nsew")
        main.grid_columnconfigure(0, weight=3)
        main.grid_columnconfigure(1, weight=2)
        main.grid_rowconfigure(0, weight=1)

        # Preview
        preview_card = Card(main, theme=self.theme)
        preview_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        preview_card.grid_columnconfigure(0, weight=1)
        preview_card.grid_rowconfigure(1, weight=1)
        SectionTitle(preview_card, "Preview", "Simulación visual. No se renderiza video real en Fase 1.", theme=self.theme).grid(
            row=0, column=0, sticky="ew", padx=16, pady=(16, 10)
        )

        phone = Card(preview_card, fg_color=self.theme.surface_alt, border_color=self.theme.border_strong, theme=self.theme)
        phone.grid(row=1, column=0, sticky="nsew", padx=24, pady=(0, 12))
        phone.grid_columnconfigure(0, weight=1)
        phone.grid_rowconfigure(0, weight=1)
        inner = ctk.CTkFrame(phone, fg_color="#07111F", corner_radius=18, border_color="#00E5FF", border_width=1)
        inner.grid(row=0, column=0, sticky="nsew", padx=18, pady=18)
        inner.grid_columnconfigure(0, weight=1)
        inner.grid_rowconfigure(0, weight=1)
        ctk.CTkLabel(inner, text="", image=None).grid(row=0, column=0, sticky="nsew")

        self.preview_label = ctk.CTkLabel(
            inner,
            text="RelataIA\nPreview simulado",
            font=title_font(22),
            text_color=self.theme.accent,
            anchor="center",
            justify="center",
        )
        self.preview_label.grid(row=0, column=0, sticky="nsew", padx=24, pady=24)

        self.subtitle_label = ctk.CTkLabel(
            inner,
            text="Subtítulo animado de ejemplo",
            font=font(14, "bold"),
            text_color=self.theme.text,
            fg_color="#000000",
            corner_radius=8,
            anchor="center",
            justify="center",
            wraplength=320,
        )
        self.subtitle_label.grid(row=1, column=0, sticky="sew", padx=24, pady=(0, 24))

        # Progress + actions
        progress_area = ctk.CTkFrame(preview_card, fg_color="transparent")
        progress_area.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 16))
        progress_area.grid_columnconfigure(0, weight=1)
        self.progress = ctk.CTkProgressBar(progress_area, progress_color=self.theme.accent, fg_color=self.theme.surface_alt, height=10)
        self.progress.set(0)
        self.progress.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.progress_label = ctk.CTkLabel(progress_area, text="Sin iniciar", font=font(11), text_color=self.theme.text_muted, anchor="w")
        self.progress_label.grid(row=1, column=0, sticky="w")
        self.render_button = PrimaryButton(
            progress_area,
            "Simular montaje y exportar MP4",
            image=self.app.icons.accent("film", 17),
            compound="left",
            command=self.simulate_export,
            width=240,
        )
        self.render_button.grid(row=0, column=1, rowspan=2, sticky="e", padx=(14, 0))
        self.cancel_button = SecondaryButton(
            progress_area,
            "Cancelar",
            command=self.cancel_render,
            width=110,
            height=34,
        )
        self.cancel_button.grid(row=0, column=2, rowspan=2, sticky="e", padx=(8, 0))
        self.cancel_button.grid_remove()

        # Settings
        settings = Card(main, theme=self.theme)
        settings.grid(row=0, column=1, sticky="nsew")
        settings.grid_columnconfigure(0, weight=1)
        SectionTitle(settings, "Ajustes de salida", "Controles reales de UI; render FFmpeg en fase posterior.", theme=self.theme).grid(
            row=0, column=0, sticky="ew", padx=16, pady=(16, 10)
        )

        self.subtitles_check = ctk.CTkCheckBox(settings, text="Subtítulos animados", font=font(12), text_color=self.theme.text, fg_color=self.theme.accent, hover_color=self.theme.accent_hover, border_color=self.theme.border)
        self.subtitles_check.select() if self.app.settings.subtitles_enabled else self.subtitles_check.deselect()
        self.subtitles_check.grid(row=1, column=0, sticky="w", padx=16, pady=(4, 8))

        self.music_check = ctk.CTkCheckBox(settings, text="Música de fondo", font=font(12), text_color=self.theme.text, fg_color=self.theme.accent, hover_color=self.theme.accent_hover, border_color=self.theme.border)
        self.music_check.select() if self.app.settings.music_enabled else self.music_check.deselect()
        self.music_check.grid(row=2, column=0, sticky="w", padx=16, pady=(0, 8))

        FieldLabel(settings, "Volumen de música", theme=self.theme).grid(row=3, column=0, sticky="w", padx=16, pady=(4, 4))
        self.music_value = ctk.CTkLabel(settings, text=f"{int(self.app.settings.music_volume * 100)}%", font=font(11), text_color=self.theme.accent, anchor="e")
        self.music_value.grid(row=3, column=0, sticky="e", padx=16)
        self.music_slider = ctk.CTkSlider(settings, from_=0, to=100, number_of_steps=20, progress_color=self.theme.accent, button_color=self.theme.accent, command=self._on_music_change)
        self.music_slider.set(int(self.app.settings.music_volume * 100))
        self.music_slider.grid(row=4, column=0, sticky="ew", padx=16, pady=(0, 12))

        FieldLabel(settings, "Transición", theme=self.theme).grid(row=5, column=0, sticky="w", padx=16, pady=(4, 4))
        self.transition_menu = ctk.CTkOptionMenu(
            settings,
            values=["Fundido", "Corte", "Deslizar", "Zoom", "Desenfoque"],
            font=font(12),
            fg_color=self.theme.surface_alt,
            button_color=self.theme.accent_soft,
            button_hover_color=self.theme.accent,
            text_color=self.theme.text,
            dropdown_fg_color=self.theme.surface_alt,
            dropdown_text_color=self.theme.text,
            dropdown_hover_color=self.theme.panel_hover,
            height=34,
        )
        self.transition_menu.set("Fundido")
        self.transition_menu.grid(row=6, column=0, sticky="ew", padx=16, pady=(0, 12))

        FieldLabel(settings, "Archivo de salida", theme=self.theme).grid(row=7, column=0, sticky="w", padx=16, pady=(4, 4))
        self.output_entry = ctk.CTkEntry(
            settings,
            font=font(12),
            fg_color=self.theme.surface_alt,
            border_color=self.theme.border,
            text_color=self.theme.text,
            height=36,
        )
        self.output_entry.grid(row=8, column=0, sticky="ew", padx=16, pady=(0, 8))
        SecondaryButton(settings, "Carpeta", image=self.app.icons.icon("folder", 14), compound="left", command=lambda: self.app.toast("Selección de carpeta disponible en fase posterior."), width=100, height=30).grid(row=8, column=0, sticky="e", padx=16, pady=(0, 8))

        # Composición
        composition_card = Card(settings, theme=self.theme)
        composition_card.grid(row=9, column=0, sticky="ew", padx=16, pady=(14, 14))
        composition_card.grid_columnconfigure(0, weight=1)
        SectionTitle(composition_card, "Composición del vídeo", "Resumen de la composición a renderizar.", theme=self.theme).grid(
            row=0, column=0, sticky="ew", padx=16, pady=(16, 10)
        )
        self.composition_status = ctk.CTkLabel(
            composition_card, text="Sin composición", font=font(11), text_color=self.theme.text_muted, anchor="w"
        )
        self.composition_status.grid(row=1, column=0, sticky="w", padx=16, pady=(0, 4))
        self.composition_details = ctk.CTkLabel(
            composition_card, text="", font=font(11), text_color=self.theme.text_subtle, anchor="w", justify="left"
        )
        self.composition_details.grid(row=2, column=0, sticky="w", padx=16, pady=(0, 10))
        self.composition_errors = ctk.CTkLabel(
            composition_card, text="", font=font(11), text_color=self.theme.danger, anchor="w", justify="left"
        )
        self.composition_errors.grid(row=3, column=0, sticky="w", padx=16, pady=(0, 10))

        HelperText(settings, "Fase 3A no crea el MP4. La composición valida los recursos y la interfaz.", theme=self.theme).grid(
            row=10, column=0, sticky="w", padx=16, pady=(4, 14)
        )

    def on_show(self, *, project_id: str | None = None, **kwargs) -> None:
        if project_id:
            self.project_id = project_id
        self.load_project()
        if self._job_id is not None and not self._polling:
            self._schedule_poll()
        if self.composition is None and self.project is not None:
            self._build_composition()

    def load_project(self) -> None:
        if not self.project_id:
            return
        project = self.app.store.get_project(self.project_id)
        if project is None:
            self.app.toast("No se encontró el proyecto.", kind="danger")
            self.app.show_screen("dashboard")
            return
        self.project = project
        self.title_label.configure(text=f"Montaje · {project.name}")
        self.status_pill.configure(text=f"  {len(project.scenes)} escenas  ")
        output = Path(self.app.settings.output_dir) / f"{_safe_filename(project.name)}.mp4"
        self.output_entry.delete(0, "end")
        self.output_entry.insert(0, str(output))
        self.preview_label.configure(text=project.name)
        self._update_subtitle_preview()

    def _build_composition(self) -> None:
        if self.project is None or not self.project.id:
            return

        def run_build(context):
            builder = CompositionBuilder()
            return builder.build(self.project)

        self.composition_status.configure(text="Construyendo composición…")
        self.composition_details.configure(text="")
        self.composition_errors.configure(text="")

        try:
            self._composition_job_id = self.app.job_manager.submit("build_composition", run_build)
        except Exception:
            self.composition_status.configure(text="Error al iniciar composición")
            self.composition_errors.configure(text="No se pudo iniciar la construcción de la composición.")
            return

        self._schedule_poll()

    def _apply_composition_event(self, event: JobEvent) -> bool:
        if event.type == JobEventType.STARTED:
            self.composition_status.configure(text="Construyendo composición…")
            return False
        if event.type == JobEventType.PROGRESS:
            if event.message:
                self.composition_status.configure(text=event.message)
            return False
        if event.type == JobEventType.SUCCEEDED:
            self.composition = event.result
            self._display_composition(self.composition)
            return True
        if event.type == JobEventType.FAILED:
            self.composition_status.configure(text="Error")
            self.composition_errors.configure(text=event.error or "Error al construir la composición.")
            return True
        if event.type == JobEventType.CANCELLED:
            self.composition_status.configure(text="Cancelado")
            return True
        return False

    def _display_composition(self, composition: Composition) -> None:
        self.composition_status.configure(text="Composición lista")
        details = (
            f"Escenas: {composition.scene_count}  "
            f"Duración: {composition.total_duration_seconds:.1f}s  "
            f"Resolución: {composition.profile.width}x{composition.profile.height}  "
            f"Formato: {composition.profile.aspect_ratio}  "
            f"FPS: {composition.profile.fps}"
        )
        self.composition_details.configure(text=details)

        errors = CompositionValidator().validate(composition)
        if errors:
            self.composition_errors.configure(text="; ".join(errors[:3]))
            self.status_pill.configure(text="  Errores  ")
        else:
            self.composition_errors.configure(text="")
            self.status_pill.configure(text="  Listo  ")

    def simulate_export(self) -> None:
        if self._rendering or self._job_id is not None:
            return
        if self.project is None:
            return
        if not self.project.scenes:
            self.app.toast("No hay escenas para montar.", kind="warning")
            return

        output_text = self.output_entry.get().strip()
        if not output_text:
            self.app.toast("Indica un archivo de salida.", kind="warning")
            return

        # Validar composición antes de renderizar
        if self.composition is None:
            self.app.toast("La composición aún no está lista.", kind="warning")
            return

        errors = CompositionValidator().validate(self.composition)
        if errors:
            self.composition_errors.configure(text="; ".join(errors[:3]))
            self.status_pill.configure(text="  Errores  ")
            self.app.toast("Hay errores en la composición. Revisa los recursos.", kind="danger")
            return

        try:
            provider = self.app.provider_registry.get_default(ProviderKind.VIDEO)
        except ProviderError as exc:
            self.app.toast(exc.user_message, kind="danger")
            return

        project_snapshot = deepcopy(self.project)
        project_id = self.project.id
        output_path = Path(output_text)

        def run_render(context):
            return provider.render(project_snapshot, output_path, context=context)

        self._set_render_state(True)
        self.progress.set(0)
        self.progress_label.configure(text="En cola…")
        self.status_pill.configure(text="  Renderizando  ")
        self.app.toast("Simulación de montaje enviada a segundo plano.", kind="info")

        try:
            self._job_id = self.app.job_manager.submit("render", run_render)
        except Exception:
            self._set_render_state(False)
            self.progress_label.configure(text="No se pudo iniciar")
            self.app.toast("No se pudo iniciar el trabajo de montaje.", kind="danger")
            return

        self._render_project_id = project_id
        self._render_output = output_text
        self._schedule_poll()

    def cancel_render(self) -> None:
        if self._job_id is None:
            return
        try:
            self.app.job_manager.cancel(self._job_id)
        except (JobStateError, JobNotFoundError) as exc:
            self.app.toast(str(exc), kind="warning")
            return
        self.status_pill.configure(text="  Cancelando  ")
        self.cancel_button.configure(state="disabled")

    def _schedule_poll(self) -> None:
        if self._polling:
            return
        self._polling = True
        self.after(80, self._poll_jobs)

    def _poll_jobs(self) -> None:
        self._polling = False
        any_active = False

        # Poll render job
        render_job_id = self._job_id
        if render_job_id is not None:
            any_active = True
            terminal = False
            for event in self.app.job_manager.poll_events_for(render_job_id):
                terminal = self._apply_render_event(event) or terminal

            if terminal:
                self._job_id = None
                self._render_project_id = None
                self._render_output = None
                self._set_render_state(False)
            else:
                snapshot = self.app.job_manager.get_job_or_none(render_job_id)
                if snapshot is None or snapshot.state.value in {"succeeded", "failed", "cancelled"}:
                    self._job_id = None
                    self._render_project_id = None
                    self._render_output = None
                    self._set_render_state(False)
                else:
                    any_active = True

        # Poll composition job
        comp_job_id = self._composition_job_id
        if comp_job_id is not None:
            any_active = True
            comp_terminal = False
            for event in self.app.job_manager.poll_events_for(comp_job_id):
                comp_terminal = self._apply_composition_event(event) or comp_terminal

            if comp_terminal:
                self._composition_job_id = None
            else:
                comp_snapshot = self.app.job_manager.get_job_or_none(comp_job_id)
                if comp_snapshot is None or comp_snapshot.state.value in {"succeeded", "failed", "cancelled"}:
                    self._composition_job_id = None
                else:
                    any_active = True

        if any_active and not getattr(self.app, "_closing", False):
            self._schedule_poll()

    def _apply_render_event(self, event: JobEvent) -> bool:
        if event.type == JobEventType.PROGRESS:
            self.progress.set(event.progress)
            if event.message:
                self.progress_label.configure(text=event.message)
            return False
        if event.type == JobEventType.STARTED:
            self.status_pill.configure(text="  Renderizando  ")
            self.progress_label.configure(text=event.message or "Ejecutando…")
            return False
        if event.type == JobEventType.CANCELLATION_REQUESTED:
            self.status_pill.configure(text="  Cancelando  ")
            self.cancel_button.configure(state="disabled")
            return False
        if event.type == JobEventType.SUCCEEDED:
            self._complete_render(event)
            return True
        if event.type == JobEventType.FAILED:
            self._fail_render(event)
            return True
        if event.type == JobEventType.CANCELLED:
            self.progress_label.configure(text="Cancelado")
            self.status_pill.configure(text="  Cancelado  ")
            self.app.toast("Montaje cancelado.", kind="info")
            return True
        return False

    def _complete_render(self, event: JobEvent) -> None:
        self.progress.set(1.0)
        self.progress_label.configure(text="Listo · simulación completa")
        self.status_pill.configure(text="  Simulado  ")
        project_id = self._render_project_id
        output_text = (
            str(event.result)
            if event.result is not None
            else self._render_output or self.output_entry.get().strip()
        )
        if project_id is not None:
            project = self.app.store.get_project(project_id)
            if project is not None:
                project.status = "simulado"
                project.output_path = output_text
                self.app.store.save_project(project)
                if self.project is not None and self.project.id == project_id:
                    self.project = project
        self.app.toast("Simulación completa. No se creó un MP4 real.", kind="success")

    def _fail_render(self, event: JobEvent) -> None:
        self.progress_label.configure(text=event.error or "Error")
        self.status_pill.configure(text="  Error  ")
        self.app.toast(
            event.error or "No se pudo completar el montaje simulado.",
            kind="danger",
        )

    def _set_render_state(self, running: bool) -> None:
        self._rendering = running
        if running:
            self.render_button.configure(state="disabled", text="Simulando…")
            self.cancel_button.configure(state="normal")
            self.cancel_button.grid()
        else:
            self.render_button.configure(
                state="normal",
                text="Simular montaje y exportar MP4",
            )
            self.cancel_button.grid_remove()

    def _update_subtitle_preview(self) -> None:
        if self.project is None or not self.project.scenes:
            text = "Subtítulo animado de ejemplo"
        else:
            scene = self.project.scenes[0]
            text = scene.subtitles or scene.narration
        enabled = bool(self.subtitles_check.get())
        self.subtitle_label.configure(text=text if enabled else "")

    def _on_music_change(self, value: float) -> None:
        self.music_value.configure(text=f"{int(value)}%")


def _safe_filename(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9áéíóúñü_-]+", "_", value)
    value = re.sub(r"_+", "_", value).strip("_")
    return value or "relataia_video"
