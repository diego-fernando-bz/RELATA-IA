from __future__ import annotations

from typing import TYPE_CHECKING

import customtkinter as ctk

from ..theme import DARK_THEME, Theme

if TYPE_CHECKING:
    from ...app import RelataIAApp


class BaseScreen(ctk.CTkFrame):
    """Base común para pantallas."""

    def __init__(self, master: ctk.CTkBaseClass, app: "RelataIAApp", *, theme: Theme = DARK_THEME, **kwargs) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)
        self.app = app
        self.theme = theme
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

    def on_show(self, **kwargs) -> None:
        """Hook llamado al mostrar la pantalla."""
        return None

    def on_close(self) -> None:
        """Hook para cancelar callbacks antes de destruir la aplicación."""
        return None
