from __future__ import annotations

from pathlib import Path

import customtkinter as ctk

from . import __version__
from .core.job_manager import JobManager
from .core.mock_data import demo_projects
from .core.project_store import SQLiteProjectStore
from .core.settings_store import SettingsStore
from .providers import create_default_registry
from .security import CredentialStore
from .ui.components import GhostButton, PrimaryButton, SecondaryButton, font, title_font
from .ui.icons import IconProvider
from .ui.screens import (
    DashboardScreen,
    ProjectWizardScreen,
    RenderScreen,
    ScriptScreen,
    SettingsScreen,
    StoryboardScreen,
    VoiceScreen,
)
from .ui.theme import DARK_THEME, Theme

SCREEN_TITLES = {
    "dashboard": "Panel de proyectos",
    "wizard": "Nuevo proyecto",
    "script": "Guion",
    "storyboard": "Storyboard",
    "voice": "Voz narrativa",
    "render": "Montaje y exportación",
    "settings": "Configuración",
}


class RelataIAApp(ctk.CTk):
    """Aplicación principal RelataIA."""

    def __init__(self) -> None:
        super().__init__()

        self.theme: Theme = DARK_THEME
        base_dir = Path(__file__).resolve().parent.parent
        self.base_dir = base_dir
        self.settings_store = SettingsStore(base_dir / "data" / "settings.json")
        self.settings = self.settings_store.load()
        self.credential_store = CredentialStore()
        self.provider_registry = create_default_registry(
            app_settings=self.settings,
            credential_store=self.credential_store,
            register_gemini=True,
            register_groq=True,
            register_gemini_image=True,
        )
        self.job_manager = JobManager()
        self.store = SQLiteProjectStore(db_path=base_dir / "data" / "relataia.db")
        self.image_dir = base_dir / "data" / "images"
        self.audio_dir = base_dir / "data" / "audio"
        if self.store.is_new_database:
            self.store.seed_if_empty(demo_projects(), only_if_new=True)
        self.icons = IconProvider(default_color=self.theme.text_muted, accent_color=self.theme.accent)

        self.current_screen = "dashboard"
        self.current_project_id: str | None = None
        self._closing = False

        ctk.set_appearance_mode(self.settings.appearance_mode)
        ctk.set_default_color_theme("dark-blue")

        self.title("RelataIA")
        self.geometry("1440x900")
        self.minsize(1180, 720)
        self.configure(fg_color=self.theme.window_bg)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        self._build_layout()
        self.show_screen("dashboard")
        if self.settings_store.warnings:
            self.toast(
                f"Preferencias: {len(self.settings_store.warnings)} valor(es) no válido(s); "
                "se usaron valores predeterminados.",
                kind="warning",
            )
        else:
            self.toast("Fase 3D.2 · Audio Mock por escena en Storyboard.", kind="info")

    def _build_layout(self) -> None:
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(1, weight=1)

        self._build_sidebar()
        self._build_topbar()
        self._build_content()
        self._build_statusbar()

    def _build_sidebar(self) -> None:
        sidebar = ctk.CTkFrame(self, fg_color=self.theme.sidebar_bg, corner_radius=0, width=self.theme.sidebar_width, border_color=self.theme.border, border_width=0)
        sidebar.grid(row=0, column=0, rowspan=3, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_rowconfigure(99, weight=1)
        sidebar.grid_columnconfigure(0, weight=1)

        brand = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=16, pady=(18, 14))
        brand.grid_columnconfigure(1, weight=1)

        logo = ctk.CTkLabel(brand, text="", image=self.icons.accent("film", 28), width=34, height=34)
        logo.grid(row=0, column=0, rowspan=2, sticky="w")
        ctk.CTkLabel(brand, text="RelataIA", font=title_font(18), text_color=self.theme.text, anchor="w").grid(row=0, column=1, sticky="sw", padx=(10, 0))
        ctk.CTkLabel(brand, text=f"Documental IA · v{__version__}", font=font(11), text_color=self.theme.text_subtle, anchor="w").grid(
            row=1, column=1, sticky="nw", padx=(10, 0)
        )

        separator = ctk.CTkFrame(sidebar, fg_color=self.theme.border, height=1)
        separator.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 12))

        nav_items = [
            ("dashboard", "Panel", "home"),
            ("wizard", "Nuevo proyecto", "plus"),
            ("script", "Guion", "script"),
            ("storyboard", "Storyboard", "image"),
            ("voice", "Voz", "mic"),
            ("render", "Montaje", "film"),
            ("settings", "Configuración", "settings"),
        ]

        self._sidebar_buttons: dict[str, ctk.CTkButton] = {}
        for row, (name, label, icon_name) in enumerate(nav_items, start=2):
            button = ctk.CTkButton(
                sidebar,
                text=label,
                image=self.icons.icon(icon_name, 18),
                compound="left",
                anchor="w",
                font=font(13),
                fg_color="transparent",
                hover_color=self.theme.panel_hover,
                text_color=self.theme.text_muted,
                corner_radius=10,
                height=40,
                command=lambda name=name: self._sidebar_navigate(name),
            )
            button.grid(row=row, column=0, sticky="ew", padx=10, pady=3)
            self._sidebar_buttons[name] = button

        footer = ctk.CTkFrame(sidebar, fg_color="transparent")
        footer.grid(row=100, column=0, sticky="ew", padx=14, pady=(12, 14))
        ctk.CTkLabel(footer, text="Fase 3D.2", font=font(11, "bold"), text_color=self.theme.accent, anchor="w").grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(footer, text="SQLite · preferencias · trabajos", font=font(11), text_color=self.theme.text_subtle, anchor="w", justify="left", wraplength=200).grid(
            row=1, column=0, sticky="w", pady=(3, 0)
        )

    def _build_topbar(self) -> None:
        topbar = ctk.CTkFrame(self, fg_color=self.theme.surface, corner_radius=0, height=self.theme.topbar_height, border_color=self.theme.border, border_width=0)
        topbar.grid(row=0, column=1, sticky="ew")
        topbar.grid_propagate(False)
        topbar.grid_columnconfigure(0, weight=1)

        self.top_title = ctk.CTkLabel(topbar, text="Panel de proyectos", font=title_font(16), text_color=self.theme.text, anchor="w")
        self.top_title.grid(row=0, column=0, sticky="w", padx=22, pady=18)

        right = ctk.CTkFrame(topbar, fg_color="transparent")
        right.grid(row=0, column=1, sticky="e", padx=18, pady=14)
        SecondaryButton(right, "Proyecto de ejemplo", image=self.icons.icon("sparkle", 15), compound="left", command=self.open_demo_project, width=170, height=34).grid(
            row=0, column=0, padx=(0, 8)
        )
        PrimaryButton(right, "Nuevo", image=self.icons.accent("plus", 15), compound="left", command=lambda: self.show_screen("wizard"), width=110, height=34).grid(row=0, column=1)

    def _build_content(self) -> None:
        self.content = ctk.CTkFrame(self, fg_color=self.theme.window_bg, corner_radius=0)
        self.content.grid(row=1, column=1, sticky="nsew")
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)

        self.screens = {
            "dashboard": DashboardScreen(self.content, self),
            "wizard": ProjectWizardScreen(self.content, self),
            "script": ScriptScreen(self.content, self),
            "storyboard": StoryboardScreen(self.content, self),
            "voice": VoiceScreen(self.content, self),
            "render": RenderScreen(self.content, self),
            "settings": SettingsScreen(self.content, self),
        }

    def _build_statusbar(self) -> None:
        statusbar = ctk.CTkFrame(self, fg_color=self.theme.sidebar_bg, corner_radius=0, height=self.theme.statusbar_height, border_color=self.theme.border, border_width=0)
        statusbar.grid(row=2, column=1, sticky="ew")
        statusbar.grid_propagate(False)
        statusbar.grid_columnconfigure(0, weight=1)

        self.status_label = ctk.CTkLabel(statusbar, text="Listo", font=font(11), text_color=self.theme.text_muted, anchor="w")
        self.status_label.grid(row=0, column=0, sticky="w", padx=14)
        ctk.CTkLabel(statusbar, text="RelataIA · SQLite local · Gemini opcional", font=font(11), text_color=self.theme.text_subtle, anchor="e").grid(
            row=0, column=1, sticky="e", padx=14
        )

    def _sidebar_navigate(self, name: str) -> None:
        # Las pantallas de proyecto reutilizan el último proyecto abierto.
        kwargs = {}
        if name in {"script", "storyboard", "voice", "render"}:
            if self.current_project_id is None:
                self.toast("Abre o crea un proyecto primero.", kind="warning")
                return
            kwargs["project_id"] = self.current_project_id
        self.show_screen(name, **kwargs)

    def show_screen(self, name: str, **kwargs) -> None:
        if name not in self.screens:
            raise KeyError(f"Pantalla desconocida: {name}")

        for screen in self.screens.values():
            screen.grid_forget()

        screen = self.screens[name]
        screen.grid(row=0, column=0, sticky="nsew")
        self.current_screen = name
        self.top_title.configure(text=SCREEN_TITLES.get(name, name))
        self._set_active_sidebar(name)

        project_id = kwargs.get("project_id")
        if isinstance(project_id, str):
            self.current_project_id = project_id

        screen.on_show(**kwargs)
        self._refresh_dashboard_if_needed(name)

    def _set_active_sidebar(self, name: str) -> None:
        for key, button in self._sidebar_buttons.items():
            active = key == name
            button.configure(
                fg_color=self.theme.accent_soft if active else "transparent",
                text_color=self.theme.accent if active else self.theme.text_muted,
            )

    def _refresh_dashboard_if_needed(self, name: str) -> None:
        if name == "dashboard":
            dashboard = self.screens.get("dashboard")
            if isinstance(dashboard, DashboardScreen):
                dashboard.refresh()

    def open_project(self, project_id: str, screen: str = "script", generate_demo: bool = False) -> None:
        self.current_project_id = project_id
        self.show_screen(screen, project_id=project_id, generate_demo=generate_demo)

    def open_demo_project(self) -> None:
        projects = self.store.list_projects()
        demo_project = next((project for project in projects if project.id == "project_demo_documental"), None)
        project_id = (
            demo_project.id
            if demo_project is not None
            else self.current_project_id or (projects[0].id if projects else None)
        )
        if project_id is None:
            self.toast("No hay proyecto de ejemplo.", kind="warning")
            return
        # No reescribir escenas: con SQLite persistente no se debe sobrescribir
        # proyectos creados por el usuario ni perder cambios guardados.
        self.open_project(project_id, screen="script", generate_demo=False)

    def toast(self, message: str, kind: str = "info") -> None:
        self.status_label.configure(text=message, text_color=self._kind_color(kind))

    def _kind_color(self, kind: str) -> str:
        return {
            "success": self.theme.success,
            "warning": self.theme.warning,
            "danger": self.theme.danger,
            "accent": self.theme.accent,
            "info": self.theme.info,
        }.get(kind, self.theme.text_muted)

    def on_close(self) -> None:
        self._closing = True
        job_manager = getattr(self, "job_manager", None)
        if job_manager is not None:
            try:
                job_manager.shutdown(timeout=2.0)
            except Exception:
                pass
        for screen in self.screens.values():
            close_screen = getattr(screen, "on_close", None)
            if callable(close_screen):
                try:
                    close_screen()
                except Exception:
                    pass
        try:
            close_store = getattr(self.store, "close", None)
            if callable(close_store):
                close_store()
        finally:
            self.destroy()
