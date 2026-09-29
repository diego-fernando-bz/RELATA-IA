from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from relataia.core.models import Project
from relataia.core.project_store import SQLiteProjectStore
from relataia.core.settings_store import SettingsStore, settings_to_dict
from relataia.security import (
    CredentialError,
    CredentialStatus,
    CredentialStore,
    CredentialStoreUnavailableError,
    InvalidCredentialError,
    UnknownProviderError,
    is_secure_backend,
)
from relataia.ui.screens.settings_screen import MASKED_ENTRY, SettingsScreen
from relataia.ui.theme import DARK_THEME

SECRET = "fake-key-do-not-store-123456789"
PROVIDER_SERVICE = {
    "gemini": "RelataIA.Gemini",
    "groq": "RelataIA.Groq",
}
USERNAME = "api-key"


def backend_class(name: str, module: str) -> type:
    return type(name, (), {"__module__": module})


SecureBackend = backend_class("WinVaultKeyring", "keyring.backends.Windows")
NullBackend = backend_class("Keyring", "keyring.backends.null")
PlaintextBackend = backend_class("PlaintextKeyring", "keyrings.alt.file")
FileBackend = backend_class("EncryptedKeyring", "keyring.backends.file")
UnknownBackend = backend_class("CustomKeyring", "example.backend")
ChainedBackend = backend_class("ChainerBackend", "keyring.backends.chainer")


class PasswordDeleteError(Exception):
    """Nombre equivalente al error real de keyring."""


class FakeKeyring:
    def __init__(self, backend: object | None = None) -> None:
        self.backend = backend if backend is not None else SecureBackend()
        self.passwords: dict[tuple[str, str], str] = {}
        self.set_password_calls: list[tuple[str, str, str]] = []
        self.get_password_calls: list[tuple[str, str]] = []
        self.delete_password_calls: list[tuple[str, str]] = []
        self.save_error: Exception | None = None
        self.get_error: Exception | None = None
        self.delete_error: Exception | None = None

    def get_keyring(self) -> object:
        return self.backend

    def set_password(self, service: str, username: str, password: str) -> None:
        self.set_password_calls.append((service, username, password))
        if self.save_error is not None:
            raise self.save_error
        self.passwords[(service, username)] = password

    def get_password(self, service: str, username: str) -> str | None:
        self.get_password_calls.append((service, username))
        if self.get_error is not None:
            raise self.get_error
        return self.passwords.get((service, username))

    def delete_password(self, service: str, username: str) -> None:
        self.delete_password_calls.append((service, username))
        if self.delete_error is not None:
            raise self.delete_error
        if (service, username) not in self.passwords:
            raise PasswordDeleteError("credencial inexistente")
        del self.passwords[(service, username)]


def make_screen(credential_store) -> SettingsScreen:
    """Crea la pantalla sin inicializar Tk, para probar su lógica de UI."""

    screen = object.__new__(SettingsScreen)
    screen.app = mock.Mock()
    screen.app.credential_store = credential_store
    screen.theme = DARK_THEME
    screen._credential_entries = {provider: mock.Mock() for provider in PROVIDER_SERVICE}
    screen._credential_status_labels = {provider: mock.Mock() for provider in PROVIDER_SERVICE}
    screen._credential_show_buttons = {provider: mock.Mock() for provider in PROVIDER_SERVICE}
    screen._credential_save_buttons = {provider: mock.Mock() for provider in PROVIDER_SERVICE}
    screen._credential_delete_buttons = {provider: mock.Mock() for provider in PROVIDER_SERVICE}
    screen._credential_visible = {provider: False for provider in PROVIDER_SERVICE}
    screen._credential_help = mock.Mock()
    screen._credentials_available = False
    return screen


