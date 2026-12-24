"""The OS keyring for a process nobody sits at: it answers or refuses at once, and never asks a person."""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import keyring
import keyring.errors
from keyring.backend import KeyringBackend
from keyring.backends import SecretService, macOS
from keyring.compat import properties

from saddlebag.keyring_store import ABSENT, MACOS_NO_DIALOG, SERVICE, open_door
from saddlebag.store import StoreUnavailable

TYPE_CHECKING = False
if TYPE_CHECKING:
    import secretstorage

LOCKED = "the keyring is locked. It opens when somebody signs in at this machine"
WOULD_ASK = "the Keychain would ask a person before it lets this copy of saddlebag in. Run saddlebag device add again for this machine"
DEFAULT_COLLECTION = "/org/freedesktop/secrets/aliases/default"
KEYCHAIN_UNLOCKED = 1


class OpenedByName:
    """Keeps a backend out of the ones keyring picks from. It picks among every subclass of its own backends."""

    @properties.classproperty
    def priority(cls) -> Any:
        raise RuntimeError("only serve opens this keyring")


class QuietSecretService(OpenedByName, SecretService.Keyring):
    """The Secret Service without its unlock dialog and without creating a keyring."""

    def get_preferred_collection(self) -> secretstorage.Collection:
        import secretstorage

        bus = secretstorage.dbus_init()
        try:
            collection = secretstorage.Collection(bus, DEFAULT_COLLECTION)
            locked = collection.is_locked()
        except secretstorage.SecretStorageException as exc:
            bus.close()
            raise StoreUnavailable(LOCKED) from exc
        if locked:
            bus.close()
            raise StoreUnavailable(LOCKED)
        return collection

    def unlock(self, item: secretstorage.Item) -> None:
        if item.is_locked():
            raise StoreUnavailable(LOCKED)


class QuietKeychain(OpenedByName, macOS.Keyring):
    """The Keychain without its dialogs."""

    def __init__(self) -> None:
        import ctypes

        super().__init__()
        self._security = ctypes.CDLL("/System/Library/Frameworks/Security.framework/Security")
        self._security.SecKeychainSetUserInteractionAllowed(ctypes.c_ubyte(0))

    def check_open(self) -> None:
        """StoreUnavailable when the Keychain is locked."""
        import ctypes

        status = ctypes.c_uint32(0)
        failed = self._security.SecKeychainGetStatus(None, ctypes.byref(status))
        if failed or not status.value & KEYCHAIN_UNLOCKED:
            raise StoreUnavailable(LOCKED)

    def _quietly[T](self, call: Callable[[], T]) -> T:
        self.check_open()
        try:
            return call()
        except keyring.errors.KeyringError as exc:
            if exc.__cause__ is not None and MACOS_NO_DIALOG in exc.__cause__.args:
                raise StoreUnavailable(WOULD_ASK) from exc
            raise

    def get_password(self, service: str, username: str) -> str | None:
        return self._quietly(lambda: super(QuietKeychain, self).get_password(service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self._quietly(lambda: super(QuietKeychain, self).set_password(service, username, password))

    def delete_password(self, service: str, username: str) -> None:
        self._quietly(lambda: super(QuietKeychain, self).delete_password(service, username))


@dataclass(frozen=True)
class QuietDoor:
    """The keyring to read from, and why it cannot be read now."""

    backend: KeyringBackend

    def trouble(self) -> str | None:
        try:
            self.backend.get_password(SERVICE, "saddlebag/readable")
        except StoreUnavailable as exc:
            return str(exc)
        except Exception as exc:
            return f"the keyring failed: {exc}"
        return None


def open_quiet_door() -> QuietDoor:
    """The keyring of this session, locked or not, or StoreUnavailable when the machine has none."""
    if sys.platform == "darwin":
        return QuietDoor(QuietKeychain())
    if sys.platform == "win32":
        return QuietDoor(open_door())
    try:
        found = SecretService.Keyring.priority
    except RuntimeError as exc:
        raise StoreUnavailable(ABSENT) from exc
    if not found:
        raise StoreUnavailable(ABSENT)
    return QuietDoor(QuietSecretService())
