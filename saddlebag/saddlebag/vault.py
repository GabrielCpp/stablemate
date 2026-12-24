"""The Vault KV v2 store: values in data, metadata in custom_metadata."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Any

from saddlebag.models import META_PREFIX, STORED_FIELDS, Secret, Tag
from saddlebag.store import StoreHealth


class VaultError(RuntimeError):
    """Vault could not be reached or refused the token."""


class VaultStore:
    """A :class:`~saddlebag.store.SecretStore` over one KV v2 mount."""

    kind = "vault"

    def __init__(self, addr: str, token: str, mount: str = "secret", prefix: str = "saddlebag") -> None:
        self.mount = mount
        self.prefix = prefix
        try:
            import hvac
            import hvac.exceptions
            import requests
        except ImportError as exc:
            raise VaultError("hvac is not installed: reinstall saddlebag so hvac is present") from exc
        self._invalid_path: type[Exception] = hvac.exceptions.InvalidPath
        self._client: Any = hvac.Client(url=addr, token=token)
        self._addr = addr
        self._unreachable: type[Exception] = requests.RequestException
        self._refused: type[Exception] = hvac.exceptions.VaultError
        if not self._reach(self.is_authenticated):
            raise VaultError(f"Vault at {addr} rejected the token")

    def _reach[T](self, call: Callable[[], T]) -> T:
        try:
            return call()
        except self._unreachable as exc:
            raise VaultError(f"cannot reach Vault at {self._addr}: {type(exc).__name__}") from exc
        except self._refused as exc:
            raise VaultError(f"Vault at {self._addr} refused: {exc}") from exc

    def trouble(self) -> str | None:
        """Why Vault cannot be read now, or None."""
        try:
            if self._reach(self.is_authenticated):
                return None
        except VaultError as exc:
            return str(exc)
        return f"Vault at {self._addr} no longer accepts the token. Start saddlebag serve again with a new one"

    def lifetime(self) -> Mapping[str, object]:
        """What Vault says of the token's own lifetime."""
        return self._reach(lambda: self._client.auth.token.lookup_self()["data"])

    def renew(self, increment: str | None = None) -> int:
        """Ask Vault for more time. Returns the seconds it gave."""
        return self._reach(lambda: self._client.auth.token.renew_self(increment=increment)["auth"]["lease_duration"])

    def _path(self, name: str) -> str:
        return f"{self.prefix}/{name}"

    def _kv(self) -> Any:
        return self._client.secrets.kv.v2

    def _data(self, name: str) -> dict[str, str]:
        try:
            response = self._kv().read_secret_version(
                path=self._path(name), mount_point=self.mount, raise_on_deleted_version=True
            )
        except self._invalid_path:
            return {}
        return dict(response["data"]["data"])

    def _write_metadata(self, secret: Secret) -> None:
        custom = {
            key: value
            for key, value in (
                ("username", secret.username),
                ("description", secret.description),
                ("var", secret.var),
            )
            if value is not None
        }
        custom["tags"] = json.dumps(sorted(secret.tags))
        custom["metadata"] = json.dumps(dict(sorted(secret.metadata.items())))
        self._kv().update_metadata(path=self._path(secret.name), mount_point=self.mount, custom_metadata=custom)

    def is_authenticated(self) -> bool:
        return bool(self._client.is_authenticated())

    def health(self) -> StoreHealth:
        return StoreHealth("vault", self.is_authenticated())

    def names(self) -> list[str]:
        try:
            response = self._kv().list_secrets(path=self.prefix, mount_point=self.mount)
        except self._invalid_path:
            return []
        return sorted(key for key in response["data"]["keys"] if not key.endswith("/"))

    def get(self, name: str) -> Secret | None:
        try:
            response = self._kv().read_secret_metadata(path=self._path(name), mount_point=self.mount)
        except self._invalid_path:
            return None
        custom = response["data"].get("custom_metadata") or {}
        data = self._data(name)
        return Secret(
            name=name,
            username=custom.get("username"),
            description=custom.get("description"),
            var=custom.get("var"),
            tags=frozenset((k, v) for k, v in json.loads(custom.get("tags", "[]"))),
            fields=frozenset(key for key in STORED_FIELDS if data.get(key)),
            metadata=json.loads(custom.get("metadata", "{}")),
        )

    def create(self, secret: Secret) -> None:
        self._write_metadata(secret)

    def set_value(self, name: str, field: str, value: str) -> None:
        data = self._data(name)
        data[field] = value
        self._kv().create_or_update_secret(path=self._path(name), secret=data, mount_point=self.mount)

    def unset_value(self, name: str, field: str) -> None:
        data = self._data(name)
        if field not in data:
            return
        del data[field]
        self._kv().create_or_update_secret(path=self._path(name), secret=data, mount_point=self.mount)

    def remove(self, name: str) -> None:
        self._kv().delete_metadata_and_all_versions(path=self._path(name), mount_point=self.mount)

    def value(self, name: str, field: str) -> str | None:
        if field == "username":
            secret = self.get(name)
            return secret.username if secret else None
        if field.startswith(META_PREFIX):
            secret = self.get(name)
            return secret.metadata.get(field[len(META_PREFIX) :]) if secret else None
        return self._data(name).get(field) or None

    def retag(self, name: str, tags: frozenset[Tag]) -> None:
        secret = self.get(name)
        if secret is None:
            raise VaultError(f"no such secret: {name}")
        self._write_metadata(replace(secret, tags=tags))

    def set_metadata(self, name: str, metadata: Mapping[str, str]) -> None:
        secret = self.get(name)
        if secret is None:
            raise VaultError(f"no such secret: {name}")
        self._write_metadata(replace(secret, metadata=dict(metadata)))

    def update(self, secret: Secret) -> None:
        if self.get(secret.name) is None:
            raise VaultError(f"no such secret: {secret.name}")
        self._write_metadata(secret)
