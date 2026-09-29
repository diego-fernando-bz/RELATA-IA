from __future__ import annotations

from pathlib import Path

import customtkinter as ctk

from ...core.models import Project, Scene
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

VOICES = [
    "mock-narrator",
    "mock-male",
    "mock-female",
    "mock-neutral",
    "mock-storyteller",
]


class VoiceScreen(BaseScreen):
    """Pantalla de voz narrativa simulada."""

    def __init__(self, master: ctk.CTkBaseClass, app, **kwargs) -> None:
        super().__init__(master, app, **kwargs)
        self.project_id: str | None = None
        self.project: Project | None = None
        self.build()

    def build(self) -> None:
        root = ctk.CTkFrame(self, fg_color="transparent")
        root.grid(row=0, column=0, sticky="nsew", padx=24, pady=20)
        root.grid_columnconfigure(0, weight=1)
        root.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(root, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        header.grid_columnconfigure(0, weight=1)
        GhostButton(header, "Volver", image=self.app.icons.icon("chevron-left", 16), compound="left", command=lambda: self.app.show_screen("storyboard", project_id=self.project_id), width=100).grid(
            row=0, column=0, sticky="w"
        )
        self.title_label = ctk.CTkLabel(header, text="Voz narrativa", font=title_font(20), text_color=self.theme.text, anchor="w")
        self.title_label.grid(row=1, column=0, sticky="w", pady=(8, 0))
        ctk.CTkLabel(header, text="Configura voz y revisa estado por escena.", font=font(12), text_color=self.theme.text_muted, anchor="w").grid(
            row=2, column=0, sticky="w", pady=(2, 0)
        )

        actions = ctk.CTkFrame(header, fg_color="transparent")
        actions.grid(row=0, column=1, rowspan=3, sticky="e")
        SecondaryButton(actions, "Generar voz", image=self.app.icons.icon("mic", 17), compound="left", command=self.generate_voice, width=140).grid(row=0, column=0, padx=(0, 8))
        PrimaryButton(actions, "Aprobar y continuar", image=self.app.icons.accent("chevron-right", 17), compound="right", command=self.approve, width=180).grid(row=0, column=1)

        main = ctk.CTkFrame(root, fg_color="transparent")
        main.grid(row=1, column=0, rowspan=2, sticky="nsew")
        main.grid_columnconfigure(0, weight=1)
        main.grid_columnconfigure(1, weight=3)
        main.grid_rowconfigure(0, weight=1)

        # Panel de configuración
        settings = Card(main, theme=self.theme)
        settings.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        settings.grid_columnconfigure(0, weight=1)

        SectionTitle(settings, "Configuración", "Simulado en Fase 1. Edge TTS se integrará después.", theme=self.theme).grid(
            row=0, column=0, sticky="ew", padx=16, pady=(16, 10)
        )

        FieldLabel(settings, "Voz", theme=self.theme).grid(row=1, column=0, sticky="w", padx=16, pady=(4, 4))
        self.voice_menu = ctk.CTkOptionMenu(
            settings,
            values=VOICES,
            font=font(12),
            fg_color=self.theme.surface_alt,
            button_color=self.theme.accent_soft,
            button_hover_color=self.theme.accent,
            text_color=self.theme.text,
            dropdown_fg_color=self.theme.surface_alt,
            dropdown_text_color=self.theme.text,
            dropdown_hover_color=self.theme.panel_hover,
            height=36,
        )
        self.voice_menu.set(self.app.settings.voice_id if self.app.settings.voice_id in VOICES else VOICES[0])
        self.voice_menu.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 12))

        FieldLabel(settings, "Velocidad", theme=self.theme).grid(row=3, column=0, sticky="w", padx=16, pady=(4, 4))
        self.rate_value = ctk.CTkLabel(settings, text="1.00x", font=font(11), text_color=self.theme.accent, anchor="e")
        self.rate_value.grid(row=3, column=0, sticky="e", padx=16)
        self.rate_slider = ctk.CTkSlider(settings, from_=0.7, to=1.4, number_of_steps=14, progress_color=self.theme.accent, button_color=self.theme.accent, command=self._on_rate_change)
        self.rate_slider.set(1.0)
        self.rate_slider.grid(row=4, column=0, sticky="ew", padx=16, pady=(0, 12))

        FieldLabel(settings, "Volumen", theme=self.theme).grid(row=5, column=0, sticky="w", padx=16, pady=(4, 4))
        self.volume_value = ctk.CTkLabel(settings, text="100%", font=font(11), text_color=self.theme.accent, anchor="e")
        self.volume_value.grid(row=5, column=0, sticky="e", padx=16)
        self.volume_slider = ctk.CTkSlider(settings, from_=0, to=100, number_of_steps=20, progress_color=self.theme.accent, button_color=self.theme.accent, command=self._on_volume_change)
        self.volume_slider.set(100)
        self.volume_slider.grid(row=6, column=0, sticky="ew", padx=16, pady=(0, 12))

        self.subtitle_safe = ctk.CTkCheckBox(
            settings,
            text="Margen para subtítulos",
            font=font(12),
            text_color=self.theme.text,
            fg_color=self.theme.accent,
            hover_color=self.theme.accent_hover,
            border_color=self.theme.border,
        )
        self.subtitle_safe.select()
        self.subtitle_safe.grid(row=7, column=0, sticky="w", padx=16, pady=(4, 14))

        # Lista de escenas
        list_card = Card(main, theme=self.theme)
        list_card.grid(row=0, column=1, sticky="nsew")
        list_card.grid_columnconfigure(0, weight=1)
        list_card.grid_rowconfigure(1, weight=1)
        SectionTitle(list_card, "Escenas de audio", "Estado simulado por escena.", theme=self.theme).grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 10))
        self.scroll = ctk.CTkScrollableFrame(list_card, fg_color="transparent", corner_radius=0)
        self.scroll.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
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
            self.app.toast("No se encontró el proyecto.", kind="danger")
            self.app.show_screen("dashboard")
            return
        self.project = project
        self.title_label.configure(text=f"Voz · {project.name}")
        current_voice = project.voice_id if project.voice_id in VOICES else VOICES[0]
        self.voice_menu.set(current_voice)
        self.render_scenes()

    def render_scenes(self) -> None:
        for child in self.scroll.winfo_children():
            child.destroy()
        if self.project is None:
            return

        for index, scene in enumerate(self.project.scenes):
            card = Card(self.scroll, theme=self.theme)
            card.grid(row=index, column=0, sticky="ew", pady=5)
            card.grid_columnconfigure(0, weight=1)

            top = ctk.CTkFrame(card, fg_color="transparent")
            top.grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 3))
            top.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(top, text=f"{scene.order:02d} · {scene.title}", font=title_font(13), text_color=self.theme.text, anchor="w").grid(row=0, column=0, sticky="w")
            audio_path = Path(scene.audio_path) if scene.audio_path else None
            if audio_path is not None and not audio_path.is_absolute():
                audio_path = Path(getattr(self.app, "base_dir", Path.cwd())) / audio_path
            generated = bool(audio_path and audio_path.is_file())
            StatusPill(top, "Voz lista" if generated else "Pendiente", kind="success" if generated else "muted", theme=self.theme).grid(row=0, column=1, sticky="e")

            ctk.CTkLabel(card, text=scene.narration, font=font(12), text_color=self.theme.text_muted, anchor="w", justify="left", wraplength=680).grid(
                row=1, column=0, sticky="w", padx=12, pady=(0, 8)
            )
            meta = ctk.CTkFrame(card, fg_color="transparent")
            meta.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 10))
            meta.grid_columnconfigure(0, weight=1)
            ctk.CTkLabel(meta, text=f"{scene.duration_seconds:.1f}s · {len(scene.narration.split())} palabras", font=font(11), text_color=self.theme.text_subtle, anchor="w").grid(
                row=0, column=0, sticky="w"
            )
            SecondaryButton(meta, "Escuchar demo", image=self.app.icons.icon("play", 13), compound="left", command=lambda s=scene: self.app.toast(f"Vista previa simulada de “{s.title}”."), width=130, height=28).grid(
                row=0, column=1, sticky="e"
            )

    def generate_voice(self) -> None:
        if self.project is None:
            return
        self.project.voice_id = self.voice_menu.get()
        for scene in self.project.scenes:
            scene.subtitles = scene.subtitles or scene.narration
        self.project.status = "render"
        self.app.store.save_project(self.project)
        self.app.toast("Preferencias guardadas; el audio Mock se genera en Storyboard.", kind="success")
        self.render_scenes()

    def approve(self) -> None:
        if self.project is None:
            return
        self.project.voice_id = self.voice_menu.get()
        self.project.status = "render"
        self.app.store.save_project(self.project)
        self.app.show_screen("render", project_id=self.project.id)

    def _on_rate_change(self, value: float) -> None:
        self.rate_value.configure(text=f"{value:.2f}x")

    def _on_volume_change(self, value: float) -> None:
        self.volume_value.configure(text=f"{int(value)}%")
