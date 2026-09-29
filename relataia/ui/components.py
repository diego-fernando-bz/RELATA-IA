from __future__ import annotations

import customtkinter as ctk

from .theme import DARK_THEME, Theme


def font(size: int = 14, weight: str = "normal", family: str | None = None) -> ctk.CTkFont:
    return ctk.CTkFont(family=family or DARK_THEME.font_family, size=size, weight=weight)


def title_font(size: int = 18) -> ctk.CTkFont:
    return ctk.CTkFont(family=DARK_THEME.font_title_family, size=size, weight="bold")


class Card(ctk.CTkFrame):
    def __init__(self, master: ctk.CTkBaseClass, *, theme: Theme = DARK_THEME, **kwargs) -> None:
        super().__init__(
            master,
            fg_color=kwargs.pop("fg_color", theme.surface),
            border_color=kwargs.pop("border_color", theme.border),
            border_width=kwargs.pop("border_width", 1),
            corner_radius=kwargs.pop("corner_radius", theme.radius),
            **kwargs,
        )


class SectionTitle(ctk.CTkFrame):
    def __init__(
        self,
        master: ctk.CTkBaseClass,
        title: str,
        subtitle: str | None = None,
        *,
        theme: Theme = DARK_THEME,
        right_widget_factory=None,
        **kwargs,
    ) -> None:
        super().__init__(master, fg_color="transparent", **kwargs)
        self.grid_columnconfigure(0, weight=1)

        title_label = ctk.CTkLabel(
            self,
            text=title,
            font=title_font(18),
            text_color=theme.text,
            anchor="w",
        )
        title_label.grid(row=0, column=0, sticky="w")

        if subtitle:
            subtitle_label = ctk.CTkLabel(
                self,
                text=subtitle,
                font=font(12),
                text_color=theme.text_muted,
                anchor="w",
                justify="left",
                wraplength=760,
            )
            subtitle_label.grid(row=1, column=0, sticky="w", pady=(2, 0))

        if right_widget_factory is not None:
            right = right_widget_factory(self)
            right.grid(row=0, column=1, rowspan=2, sticky="e", padx=(12, 0))


class StatusPill(ctk.CTkLabel):
    def __init__(self, master: ctk.CTkBaseClass, text: str, *, kind: str = "info", theme: Theme = DARK_THEME, **kwargs) -> None:
        colors = {
            "success": (theme.success, theme.success_soft),
            "warning": (theme.warning, theme.warning_soft),
            "danger": (theme.danger, theme.danger_soft),
            "accent": (theme.accent, theme.accent_soft),
            "info": (theme.info, theme.info_soft),
            "muted": (theme.text_muted, theme.surface_alt),
        }
        text_color, fg_color = colors.get(kind, colors["info"])
        super().__init__(
            master,
            text=f"  {text}  ",
            font=font(11, "bold"),
            text_color=text_color,
            fg_color=fg_color,
            corner_radius=999,
            **kwargs,
        )


class FieldLabel(ctk.CTkLabel):
    def __init__(self, master: ctk.CTkBaseClass, text: str, *, theme: Theme = DARK_THEME, **kwargs) -> None:
        super().__init__(
            master,
            text=text,
            font=font(12, "bold"),
            text_color=theme.text_muted,
            anchor="w",
            **kwargs,
        )


class HelperText(ctk.CTkLabel):
    def __init__(self, master: ctk.CTkBaseClass, text: str, *, theme: Theme = DARK_THEME, **kwargs) -> None:
        super().__init__(
            master,
            text=text,
            font=font(11),
            text_color=theme.text_subtle,
            anchor="w",
            justify="left",
            wraplength=760,
            **kwargs,
        )


class PrimaryButton(ctk.CTkButton):
    def __init__(self, master: ctk.CTkBaseClass, text: str, *, theme: Theme = DARK_THEME, **kwargs) -> None:
        super().__init__(
            master,
            text=text,
            font=font(13, "bold"),
            fg_color=theme.accent,
            hover_color=theme.accent_hover,
            text_color=theme.on_accent,
            corner_radius=10,
            height=kwargs.pop("height", 40),
            **kwargs,
        )


class SecondaryButton(ctk.CTkButton):
    def __init__(self, master: ctk.CTkBaseClass, text: str, *, theme: Theme = DARK_THEME, **kwargs) -> None:
        super().__init__(
            master,
            text=text,
            font=font(13),
            fg_color=theme.surface_alt,
            hover_color=theme.panel_hover,
            border_color=theme.border,
            border_width=1,
            text_color=theme.text,
            corner_radius=10,
            height=kwargs.pop("height", 40),
            **kwargs,
        )


class GhostButton(ctk.CTkButton):
    def __init__(self, master: ctk.CTkBaseClass, text: str, *, theme: Theme = DARK_THEME, **kwargs) -> None:
        super().__init__(
            master,
            text=text,
            font=font(13),
            fg_color="transparent",
            hover_color=theme.panel_hover,
            text_color=theme.text_muted,
            corner_radius=10,
            height=kwargs.pop("height", 38),
            **kwargs,
        )


class IconButton(ctk.CTkButton):
    def __init__(self, master: ctk.CTkBaseClass, *, theme: Theme = DARK_THEME, **kwargs) -> None:
        super().__init__(
            master,
            text=kwargs.pop("text", ""),
            fg_color=kwargs.pop("fg_color", "transparent"),
            hover_color=kwargs.pop("hover_color", theme.panel_hover),
            text_color=kwargs.pop("text_color", theme.text_muted),
            corner_radius=10,
            width=kwargs.pop("width", 38),
            height=kwargs.pop("height", 38),
            **kwargs,
        )


class StatCard(Card):
    def __init__(self, master: ctk.CTkBaseClass, title: str, value: str, hint: str, *, theme: Theme = DARK_THEME, **kwargs) -> None:
        super().__init__(master, theme=theme, **kwargs)
        self.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(self, text=title, font=font(12), text_color=theme.text_muted, anchor="w").grid(
            row=0, column=0, sticky="w", padx=16, pady=(14, 0)
        )
        self.value_label = ctk.CTkLabel(self, text=value, font=title_font(24), text_color=theme.text, anchor="w")
        self.value_label.grid(row=1, column=0, sticky="w", padx=16, pady=(2, 0))
        ctk.CTkLabel(self, text=hint, font=font(11), text_color=theme.text_subtle, anchor="w").grid(
            row=2, column=0, sticky="w", padx=16, pady=(2, 14)
        )

    def set_value(self, value: str) -> None:
        self.value_label.configure(text=value)


class EmptyState(Card):
    def __init__(self, master: ctk.CTkBaseClass, title: str, message: str, *, theme: Theme = DARK_THEME, **kwargs) -> None:
        super().__init__(master, theme=theme, **kwargs)
        self.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(self, text=title, font=title_font(16), text_color=theme.text, anchor="center").grid(
            row=0, column=0, sticky="ew", padx=18, pady=(18, 4)
        )
        ctk.CTkLabel(
            self,
            text=message,
            font=font(12),
            text_color=theme.text_muted,
            anchor="center",
            justify="center",
            wraplength=520,
        ).grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 18))
