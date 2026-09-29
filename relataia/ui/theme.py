from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    """Paleta visual RelataIA.

    Azul profundo + negro + azul eléctrico. Los colores están centralizados
    para poder evolucionar la marca sin reescribir pantallas.
    """

    window_bg: str = "#060A12"
    sidebar_bg: str = "#08111F"
    surface: str = "#0D1624"
    surface_alt: str = "#111D2E"
    panel: str = "#152238"
    panel_hover: str = "#1B2B44"
    border: str = "#22324A"
    border_strong: str = "#314765"

    accent: str = "#00E5FF"
    accent_hover: str = "#33ECFF"
    accent_pressed: str = "#00BFD8"
    accent_soft: str = "#0C4250"
    accent_ghost: str = "#102B3A"
    on_accent: str = "#001418"

    text: str = "#F4F7FB"
    text_muted: str = "#9AA9BC"
    text_subtle: str = "#6E7E93"
    text_disabled: str = "#4E5D72"

    danger: str = "#FF5C7A"
    danger_soft: str = "#3A1824"
    success: str = "#37D67A"
    success_soft: str = "#123222"
    warning: str = "#FFB84D"
    warning_soft: str = "#3A2A14"
    info: str = "#5AA7FF"
    info_soft: str = "#122544"

    font_family: str = "Segoe UI"
    font_title_family: str = "Segoe UI Semibold"
    radius: int = 12
    sidebar_width: int = 248
    topbar_height: int = 68
    statusbar_height: int = 34


DARK_THEME = Theme()