class CredentialStoreTests(unittest.TestCase):
    def test_01_secure_backend_available(self) -> None:
        keyring = FakeKeyring(SecureBackend())
        store = CredentialStore(keyring_module=keyring)

        self.assertTrue(is_secure_backend(SecureBackend()))
        self.assertTrue(store.is_available())

    def test_02_backend_unavailable(self) -> None:
        store = CredentialStore(keyring_module=FakeKeyring(NullBackend()))
        self.assertFalse(store.is_available())

        missing = CredentialStore(keyring_module=mock.Mock())
        missing._keyring = None
        missing._keyring_loaded = True
        self.assertFalse(missing.is_available())

        with self.assertRaises(CredentialStoreUnavailableError):
            missing.save("gemini", SECRET)

    def test_03_plaintext_backend_rejected(self) -> None:
        self.assertFalse(is_secure_backend(PlaintextBackend()))
        self.assertFalse(is_secure_backend(FileBackend()))
        store = CredentialStore(keyring_module=FakeKeyring(PlaintextBackend()))
        self.assertFalse(store.is_available())
        with self.assertRaises(CredentialStoreUnavailableError):
            store.save("gemini", SECRET)
        self.assertEqual(store.get_status("gemini"), CredentialStatus.UNAVAILABLE)

    def test_04_null_backend_rejected(self) -> None:
        self.assertFalse(is_secure_backend(NullBackend()))
        store = CredentialStore(keyring_module=FakeKeyring(NullBackend()))
        self.assertFalse(store.is_available())

    def test_05_unknown_or_chained_backend_rejected(self) -> None:
        self.assertFalse(is_secure_backend(UnknownBackend()))
        self.assertFalse(is_secure_backend(ChainedBackend()))
        store = CredentialStore(keyring_module=FakeKeyring(UnknownBackend()))
        self.assertFalse(store.is_available())

    def test_06_save_key_correctly(self) -> None:
        keyring = FakeKeyring()
        store = CredentialStore(keyring_module=keyring)

        store.save("gemini", f"  {SECRET}  ")

        self.assertEqual(
            keyring.set_password_calls,
            [(PROVIDER_SERVICE["gemini"], USERNAME, SECRET)],
        )
        self.assertEqual(
            keyring.passwords[(PROVIDER_SERVICE["gemini"], USERNAME)],
            SECRET,
        )

    def test_07_empty_key_rejected(self) -> None:
        keyring = FakeKeyring()
        store = CredentialStore(keyring_module=keyring)

        for value in ("", "   ", "\n\t"):
            with self.subTest(value=value):
                with self.assertRaises(InvalidCredentialError):
                    store.save("gemini", value)
        self.assertEqual(keyring.set_password_calls, [])

    def test_08_unknown_provider_rejected(self) -> None:
        keyring = FakeKeyring()
        store = CredentialStore(keyring_module=keyring)

        for provider in ("openai", "", None):
            with self.subTest(provider=provider):
                with self.assertRaises(UnknownProviderError):
                    store.save(provider, SECRET)  # type: ignore[arg-type]
                with self.assertRaises(UnknownProviderError):
                    store.get_status(provider)  # type: ignore[arg-type]
                with self.assertRaises(UnknownProviderError):
                    store.delete(provider)  # type: ignore[arg-type]
        self.assertEqual(keyring.set_password_calls, [])

    def test_09_status_configured(self) -> None:
        keyring = FakeKeyring()
        keyring.passwords[(PROVIDER_SERVICE["gemini"], USERNAME)] = SECRET
        store = CredentialStore(keyring_module=keyring)

        status = store.get_status("gemini")

        self.assertEqual(status, CredentialStatus.CONFIGURED)
        self.assertNotIn(SECRET, str(status))
        self.assertNotIn(SECRET, repr(status))

    def test_10_status_not_configured(self) -> None:
        store = CredentialStore(keyring_module=FakeKeyring())
        self.assertEqual(store.get_status("groq"), CredentialStatus.NOT_CONFIGURED)

    def test_11_delete_existing_credential(self) -> None:
        keyring = FakeKeyring()
        keyring.passwords[(PROVIDER_SERVICE["groq"], USERNAME)] = SECRET
        store = CredentialStore(keyring_module=keyring)

        self.assertTrue(store.delete("groq"))
        self.assertNotIn((PROVIDER_SERVICE["groq"], USERNAME), keyring.passwords)

    def test_12_delete_missing_credential(self) -> None:
        keyring = FakeKeyring()
        store = CredentialStore(keyring_module=keyring)

        self.assertFalse(store.delete("gemini"))
        self.assertEqual(
            keyring.delete_password_calls,
            [(PROVIDER_SERVICE["gemini"], USERNAME)],
        )

    def test_13_keyring_error_on_save(self) -> None:
        keyring = FakeKeyring()
        keyring.save_error = RuntimeError(f"fallo interno con {SECRET}")
        store = CredentialStore(keyring_module=keyring)

        with self.assertLogs("relataia.security.credentials", level="WARNING") as logs:
            with self.assertRaises(CredentialError) as context:
                store.save("gemini", SECRET)

        message = str(context.exception)
        self.assertNotIn(SECRET, message)
        self.assertNotIn(SECRET, "\n".join(logs.output))
        self.assertIsNone(context.exception.__cause__)
        self.assertIsNone(context.exception.__context__)

    def test_14_keyring_error_on_delete(self) -> None:
        keyring = FakeKeyring()
        keyring.delete_error = RuntimeError(f"fallo interno con {SECRET}")
        store = CredentialStore(keyring_module=keyring)

        with self.assertLogs("relataia.security.credentials", level="WARNING") as logs:
            with self.assertRaises(CredentialError) as context:
                store.delete("groq")

        self.assertNotIn(SECRET, str(context.exception))
        self.assertNotIn(SECRET, "\n".join(logs.output))
        self.assertIsNone(context.exception.__cause__)
        self.assertIsNone(context.exception.__context__)

    def test_15_error_messages_never_contain_key(self) -> None:
        keyring = FakeKeyring()
        store = CredentialStore(keyring_module=keyring)

        with self.assertLogs("relataia.security.credentials", level="WARNING") as logs:
            keyring.get_error = RuntimeError(SECRET)
            status = store.get_status("gemini")
            self.assertEqual(status, CredentialStatus.UNAVAILABLE)
            self.assertNotIn(SECRET, str(status))

            keyring.save_error = RuntimeError(SECRET)
            with self.assertRaises(CredentialError) as save_error:
                store.save("gemini", SECRET)
            self.assertNotIn(SECRET, str(save_error.exception))

            keyring.delete_error = RuntimeError(SECRET)
            with self.assertRaises(CredentialError) as delete_error:
                store.delete("gemini")
            self.assertNotIn(SECRET, str(delete_error.exception))

        self.assertNotIn(SECRET, "\n".join(logs.output))

    def test_16_key_not_written_to_settings_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            store = SettingsStore(path)
            store.save(store.load())

            content = path.read_text(encoding="utf-8")
            self.assertNotIn(SECRET, content)
            self.assertNotIn("api_key", content.lower())
            self.assertNotIn("gemini", content.lower())
            self.assertNotIn("groq", content.lower())
            self.assertNotIn("credential", content.lower())
            self.assertFalse(
                any("key" in field or "credential" in field for field in settings_to_dict(store.load()))
            )

    def test_17_key_not_written_to_sqlite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "data" / "relataia.db"
            store = SQLiteProjectStore(db_path)
            try:
                store.save_project(
                    Project(id="project_secure", name="Proyecto seguro", idea="Idea sin claves.")
                )
            finally:
                store.close()

            database_bytes = b"".join(
                path.read_bytes()
                for path in db_path.parent.glob("relataia.db*")
                if path.is_file()
            )
            self.assertNotIn(SECRET.encode("utf-8"), database_bytes)

            with closing(sqlite3.connect(db_path)) as connection:
                for table in ("projects", "scenes"):
                    columns = [
                        row[1]
                        for row in connection.execute(f"PRAGMA table_info({table})")
                    ]
                    self.assertFalse(
                        any(
                            "key" in column.lower() or "credential" in column.lower()
                            for column in columns
                        )
                    )


