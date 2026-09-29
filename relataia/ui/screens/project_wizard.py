from __future__ import annotations

import customtkinter as ctk

from ...core.models import Project, new_id
from ..components import (
    Card,
    FieldLabel,
    GhostButton,
    HelperText,
    PrimaryButton,
    SecondaryButton,
    SectionTitle,
    font,
    title_font,
)
from .base import BaseScreen

STYLES = [
    "Documental cinematográfico",
    "Documental cálido",
    "Noir animado",
    "Ciencia visual",
    "Historia antigua",
    "Misterio",
    "Minimalista",
    "Cómic documental",
]

ASPECT_RATIOS = ["9:16", "16:9", "1:1", "4:5"]
LANGUAGES = ["es", "en", "pt", "fr", "de", "it"]
DURATION_PRESETS = [30, 45, 60, 90, 120, 180]


class ProjectWizardScreen(BaseScreen):
    """Formulario para crear un proyecto con datos de ejemplo."""

    def __init__(self, master: ctk.CTkBaseClass, app, **kwargs) -> None:
        super().__init__(master, app, **kwargs)
        self.build()

    def build(self) -> None:
        root = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0)
        root.grid(row=0, column=0, sticky="nsew", padx=24, pady=20)
        root.grid_columnconfigure(0, weight=1)

        GhostButton(
            root,
            "Volver",
            image=self.app.icons.icon("chevron-left", 16),
            compound="left",
            command=lambda: self.app.show_screen("dashboard"),
            width=100,
        ).grid(row=0, column=0, sticky="w", pady=(0, 10))

        SectionTitle(
            root,
            "Nuevo proyecto",
            "Define la idea y el estilo. En esta fase se generará un proyecto local simulado para recorrer todo el flujo.",
            theme=self.theme,
        ).grid(row=1, column=0, sticky="ew", pady=(0, 16))

        card = Card(root, theme=self.theme)
        card.grid(row=2, column=0, sticky="ew")
        card.grid_columnconfigure(0, weight=1)
        card.grid_columnconfigure(1, weight=1)

        # Nombre
        FieldLabel(card, "Nombre del proyecto", theme=self.theme).grid(row=0, column=0, sticky="w", padx=18, pady=(18, 4))
        self.name_entry = ctk.CTkEntry(
            card,
            placeholder_text="Ej. La ciudad que desapareció",
            font=font(13),
            fg_color=self.theme.surface_alt,
            border_color=self.theme.border,
            text_color=self.theme.text,
            placeholder_text_color=self.theme.text_subtle,
            height=40,
        )
        self.name_entry.grid(row=1, column=0, columnspan=2, sticky="ew", padx=18, pady=(0, 12))

        # Idea
        FieldLabel(card, "Idea o historia", theme=self.theme).grid(row=2, column=0, sticky="w", padx=18, pady=(4, 4))
        self.idea_text = ctk.CTkTextbox(
            card,
            height=130,
            font=font(13),
            fg_color=self.theme.surface_alt,
            border_color=self.theme.border,
            border_width=1,
            text_color=self.theme.text,
            corner_radius=10,
            wrap="word",
        )
        self.idea_text.grid(row=3, column=0, columnspan=2, sticky="ew", padx=18, pady=(0, 4))
        self.idea_text.insert("1.0", "Un documental narrativo sobre una ciudad antigua cubierta por la selva y redescubierta por accidente.")
        HelperText(card, "Describe el tema, el ángulo, personajes o datos clave. En la siguiente fase esto alimentará el proveedor de guiones.", theme=self.theme).grid(
            row=4, column=0, columnspan=2, sticky="w", padx=18, pady=(0, 14)
        )

        # Estilo
        FieldLabel(card, "Estilo visual", theme=self.theme).grid(row=5, column=0, sticky="w", padx=18, pady=(4, 4))
        self.style_menu = ctk.CTkOptionMenu(
            card,
            values=STYLES,
            font=font(13),
            fg_color=self.theme.surface_alt,
            button_color=self.theme.accent_soft,
            button_hover_color=self.theme.accent,
            text_color=self.theme.text,
            dropdown_fg_color=self.theme.surface_alt,
            dropdown_text_color=self.theme.text,
            dropdown_hover_color=self.theme.panel_hover,
            height=40,
        )
        self.style_menu.set(self.app.settings.default_style if self.app.settings.default_style in STYLES else STYLES[0])
        self.style_menu.grid(row=6, column=0, sticky="ew", padx=(18, 9), pady=(0, 12))

        # Formato
        FieldLabel(card, "Formato", theme=self.theme).grid(row=5, column=1, sticky="w", padx=9, pady=(4, 4))
        self.aspect_menu = ctk.CTkOptionMenu(
            card,
            values=ASPECT_RATIOS,
            font=font(13),
            fg_color=self.theme.surface_alt,
            button_color=self.theme.accent_soft,
            button_hover_color=self.theme.accent,
            text_color=self.theme.text,
            dropdown_fg_color=self.theme.surface_alt,
            dropdown_text_color=self.theme.text,
            dropdown_hover_color=self.theme.panel_hover,
            height=40,
        )
        self.aspect_menu.set(self.app.settings.default_aspect_ratio)
        self.aspect_menu.grid(row=6, column=1, sticky="ew", padx=(9, 18), pady=(0, 12))

        # Duración
        FieldLabel(card, "Duración objetivo", theme=self.theme).grid(row=7, column=0, sticky="w", padx=18, pady=(4, 4))
        self.duration_menu = ctk.CTkOptionMenu(
            card,
            values=[f"{value} s" for value in DURATION_PRESETS],
            font=font(13),
            fg_color=self.theme.surface_alt,
            button_color=self.theme.accent_soft,
            button_hover_color=self.theme.accent,
            text_color=self.theme.text,
            dropdown_fg_color=self.theme.surface_alt,
            dropdown_text_color=self.theme.text,
            dropdown_hover_color=self.theme.panel_hover,
            height=40,
        )
        self.duration_menu.set(f"{self.app.settings.default_duration_seconds} s")
        self.duration_menu.grid(row=8, column=0, sticky="ew", padx=(18, 9), pady=(0, 12))

        # Idioma
        FieldLabel(card, "Idioma", theme=self.theme).grid(row=7, column=1, sticky="w", padx=9, pady=(4, 4))
        self.language_menu = ctk.CTkOptionMenu(
            card,
            values=LANGUAGES,
            font=font(13),
            fg_color=self.theme.surface_alt,
            button_color=self.theme.accent_soft,
            button_hover_color=self.theme.accent,
            text_color=self.theme.text,
            dropdown_fg_color=self.theme.surface_alt,
            dropdown_text_color=self.theme.text,
            dropdown_hover_color=self.theme.panel_hover,
            height=40,
        )
        self.language_menu.set(self.app.settings.language)
        self.language_menu.grid(row=8, column=1, sticky="ew", padx=(9, 18), pady=(0, 12))

        # Voz
        FieldLabel(card, "Voz narrativa", theme=self.theme).grid(row=9, column=0, sticky="w", padx=18, pady=(4, 4))
        self.voice_menu = ctk.CTkOptionMenu(
            card,
            values=["mock-narrator", "mock-male", "mock-female", "mock-neutral"],
            font=font(13),
            fg_color=self.theme.surface_alt,
            button_color=self.theme.accent_soft,
            button_hover_color=self.theme.accent,
            text_color=self.theme.text,
            dropdown_fg_color=self.theme.surface_alt,
            dropdown_text_color=self.theme.text,
            dropdown_hover_color=self.theme.panel_hover,
            height=40,
        )
        self.voice_menu.set(self.app.settings.voice_id)
        self.voice_menu.grid(row=10, column=0, sticky="ew", padx=(18, 9), pady=(0, 14))

        self.vertical_switch = ctk.CTkCheckBox(
            card,
            text="Video vertical para TikTok / Shorts",
            font=font(13),
            text_color=self.theme.text,
            fg_color=self.theme.accent,
            hover_color=self.theme.accent_hover,
            border_color=self.theme.border,
        )
        self.vertical_switch.select()
        self.vertical_switch.grid(row=10, column=1, sticky="w", padx=(9, 18), pady=(0, 14))

        # Info
        info = Card(card, fg_color=self.theme.accent_ghost, border_color=self.theme.accent_soft, theme=self.theme)
        info.grid(row=11, column=0, columnspan=2, sticky="ew", padx=18, pady=(0, 14))
        ctk.CTkLabel(
            info,
            text="Proveedores externos",
            font=title_font(13),
            text_color=self.theme.accent,
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(12, 2))
        ctk.CTkLabel(
            info,
            text=(
                "Fase 1 no conecta APIs. La arquitectura ya separa ScriptProvider, ImageProvider, "
                "VoiceProvider y VideoRenderer para integrar Gemini/Groq, Pollinations, Edge TTS y FFmpeg después."
            ),
            font=font(11),
            text_color=self.theme.text_muted,
            anchor="w",
            justify="left",
            wraplength=760,
        ).grid(row=1, column=0, sticky="w", padx=14, pady=(0, 12))

        # Acciones
        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=12, column=0, columnspan=2, sticky="e", padx=18, pady=(0, 18))
        SecondaryButton(actions, "Cancelar", command=lambda: self.app.show_screen("dashboard"), width=120).grid(row=0, column=0, padx=(0, 8))
        PrimaryButton(
            actions,
            "Crear proyecto",
            image=self.app.icons.accent("sparkle", 18),
            compound="left",
            command=self.create_project,
            width=160,
        ).grid(row=0, column=1)

    def create_project(self) -> None:
        name = self.name_entry.get().strip()
        idea = self.idea_text.get("1.0", "end").strip()

        if not name:
            self.app.toast("El proyecto necesita un nombre.", kind="warning")
            return
        if not idea:
            self.app.toast("Escribe una idea o historia.", kind="warning")
            return

        duration_text = self.duration_menu.get().replace("s", "").strip()
        try:
            duration = int(duration_text)
        except ValueError:
            duration = self.app.settings.default_duration_seconds

        project = Project(
            id=new_id("project"),
            name=name,
            idea=idea,
            style=self.style_menu.get(),
            duration_seconds=duration,
            aspect_ratio=self.aspect_menu.get(),
            language=self.language_menu.get(),
            voice_id=self.voice_menu.get(),
            status="borrador",
        )
        self.app.store.save_project(project)
        self.app.toast("Proyecto creado. Generando guion simulado…", kind="success")
        self.app.open_project(project.id, screen="script", generate_demo=True)
