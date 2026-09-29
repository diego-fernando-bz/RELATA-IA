from __future__ import annotations

from copy import deepcopy

import customtkinter as ctk

from ...core.job_manager import (
    JobEvent,
    JobEventType,
    JobNotFoundError,
    JobStateError,
)
from ...core.models import Project, Scene, new_id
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


class ScriptScreen(BaseScreen):
    """Editor de guion simulado o generado con Gemini."""

    def __init__(self, master: ctk.CTkBaseClass, app, **kwargs) -> None:
        super().__init__(master, app, **kwargs)
        self.project_id: str | None = None
        self.project: Project | None = None
        self.scene_widgets: list[dict[str, object]] = []
        self._job_id: str | None = None
        self._job_project_id: str | None = None
        self._job_provider_id: str | None = None
        self._polling = False
        self.build()

    def build(self) -> None:
        root = ctk.CTkFrame(self, fg_color="transparent")
        root.grid(row=0, column=0, sticky="nsew", padx=24, pady=20)
        root.grid_columnconfigure(0, weight=1)
        root.grid_rowconfigure(2, weight=1)

        # Header
        header = ctk.CTkFrame(root, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        header.grid_columnconfigure(0, weight=1)
        GhostButton(header, "Volver", image=self.app.icons.icon("chevron-left", 16), compound="left", command=lambda: self.app.show_screen("dashboard"), width=100).grid(
            row=0, column=0, sticky="w"
        )
        self.title_label = ctk.CTkLabel(header, text="Guion", font=title_font(20), text_color=self.theme.text, anchor="w")
        self.title_label.grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.subtitle_label = ctk.CTkLabel(
            header,
            text="Genera, revisa y edita escenas. Puedes usar simulación, Gemini o Groq.",
            font=font(12),
            text_color=self.theme.text_muted,
            anchor="w",
        )
        self.subtitle_label.grid(row=2, column=0, sticky="w", pady=(2, 0))

        actions = ctk.CTkFrame(header, fg_color="transparent")
        actions.grid(row=0, column=1, rowspan=3, sticky="e")
        self.generate_button = SecondaryButton(
            actions,
            "Generar guion IA",
            image=self.app.icons.icon("sparkle", 17),
            compound="left",
            command=self.generate_simulated_script,
            width=160,
        )
        self.generate_button.grid(row=0, column=0, padx=(0, 8))
        SecondaryButton(
            actions,
            "Añadir escena",
            image=self.app.icons.icon("plus", 17),
            compound="left",
            command=self.add_scene,
            width=140,
        ).grid(row=0, column=1, padx=(0, 8))
        PrimaryButton(
            actions,
            "Aprobar y continuar",
            image=self.app.icons.accent("chevron-right", 17),
            compound="right",
            command=self.approve,
            width=180,
        ).grid(row=0, column=2)

        # Toolbar
        toolbar = Card(root, theme=self.theme)
        toolbar.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        toolbar.grid_columnconfigure(1, weight=1)
        self.provider_pill = StatusPill(toolbar, self._provider_label(), kind="accent", theme=self.theme)
        self.provider_pill.grid(row=0, column=0, sticky="w", padx=12, pady=10)
        self.stats_label = ctk.CTkLabel(toolbar, text="", font=font(12), text_color=self.theme.text_muted, anchor="w")
        self.stats_label.grid(row=0, column=1, sticky="w", padx=8, pady=10)
        self.format_label = ctk.CTkLabel(toolbar, text="", font=font(12), text_color=self.theme.text_subtle, anchor="e")
        self.format_label.grid(row=0, column=2, sticky="e", padx=12, pady=10)

        # Scenes
        self.scenes_frame = ctk.CTkScrollableFrame(root, fg_color="transparent", corner_radius=0)
        self.scenes_frame.grid(row=2, column=0, sticky="nsew")
        self.scenes_frame.grid_columnconfigure(0, weight=1)

        # Footer
        footer = ctk.CTkFrame(root, fg_color="transparent")
        footer.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        footer.grid_columnconfigure(0, weight=1)
        HelperText(footer, "Consejo: mantén frases cortas para mejorar subtítulos animados. En fases futuras se validará duración real con FFmpeg.", theme=self.theme).grid(
            row=0, column=0, sticky="w"
        )

    def on_show(self, *, project_id: str | None = None, generate_demo: bool = False, **kwargs) -> None:
        if project_id:
            self.project_id = project_id
        self.load_project()
        self._refresh_provider_label()
        if self._job_id is not None and not self._polling:
            self._schedule_poll()
        if generate_demo:
            self.generate_simulated_script()

    def load_project(self) -> None:
        if not self.project_id:
            return
        project = self.app.store.get_project(self.project_id)
        if project is None:
            self.app.toast("No se encontró el proyecto.", kind="danger")
            self.app.show_screen("dashboard")
            return
        self.project = project
        self.title_label.configure(text=f"Guion · {project.name}")
        self.format_label.configure(text=f"{project.aspect_ratio} · {project.language} · {project.style}")
        self.render_scenes()

    def generate_simulated_script(self) -> None:
        if self._job_id is not None:
            self._cancel_generation()
            return
        if self.project is None:
            return
        self.sync_scenes()
        provider_id = self._selected_provider_id()
        try:
            provider = self.app.provider_registry.get(ProviderKind.SCRIPT, provider_id)
        except ProviderError as exc:
            self.app.toast(exc.user_message, kind="danger")
            return

        project_snapshot = deepcopy(self.project)
        project_id = self.project.id

        def run_generation(context):
            return provider.generate_script(project_snapshot, context=context)

        self._set_generation_state(True)
        self.provider_pill.configure(text="  Generando  ")
        self.stats_label.configure(text="Generando guion… 0%")
        try:
            self._job_id = self.app.job_manager.submit(
                "generate_script", run_generation
            )
        except Exception:
            self._set_generation_state(False)
            self._refresh_provider_label()
            self._update_stats()
            self.app.toast("No se pudo iniciar la generación del guion.", kind="danger")
            return

        self._job_project_id = project_id
        self._job_provider_id = provider_id
        self.app.toast("Generación de guion en segundo plano.", kind="info")
        self._schedule_poll()

    def _cancel_generation(self) -> None:
        if self._job_id is None:
            return
        try:
            self.app.job_manager.cancel(self._job_id)
        except (JobStateError, JobNotFoundError) as exc:
            self.app.toast(str(exc), kind="warning")
            return
        self.provider_pill.configure(text="  Cancelando  ")

    def _schedule_poll(self) -> None:
        if self._polling:
            return
        self._polling = True
        self.after(80, self._poll_generation_job)

    def _poll_generation_job(self) -> None:
        self._polling = False
        job_id = self._job_id
        if job_id is None:
            return

        terminal = False
        for event in self.app.job_manager.poll_events_for(job_id):
            terminal = self._apply_generation_event(event) or terminal

        if terminal:
            self._job_id = None
            self._job_project_id = None
            self._job_provider_id = None
            self._set_generation_state(False)
            if self.project is not None:
                self._update_stats()
            return

        snapshot = self.app.job_manager.get_job_or_none(job_id)
        if snapshot is None or snapshot.state.value in {"succeeded", "failed", "cancelled"}:
            self._job_id = None
            self._job_project_id = None
            self._job_provider_id = None
            self._set_generation_state(False)
            return

        if not getattr(self.app, "_closing", False):
            self._schedule_poll()

    def _apply_generation_event(self, event: JobEvent) -> bool:
        if event.type == JobEventType.PROGRESS:
            self.stats_label.configure(
                text=f"{event.message or 'Generando guion'} · {int(event.progress * 100)}%"
            )
            return False
        if event.type == JobEventType.STARTED:
            self.provider_pill.configure(text="  Generando  ")
            return False
        if event.type == JobEventType.CANCELLATION_REQUESTED:
            self.provider_pill.configure(text="  Cancelando  ")
            return False
        if event.type == JobEventType.SUCCEEDED:
            self._complete_generation(event)
            return True
        if event.type == JobEventType.FAILED:
            self.provider_pill.configure(text="  Error  ")
            self.app.toast(
                event.error or "No se pudo generar el guion.",
                kind="danger",
            )
            return True
        if event.type == JobEventType.CANCELLED:
            self.provider_pill.configure(text=self._provider_status_label())
            self.app.toast("Generación de guion cancelada.", kind="info")
            return True
        return False

    def _complete_generation(self, event: JobEvent) -> None:
        project_id = self._job_project_id
        if project_id is None:
            return
        scenes = event.result if isinstance(event.result, list) else []
        project = self.app.store.get_project(project_id)
        if project is not None:
            project.scenes = scenes
            project.status = "guion"
            self.app.store.save_project(project)
        if self.project is not None and self.project.id == project_id:
            if project is not None:
                self.project = project
            self.render_scenes()
        self.provider_pill.configure(text=self._provider_status_label())
        if self._job_provider_id == "gemini":
            self.app.toast("Guion generado con Gemini. Revisa cada escena.", kind="success")
        elif self._job_provider_id == "groq":
            self.app.toast("Guion generado con Groq. Revisa cada escena.", kind="success")
        else:
            self.app.toast("Guion simulado generado. Revisa cada escena.", kind="success")

    def _selected_provider_id(self) -> str:
        value = str(
            getattr(self.app.settings, "script_provider", "Simulado") or "Simulado"
        ).strip()
        normalized = value.lower()
        if normalized in {"", "simulado", "mock"}:
            return "mock"
        if normalized in {"gemini", "google gemini"}:
            return "gemini"
        if normalized == "groq":
            return "groq"
        return normalized.replace(" ", "_")

    def _provider_label(self) -> str:
        provider_id = self._job_provider_id or self._selected_provider_id()
        if provider_id == "gemini":
            return "Gemini"
        if provider_id == "groq":
            return "Groq"
        if provider_id == "mock":
            return "Simulado"
        return provider_id

    def _provider_status_label(self) -> str:
        return f"  {self._provider_label()}  "

    def _refresh_provider_label(self) -> None:
        if self._job_id is not None:
            return
        self.provider_pill.configure(text=self._provider_status_label())

    def _set_generation_state(self, running: bool) -> None:
        if running:
            self.generate_button.configure(text="Cancelar generación")
        else:
            self.generate_button.configure(text="Generar guion IA")

    def render_scenes(self) -> None:
        for child in self.scenes_frame.winfo_children():
            child.destroy()
        self.scene_widgets.clear()

        if self.project is None:
            return

        if not self.project.scenes:
            card = Card(self.scenes_frame, theme=self.theme)
            card.grid(row=0, column=0, sticky="ew", pady=8)
            ctk.CTkLabel(
                card,
                text="Aún no hay escenas. Pulsa “Generar guion IA” para crear un guion simulado.",
                font=font(13),
                text_color=self.theme.text_muted,
                anchor="center",
                justify="center",
            ).grid(row=0, column=0, sticky="ew", padx=20, pady=22)
            self._update_stats()
            return

        for index, scene in enumerate(self.project.scenes):
            self._render_scene_card(index, scene)

        self._update_stats()

    def _render_scene_card(self, index: int, scene: Scene) -> None:
        card = Card(self.scenes_frame, theme=self.theme)
        card.grid(row=index, column=0, sticky="ew", pady=7)
        card.grid_columnconfigure(1, weight=1)

        number = ctk.CTkLabel(
            card,
            text=f"{scene.order:02d}",
            font=title_font(14),
            text_color=self.theme.accent,
            fg_color=self.theme.accent_soft,
            corner_radius=8,
            width=42,
            height=42,
        )
        number.grid(row=0, column=0, rowspan=2, sticky="n", padx=14, pady=14)

        body = ctk.CTkFrame(card, fg_color="transparent")
        body.grid(row=0, column=1, sticky="nsew", padx=(0, 14), pady=12)
        body.grid_columnconfigure(0, weight=1)

        top = ctk.CTkFrame(body, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew")
        top.grid_columnconfigure(1, weight=1)

        FieldLabel(top, "Título", theme=self.theme).grid(row=0, column=0, sticky="w", padx=(0, 8))
        title_entry = ctk.CTkEntry(
            top,
            font=font(13, "bold"),
            fg_color=self.theme.surface_alt,
            border_color=self.theme.border,
            text_color=self.theme.text,
            height=34,
        )
        title_entry.insert(0, scene.title)
        title_entry.grid(row=0, column=1, sticky="ew", padx=(0, 8))

        duration_entry = ctk.CTkEntry(
            top,
            width=74,
            font=font(12),
            fg_color=self.theme.surface_alt,
            border_color=self.theme.border,
            text_color=self.theme.text,
            height=34,
            justify="center",
        )
        duration_entry.insert(0, str(scene.duration_seconds))
        duration_entry.grid(row=0, column=2, sticky="e")
        FieldLabel(top, "s", theme=self.theme).grid(row=0, column=3, sticky="w", padx=(4, 0))

        FieldLabel(body, "Narración", theme=self.theme).grid(row=1, column=0, sticky="w", pady=(10, 3))
        narration = ctk.CTkTextbox(
            body,
            height=78,
            font=font(13),
            fg_color=self.theme.surface_alt,
            border_color=self.theme.border,
            border_width=1,
            text_color=self.theme.text,
            corner_radius=10,
            wrap="word",
        )
        narration.insert("1.0", scene.narration)
        narration.grid(row=2, column=0, sticky="ew")

        FieldLabel(body, "Prompt visual", theme=self.theme).grid(row=3, column=0, sticky="w", pady=(10, 3))
        image_prompt = ctk.CTkTextbox(
            body,
            height=58,
            font=font(12),
            fg_color=self.theme.surface_alt,
            border_color=self.theme.border,
            border_width=1,
            text_color=self.theme.text_muted,
            corner_radius=10,
            wrap="word",
        )
        image_prompt.insert("1.0", scene.image_prompt)
        image_prompt.grid(row=4, column=0, sticky="ew")

        controls = ctk.CTkFrame(body, fg_color="transparent")
        controls.grid(row=5, column=0, sticky="ew", pady=(8, 0))
        controls.grid_columnconfigure(0, weight=1)

        transition_menu = ctk.CTkOptionMenu(
            controls,
            values=["Fundido", "Corte", "Deslizar", "Zoom", "Desenfoque"],
            width=120,
            font=font(11),
            fg_color=self.theme.surface_alt,
            button_color=self.theme.accent_soft,
            button_hover_color=self.theme.accent,
            text_color=self.theme.text,
            dropdown_fg_color=self.theme.surface_alt,
            dropdown_text_color=self.theme.text,
            dropdown_hover_color=self.theme.panel_hover,
            height=30,
        )
        transition_menu.set(scene.transition)
        transition_menu.grid(row=0, column=0, sticky="w")
        SecondaryButton(controls, "Quitar", image=self.app.icons.icon("close", 14), compound="left", command=lambda i=index: self.remove_scene(i), width=100, height=30).grid(
            row=0, column=1, sticky="e"
        )

        self.scene_widgets.append(
            {
                "scene_id": scene.id,
                "title": title_entry,
                "duration": duration_entry,
                "narration": narration,
                "image_prompt": image_prompt,
                "transition": transition_menu,
            }
        )

    def add_scene(self) -> None:
        if self.project is None:
            return
        self.sync_scenes()
        order = len(self.project.scenes) + 1
        self.project.scenes.append(
            Scene(
                id=new_id("scene"),
                order=order,
                title=f"Escena {order}",
                narration="Escribe la narración de esta escena.",
                image_prompt="Prompt visual cinematográfico, sin texto.",
                duration_seconds=4.0,
                subtitles="",
                transition="Fundido",
            )
        )
        self.app.store.save_project(self.project)
        self.render_scenes()

    def remove_scene(self, index: int) -> None:
        if self.project is None:
            return
        self.sync_scenes()
        if 0 <= index < len(self.project.scenes):
            del self.project.scenes[index]
        self._renumber()
        self.app.store.save_project(self.project)
        self.render_scenes()

    def sync_scenes(self) -> None:
        if self.project is None:
            return
        scenes_by_id = {scene.id: scene for scene in self.project.scenes}
        updated: list[Scene] = []
        for index, widgets in enumerate(self.scene_widgets, start=1):
            scene_id = str(widgets["scene_id"])
            scene = scenes_by_id.get(scene_id)
            if scene is None:
                continue
            title_widget = widgets["title"]
            duration_widget = widgets["duration"]
            narration_widget = widgets["narration"]
            prompt_widget = widgets["image_prompt"]
            transition_widget = widgets["transition"]

            scene.title = title_widget.get().strip() or f"Escena {index}"  # type: ignore[union-attr]
            scene.narration = narration_widget.get("1.0", "end").strip()  # type: ignore[union-attr]
            scene.image_prompt = prompt_widget.get("1.0", "end").strip()  # type: ignore[union-attr]
            scene.transition = transition_widget.get()  # type: ignore[union-attr]
            scene.subtitles = scene.subtitles or scene.narration
            try:
                scene.duration_seconds = max(0.5, float(duration_widget.get().replace(",", ".").strip()))  # type: ignore[union-attr]
            except ValueError:
                scene.duration_seconds = max(0.5, scene.duration_seconds)
            scene.order = index
            updated.append(scene)
        self.project.scenes = updated
        self.app.store.save_project(self.project)

    def approve(self) -> None:
        if self.project is None:
            return
        self.sync_scenes()
        if not self.project.scenes:
            self.app.toast("Genera al menos una escena antes de continuar.", kind="warning")
            return
        self.project.status = "storyboard"
        self.app.store.save_project(self.project)
        self.app.show_screen("storyboard", project_id=self.project.id)

    def _renumber(self) -> None:
        if self.project is None:
            return
        for index, scene in enumerate(self.project.scenes, start=1):
            scene.order = index

    def _update_stats(self) -> None:
        if self.project is None:
            return
        count = len(self.project.scenes)
        total = self.project.total_duration_seconds
        self.stats_label.configure(text=f"{count} escenas · {total:.1f}s estimados · objetivo {self.project.duration_seconds}s")
