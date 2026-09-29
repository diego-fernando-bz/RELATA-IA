from __future__ import annotations

import customtkinter as ctk

from ...core.models import Project
from ..components import (
    Card,
    EmptyState,
    GhostButton,
    HelperText,
    PrimaryButton,
    SecondaryButton,
    SectionTitle,
    StatCard,
    StatusPill,
    font,
    title_font,
)
from .base import BaseScreen


class DashboardScreen(BaseScreen):
    """Pantalla inicial con proyectos simulados."""

    def __init__(self, master: ctk.CTkBaseClass, app, **kwargs) -> None:
        super().__init__(master, app, **kwargs)
        self._projects_container: ctk.CTkScrollableFrame | None = None
        self.build()
        self.refresh()

    def build(self) -> None:
        root = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0)
        root.grid(row=0, column=0, sticky="nsew", padx=24, pady=20)
        root.grid_columnconfigure(0, weight=1)

        SectionTitle(
            root,
            "Panel de proyectos",
            "Crea un video documental desde una idea. Fase 1 usa datos simulados y no llama a APIs ni renderiza videos reales.",
            theme=self.theme,
        ).grid(row=0, column=0, sticky="ew", pady=(0, 16))

        actions = ctk.CTkFrame(root, fg_color="transparent")
        actions.grid(row=1, column=0, sticky="ew", pady=(0, 18))
        actions.grid_columnconfigure(0, weight=1)

        left = ctk.CTkFrame(actions, fg_color="transparent")
        left.grid(row=0, column=0, sticky="w")
        PrimaryButton(
            left,
            "Nuevo proyecto",
            image=self.app.icons.accent("plus", 18),
            compound="left",
            command=lambda: self.app.show_screen("wizard"),
            width=170,
        ).grid(row=0, column=0, sticky="w")
        SecondaryButton(
            left,
            "Proyecto de ejemplo",
            image=self.app.icons.icon("sparkle", 18),
            compound="left",
            command=self.app.open_demo_project,
            width=170,
        ).grid(row=0, column=1, sticky="w", padx=(10, 0))

        hint = HelperText(actions, "Los datos son locales y temporales en esta fase.", theme=self.theme)
        hint.grid(row=0, column=1, sticky="e")

        stats = ctk.CTkFrame(root, fg_color="transparent")
        stats.grid(row=2, column=0, sticky="ew", pady=(0, 18))
        for column in range(4):
            stats.grid_columnconfigure(column, weight=1, uniform="stats")

        self.stat_projects = StatCard(stats, "Proyectos", "0", "Guardados en memoria", theme=self.theme)
        self.stat_projects.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.stat_drafts = StatCard(stats, "Borradores", "0", "Sin conectar APIs", theme=self.theme)
        self.stat_drafts.grid(row=0, column=1, sticky="nsew", padx=4)
        self.stat_completed = StatCard(stats, "Completados", "0", "Exportación simulada", theme=self.theme)
        self.stat_completed.grid(row=0, column=2, sticky="nsew", padx=4)
        self.stat_scenes = StatCard(stats, "Escenas", "0", "En todos los proyectos", theme=self.theme)
        self.stat_scenes.grid(row=0, column=3, sticky="nsew", padx=(8, 0))

        header = ctk.CTkFrame(root, fg_color="transparent")
        header.grid(row=3, column=0, sticky="ew", pady=(0, 10))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header, text="Proyectos recientes", font=title_font(16), text_color=self.theme.text, anchor="w").grid(
            row=0, column=0, sticky="w"
        )
        GhostButton(header, "Actualizar", image=self.app.icons.icon("refresh", 16), compound="left", command=self.refresh, width=110).grid(
            row=0, column=1, sticky="e"
        )

        self._projects_container = ctk.CTkFrame(root, fg_color="transparent")
        self._projects_container.grid(row=4, column=0, sticky="nsew")
        self._projects_container.grid_columnconfigure(0, weight=1)

    def refresh(self) -> None:
        projects = self.app.store.list_projects()
        self._update_stats(projects)
        self._render_projects(projects)

    def _update_stats(self, projects: list[Project]) -> None:
        total_scenes = sum(len(project.scenes) for project in projects)
        completed = sum(1 for project in projects if project.status == "completado")
        drafts = sum(1 for project in projects if project.status != "completado")
        self.stat_projects.set_value(str(len(projects)))
        self.stat_drafts.set_value(str(drafts))
        self.stat_completed.set_value(str(completed))
        self.stat_scenes.set_value(str(total_scenes))

    def _render_projects(self, projects: list[Project]) -> None:
        if self._projects_container is None:
            return
        for child in self._projects_container.winfo_children():
            child.destroy()

        if not projects:
            EmptyState(
                self._projects_container,
                "Aún no hay proyectos",
                "Crea tu primer proyecto para probar el recorrido completo con datos de ejemplo.",
                theme=self.theme,
            ).grid(row=0, column=0, sticky="ew", pady=8)
            return

        for row, project in enumerate(projects):
            self._render_project_card(self._projects_container, project, row)

    def _render_project_card(self, parent: ctk.CTkFrame, project: Project, row: int) -> None:
        card = Card(parent, theme=self.theme)
        card.grid(row=row, column=0, sticky="ew", pady=6)
        card.grid_columnconfigure(0, weight=1)

        text_col = ctk.CTkFrame(card, fg_color="transparent")
        text_col.grid(row=0, column=0, sticky="nsew", padx=16, pady=14)
        text_col.grid_columnconfigure(0, weight=1)

        title_row = ctk.CTkFrame(text_col, fg_color="transparent")
        title_row.grid(row=0, column=0, sticky="ew")
        title_row.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(title_row, text=project.name, font=title_font(15), text_color=self.theme.text, anchor="w").grid(
            row=0, column=0, sticky="w"
        )
        StatusPill(title_row, self._status_label(project.status), kind=self._status_kind(project.status), theme=self.theme).grid(
            row=0, column=1, sticky="e"
        )

        ctk.CTkLabel(
            text_col,
            text=project.idea,
            font=font(12),
            text_color=self.theme.text_muted,
            anchor="w",
            justify="left",
            wraplength=760,
        ).grid(row=1, column=0, sticky="w", pady=(4, 0))

        meta = (
            f"{len(project.scenes)} escenas · {project.duration_seconds}s objetivo · "
            f"{project.aspect_ratio} · {project.style} · actualizado {project.updated_at[:16].replace('T', ' ')}"
        )
        ctk.CTkLabel(text_col, text=meta, font=font(11), text_color=self.theme.text_subtle, anchor="w").grid(
            row=2, column=0, sticky="w", pady=(6, 0)
        )

        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=0, column=1, sticky="e", padx=(8, 14), pady=14)
        PrimaryButton(
            actions,
            "Abrir",
            image=self.app.icons.accent("chevron-right", 16),
            compound="right",
            command=lambda p=project: self.app.open_project(p.id),
            width=110,
            height=36,
        ).grid(row=0, column=0, sticky="e", pady=(0, 6))
        SecondaryButton(
            actions,
            "Guion",
            image=self.app.icons.icon("script", 16),
            compound="left",
            command=lambda p=project: self.app.open_project(p.id, screen="script"),
            width=110,
            height=34,
        ).grid(row=1, column=0, sticky="e")

    def _status_label(self, status: str) -> str:
        return {
            "borrador": "Borrador",
            "guion": "Guion",
            "storyboard": "Storyboard",
            "voz": "Voz",
            "render": "Render",
            "completado": "Completado",
            "simulado": "Simulado",
        }.get(status, status.capitalize())

    def _status_kind(self, status: str) -> str:
        if status == "completado":
            return "success"
        if status in {"render", "voz", "simulado"}:
            return "accent"
        if status == "borrador":
            return "muted"
        return "info"
