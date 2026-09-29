from __future__ import annotations

from dataclasses import fields
from tkinter import messagebox

import customtkinter as ctk

from ...core.settings import AppSettings
from ...core.settings_store import (
    MAX_DURATION_SECONDS,
    MIN_DURATION_SECONDS,
    SUPPORTED_APPEARANCE_MODES,
    SettingsStoreError,
)
from ...security import (
    PROVIDER_LABELS,
    CredentialError,
    CredentialStatus,
    CredentialStoreUnavailableError,
)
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

PROVIDER_OPTIONS = ["Simulado", "Gemini", "Groq", "Pollinations", "Edge TTS", "FFmpeg"]
LANGUAGES = ["es", "en", "pt", "fr", "de", "it"]
ASPECT_RATIOS = ["9:16", "16:9", "1:1", "4:5"]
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
CREDENTIAL_PROVIDERS = (("gemini", "Google Gemini"), ("groq", "Groq"))
MASKED_ENTRY = "•"


class SettingsScreen(BaseScreen):
    """Configuración persistida localmente en ``data/settings.json``."""

    def __init__(self, master: ctk.CTkBaseClass, app, **kwargs) -> None:
        super().__init__(master, app, **kwargs)
        self._credential_entries: dict[str, ctk.CTkEntry] = {}
        self._credential_status_labels: dict[str, StatusPill] = {}
        self._credential_show_buttons: dict[str, ctk.CTkButton] = {}
        self._credential_save_buttons: dict[str, ctk.CTkButton] = {}
        self._credential_delete_buttons: dict[str, ctk.CTkButton] = {}
        self._credential_visible: dict[str, bool] = {}
        self._credentials_available = False
        self.build()
        self.load_settings()

    def on_show(self, **kwargs) -> None:
        super().on_show(**kwargs)
        self.refresh_credentials()

    def build(self) -> None:
        root = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0)
        root.grid(row=0, column=0, sticky="nsew", padx=24, pady=20)
        root.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(root, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        header.grid_columnconfigure(0, weight=1)
        SectionTitle(header, "Configuración", "Ajustes persistentes en data/settings.json. No se envían datos a APIs.", theme=self.theme).grid(row=0, column=0, sticky="ew")
        StatusPill(header, "Sin conexión", kind="accent", theme=self.theme).grid(row=0, column=1, sticky="e")
        self._card_row = 1

        # Apariencia
        appearance = self._card(root, "Apariencia", "Tema visual de la aplicación.")
        self.mode_menu = self._option(appearance, list(SUPPORTED_APPEARANCE_MODES), row=2, col=0)
        self.language_menu = self._option(appearance, LANGUAGES, row=2, col=1)

        # Proyecto
        project_card = self._card(root, "Valores por defecto", "Usados al crear nuevos proyectos.")
        self.style_menu = self._option(project_card, STYLES, row=2, col=0)
        self.aspect_menu = self._option(project_card, ASPECT_RATIOS, row=2, col=1)
        self.duration_entry = self._entry(project_card, row=4, col=0, label="Duración objetivo (segundos)")
        self.voice_entry = self._entry(project_card, row=4, col=1, label="Voz simulada")

        # Proveedores
        providers = self._card(root, "Proveedores externos", "Guiones: Simulado, Gemini o Groq real. Imágenes, voz y render siguen simulados. Las claves se guardan por separado.")
        self.script_provider_menu = self._option(providers, PROVIDER_OPTIONS, row=2, col=0, label="Guiones")
        self.image_provider_menu = self._option(providers, PROVIDER_OPTIONS, row=2, col=1, label="Imágenes")
        self.voice_provider_menu = self._option(providers, PROVIDER_OPTIONS, row=4, col=0, label="Voz")
        self.video_provider_menu = self._option(providers, PROVIDER_OPTIONS, row=4, col=1, label="Render")

        # Salida
        output = self._card(root, "Salida y herramientas", "Rutas locales. FFmpeg se integrará en la fase de render.")
        self.ffmpeg_entry = self._entry(output, row=2, col=0, label="Ruta de FFmpeg")
        self.output_entry = self._entry(output, row=2, col=1, label="Carpeta de salida")

        # Subtítulos y música
        media = self._card(root, "Subtítulos y música", "Preferencias de montaje para la fase de render.")
        self.subtitles_switch = ctk.CTkCheckBox(media, text="Subtítulos animados", font=font(12), text_color=self.theme.text, fg_color=self.theme.accent, hover_color=self.theme.accent_hover, border_color=self.theme.border)
        self.subtitles_switch.grid(row=2, column=0, sticky="w", padx=16, pady=(4, 10))
        self.music_switch = ctk.CTkCheckBox(media, text="Música de fondo", font=font(12), text_color=self.theme.text, fg_color=self.theme.accent, hover_color=self.theme.accent_hover, border_color=self.theme.border)
        self.music_switch.grid(row=2, column=1, sticky="w", padx=16, pady=(4, 10))
        FieldLabel(media, "Volumen de música", theme=self.theme).grid(row=3, column=0, sticky="w", padx=16, pady=(4, 4))
        self.music_slider = ctk.CTkSlider(media, from_=0, to=100, number_of_steps=20, progress_color=self.theme.accent, button_color=self.theme.accent)
        self.music_slider.grid(row=4, column=0, columnspan=2, sticky="ew", padx=16, pady=(0, 14))

        # Credenciales API
        credentials = self._card(
            root,
            "Credenciales API",
            "Guardar una clave API no conecta automáticamente el proveedor. "
            "Gemini/Groq se usan para guiones solo si seleccionas ese proveedor; imágenes, voz y render no.",
        )
        for column, (provider, title) in enumerate(CREDENTIAL_PROVIDERS):
            self._build_credential_block(credentials, provider, title, column)
        self._credential_help = HelperText(
            credentials,
            "El almacén seguro de credenciales no está disponible o no pudo verificarse. "
            "Puedes seguir usando el resto de la aplicación; Guardar y Eliminar están deshabilitados.",
            theme=self.theme,
        )
        self._credential_help.grid(row=3, column=0, columnspan=2, sticky="w", padx=16, pady=(0, 14))
        self._credential_help.grid_remove()

        # Nota de seguridad
        security = Card(root, fg_color=self.theme.accent_ghost, border_color=self.theme.accent_soft, theme=self.theme)
        security.grid(row=99, column=0, sticky="ew", pady=(4, 14))
        ctk.CTkLabel(security, text="Seguridad", font=title_font(13), text_color=self.theme.accent, anchor="w").grid(row=0, column=0, sticky="w", padx=14, pady=(12, 2))
        HelperText(
            security,
            "Las claves API se guardan únicamente en el Administrador de credenciales de Windows. "
            "Nunca se escriben en settings.json, SQLite, logs ni archivos de configuración.",
            theme=self.theme,
        ).grid(row=1, column=0, sticky="w", padx=14, pady=(0, 12))

        actions = ctk.CTkFrame(root, fg_color="transparent")
        actions.grid(row=100, column=0, sticky="e", pady=(0, 18))
        SecondaryButton(actions, "Restablecer", command=self.reset_settings, width=130).grid(row=0, column=0, padx=(0, 8))
        PrimaryButton(actions, "Guardar configuración", image=self.app.icons.accent("check", 16), compound="left", command=self.save_settings, width=190).grid(row=0, column=1)

    def _build_credential_block(self, parent: Card, provider: str, title: str, column: int) -> None:
        frame = ctk.CTkFrame(parent, fg_color=self.theme.surface_alt, corner_radius=10)
        frame.grid(
            row=2,
            column=column,
            sticky="nsew",
            padx=(16 if column == 0 else 8, 8 if column == 0 else 16),
            pady=(0, 8),
        )
        frame.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(frame, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 8))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header, text=title, font=title_font(15), text_color=self.theme.text, anchor="w").grid(
            row=0, column=0, sticky="w"
        )
        status = StatusPill(header, "Comprobando…", kind="muted", theme=self.theme)
        status.grid(row=0, column=1, sticky="e", padx=(8, 0))

        entry = ctk.CTkEntry(
            frame,
            show=MASKED_ENTRY,
            placeholder_text="Introduce la clave API",
            font=font(12),
            fg_color=self.theme.surface,
            border_color=self.theme.border,
            text_color=self.theme.text,
            height=36,
        )
        entry.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 8))

        actions = ctk.CTkFrame(frame, fg_color="transparent")
        actions.grid(row=2, column=0, sticky="w", padx=14, pady=(0, 12))
        show_button = GhostButton(
            actions,
            "Mostrar",
            width=86,
            height=32,
            command=lambda provider=provider: self._toggle_credential_visibility(provider),
        )
        show_button.grid(row=0, column=0, padx=(0, 6))
        save_button = PrimaryButton(
            actions,
            "Guardar",
            width=96,
            height=32,
            command=lambda provider=provider: self._save_credential(provider),
        )
        save_button.grid(row=0, column=1, padx=(0, 6))
        delete_button = SecondaryButton(
            actions,
            "Eliminar",
            width=96,
            height=32,
            command=lambda provider=provider: self._delete_credential(provider),
        )
        delete_button.grid(row=0, column=2)

        self._credential_entries[provider] = entry
        self._credential_status_labels[provider] = status
        self._credential_show_buttons[provider] = show_button
        self._credential_save_buttons[provider] = save_button
        self._credential_delete_buttons[provider] = delete_button
        self._credential_visible[provider] = False

    def refresh_credentials(self) -> None:
        store = getattr(self.app, "credential_store", None)
        if store is None:
            for provider, _ in CREDENTIAL_PROVIDERS:
                self._set_credential_status(provider, CredentialStatus.UNAVAILABLE)
            self._credential_help.grid()
            return

        try:
            available = bool(store.is_available())
        except Exception:
            available = False
        self._credentials_available = available
        any_unavailable = not available

        for provider, _ in CREDENTIAL_PROVIDERS:
            if available:
                try:
                    status = store.get_status(provider)
                except Exception:
                    status = CredentialStatus.UNAVAILABLE
            else:
                status = CredentialStatus.UNAVAILABLE
            self._set_credential_status(provider, status)
            if status == CredentialStatus.UNAVAILABLE:
                any_unavailable = True

        if any_unavailable:
            self._credential_help.grid()
        else:
            self._credential_help.grid_remove()

    def _set_credential_status(self, provider: str, status: CredentialStatus) -> None:
        label = self._credential_status_labels[provider]
        if status == CredentialStatus.CONFIGURED:
            text = "Configurada"
            text_color: str | None = self.theme.success
            fg_color: str | None = self.theme.success_soft
        elif status == CredentialStatus.NOT_CONFIGURED:
            text = "No configurada"
            text_color = self.theme.text_muted
            fg_color = self.theme.surface
        else:
            text = "Almacén seguro no disponible"
            text_color = self.theme.warning
            fg_color = self.theme.warning_soft

        label.configure(text=f"  {text}  ", text_color=text_color, fg_color=fg_color)
        enabled = status != CredentialStatus.UNAVAILABLE
        state = "normal" if enabled else "disabled"
        self._credential_save_buttons[provider].configure(state=state)
        self._credential_delete_buttons[provider].configure(state=state)

    def _save_credential(self, provider: str) -> None:
        entry = self._credential_entries[provider]
        key = entry.get().strip()
        label = PROVIDER_LABELS.get(provider, provider)
        if not key:
            self.app.toast("Introduce una clave API antes de guardar.", kind="warning")
            return

        store = getattr(self.app, "credential_store", None)
        if store is None:
            self._set_credential_status(provider, CredentialStatus.UNAVAILABLE)
            self._credential_help.grid()
            self.app.toast("El almacén seguro de credenciales no está disponible.", kind="warning")
            del key
            return

        try:
            store.save(provider, key)
        except CredentialStoreUnavailableError:
            self._set_credential_status(provider, CredentialStatus.UNAVAILABLE)
            self._credential_help.grid()
            self.app.toast("El almacén seguro de credenciales no está disponible.", kind="warning")
            return
        except CredentialError as exc:
            self.app.toast(str(exc), kind="danger")
            return
        finally:
            del key

        entry.delete(0, "end")
        entry.configure(show=MASKED_ENTRY)
        self._credential_visible[provider] = False
        self._credential_show_buttons[provider].configure(text="Mostrar")
        self._set_credential_status(provider, CredentialStatus.CONFIGURED)
        self.app.toast(f"Credencial de {label} guardada de forma segura.", kind="success")

    def _delete_credential(self, provider: str) -> None:
        label = PROVIDER_LABELS.get(provider, provider)
        if not messagebox.askyesno(
            "Eliminar credencial",
            f"¿Eliminar la credencial de {label} del Administrador de credenciales de Windows?",
        ):
            return

        store = getattr(self.app, "credential_store", None)
        if store is None:
            self._set_credential_status(provider, CredentialStatus.UNAVAILABLE)
            self._credential_help.grid()
            self.app.toast("El almacén seguro de credenciales no está disponible.", kind="warning")
            return

        try:
            deleted = store.delete(provider)
        except CredentialStoreUnavailableError:
            self._set_credential_status(provider, CredentialStatus.UNAVAILABLE)
            self._credential_help.grid()
            self.app.toast("El almacén seguro de credenciales no está disponible.", kind="warning")
            return
        except CredentialError as exc:
            self.app.toast(str(exc), kind="danger")
            return

        entry = self._credential_entries[provider]
        entry.delete(0, "end")
        entry.configure(show=MASKED_ENTRY)
        self._credential_visible[provider] = False
        self._credential_show_buttons[provider].configure(text="Mostrar")
        self._set_credential_status(provider, CredentialStatus.NOT_CONFIGURED)
        if deleted:
            self.app.toast(f"Credencial de {label} eliminada.", kind="success")
        else:
            self.app.toast(f"No había una credencial de {label} guardada.", kind="info")

    def _toggle_credential_visibility(self, provider: str) -> None:
        entry = self._credential_entries[provider]
        visible = not self._credential_visible.get(provider, False)
        entry.configure(show="" if visible else MASKED_ENTRY)
        self._credential_visible[provider] = visible
        self._credential_show_buttons[provider].configure(text="Ocultar" if visible else "Mostrar")

    def _card(self, parent, title: str, subtitle: str) -> Card:
        card = Card(parent, theme=self.theme)
        self._card_row += 1
        card.grid(row=self._card_row, column=0, sticky="ew", pady=7)
        card.grid_columnconfigure(0, weight=1)
        card.grid_columnconfigure(1, weight=1)
        SectionTitle(card, title, subtitle, theme=self.theme).grid(row=0, column=0, columnspan=2, sticky="ew", padx=16, pady=(14, 10))
        return card

    def _option(self, parent, values: list[str], *, row: int, col: int, label: str | None = None) -> ctk.CTkOptionMenu:
        if label:
            FieldLabel(parent, label, theme=self.theme).grid(row=row - 1, column=col, sticky="w", padx=16, pady=(4, 4))
        menu = ctk.CTkOptionMenu(
            parent,
            values=values,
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
        menu.grid(row=row, column=col, sticky="ew", padx=(16 if col == 0 else 8, 16 if col == 1 else 8), pady=(0, 12))
        return menu

    def _entry(self, parent, *, row: int, col: int, label: str) -> ctk.CTkEntry:
        FieldLabel(parent, label, theme=self.theme).grid(row=row - 1, column=col, sticky="w", padx=16, pady=(4, 4))
        entry = ctk.CTkEntry(
            parent,
            font=font(12),
            fg_color=self.theme.surface_alt,
            border_color=self.theme.border,
            text_color=self.theme.text,
            height=36,
        )
        entry.grid(row=row, column=col, sticky="ew", padx=(16 if col == 0 else 8, 16 if col == 1 else 8), pady=(0, 12))
        return entry

    def load_settings(self) -> None:
        s = self.app.settings
        self.mode_menu.set(s.appearance_mode if s.appearance_mode in SUPPORTED_APPEARANCE_MODES else "Dark")
        self.language_menu.set(s.language)
        self.style_menu.set(s.default_style if s.default_style in STYLES else STYLES[0])
        self.aspect_menu.set(s.default_aspect_ratio if s.default_aspect_ratio in ASPECT_RATIOS else "9:16")
        self._set_entry(self.duration_entry, str(s.default_duration_seconds))
        self._set_entry(self.voice_entry, s.voice_id)
        self.script_provider_menu.set(s.script_provider if s.script_provider in PROVIDER_OPTIONS else "Simulado")
        self.image_provider_menu.set(s.image_provider if s.image_provider in PROVIDER_OPTIONS else "Simulado")
        self.voice_provider_menu.set(s.voice_provider if s.voice_provider in PROVIDER_OPTIONS else "Simulado")
        self.video_provider_menu.set(s.video_renderer if s.video_renderer in PROVIDER_OPTIONS else "Simulado")
        self._set_entry(self.ffmpeg_entry, s.ffmpeg_path)
        self._set_entry(self.output_entry, s.output_dir)
        self.subtitles_switch.select() if s.subtitles_enabled else self.subtitles_switch.deselect()
        self.music_switch.select() if s.music_enabled else self.music_switch.deselect()
        self.music_slider.set(int(s.music_volume * 100))

    def save_settings(self) -> None:
        duration_text = self.duration_entry.get().strip()
        try:
            duration = int(duration_text)
        except ValueError:
            self.app.toast(
                "Duración inválida: escribe un número entero de segundos.",
                kind="warning",
            )
            return
        if not MIN_DURATION_SECONDS <= duration <= MAX_DURATION_SECONDS:
            self.app.toast(
                f"La duración debe estar entre {MIN_DURATION_SECONDS} y "
                f"{MAX_DURATION_SECONDS} segundos.",
                kind="warning",
            )
            return

        output_dir = self.output_entry.get().strip()
        ffmpeg_path = self.ffmpeg_entry.get().strip()
        if not output_dir:
            self.app.toast("La carpeta de salida no puede estar vacía.", kind="warning")
            return
        if not ffmpeg_path:
            self.app.toast("La ruta de FFmpeg no puede estar vacía.", kind="warning")
            return

        # Se construye una copia; app.settings solo cambia si el guardado real
        # en disco tiene éxito. Así se conserva la misma referencia.
        candidate = AppSettings(**{field.name: getattr(self.app.settings, field.name) for field in fields(AppSettings)})
        candidate.appearance_mode = self.mode_menu.get()
        candidate.language = self.language_menu.get()
        candidate.default_style = self.style_menu.get()
        candidate.default_aspect_ratio = self.aspect_menu.get()
        candidate.default_duration_seconds = duration
        candidate.voice_id = self.voice_entry.get().strip() or "mock-narrator"
        candidate.script_provider = self.script_provider_menu.get()
        candidate.image_provider = self.image_provider_menu.get()
        candidate.voice_provider = self.voice_provider_menu.get()
        candidate.video_renderer = self.video_provider_menu.get()
        candidate.ffmpeg_path = ffmpeg_path
        candidate.output_dir = output_dir
        candidate.subtitles_enabled = bool(self.subtitles_switch.get())
        candidate.music_enabled = bool(self.music_switch.get())
        candidate.music_volume = min(1.0, max(0.0, float(self.music_slider.get()) / 100.0))

        try:
            self.app.settings_store.save(candidate)
        except SettingsStoreError as exc:
            self.app.toast(f"No se pudo guardar la configuración: {exc}", kind="danger")
            return

        for field in fields(AppSettings):
            setattr(self.app.settings, field.name, getattr(candidate, field.name))
        ctk.set_appearance_mode(self.app.settings.appearance_mode)
        self.app.toast("Configuración guardada en data/settings.json.", kind="success")

    def reset_settings(self) -> None:
        defaults = self.app.settings_store.reset()
        for field in fields(AppSettings):
            setattr(self.app.settings, field.name, getattr(defaults, field.name))
        self.load_settings()
        ctk.set_appearance_mode(self.app.settings.appearance_mode)
        self.app.toast("Configuración restablecida. Pulsa Guardar para conservarla.", kind="info")

    def _set_entry(self, entry: ctk.CTkEntry, value: str) -> None:
        entry.delete(0, "end")
        entry.insert(0, value)