class SettingsScreenCredentialTests(unittest.TestCase):
    def test_18_screen_does_not_retrieve_stored_keys(self) -> None:
        store = mock.Mock()
        store.is_available.return_value = True
        store.get_status.return_value = CredentialStatus.CONFIGURED
        screen = make_screen(store)

        screen.refresh_credentials()

        self.assertEqual(store.get_status.call_count, 2)
        store.get_password.assert_not_called()
        for entry in screen._credential_entries.values():
            entry.get.assert_not_called()
            entry.insert.assert_not_called()
            entry.delete.assert_not_called()
        for label in screen._credential_status_labels.values():
            text = label.configure.call_args.kwargs["text"]
            self.assertIn("Configurada", text)

    def test_19_field_cleared_and_remasked_after_save(self) -> None:
        store = mock.Mock()
        store.is_available.return_value = True
        store.save.return_value = None
        screen = make_screen(store)
        entry = screen._credential_entries["gemini"]
        entry.get.return_value = SECRET

        screen._save_credential("gemini")

        store.save.assert_called_once_with("gemini", SECRET)
        entry.delete.assert_called_once_with(0, "end")
        entry.configure.assert_any_call(show=MASKED_ENTRY)
        entry.insert.assert_not_called()
        self.assertFalse(screen._credential_visible["gemini"])
        screen._credential_show_buttons["gemini"].configure.assert_any_call(text="Mostrar")
        status_text = screen._credential_status_labels["gemini"].configure.call_args.kwargs["text"]
        self.assertIn("Configurada", status_text)
        screen.app.toast.assert_called()

    def test_20_app_continues_when_backend_unavailable(self) -> None:
        store = CredentialStore(keyring_module=FakeKeyring(NullBackend()))
        screen = make_screen(store)

        screen.refresh_credentials()

        for provider in PROVIDER_SERVICE:
            button = screen._credential_save_buttons[provider]
            button.configure.assert_any_call(state="disabled")
            screen._credential_delete_buttons[provider].configure.assert_any_call(state="disabled")
            status_text = screen._credential_status_labels[provider].configure.call_args.kwargs["text"]
            self.assertIn("Almacén seguro no disponible", status_text)
        screen._credential_help.grid.assert_called()

        screen._credential_entries["gemini"].get.return_value = SECRET
        screen._save_credential("gemini")

        self.assertEqual(store._get_keyring().set_password_calls, [])
        self.assertIn("no está disponible", str(screen.app.toast.call_args))


if __name__ == "__main__":
    unittest.main()
