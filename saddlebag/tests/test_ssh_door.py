"""The quiet keyring backends are opened by name, and never offered to a command that asks the system for its keyring."""

from __future__ import annotations

import pytest
from keyring.backend import KeyringBackend

from saddlebag.ssh.door import QuietKeychain, QuietSecretService


@pytest.mark.parametrize("quiet", [QuietKeychain, QuietSecretService])
def test_keyring_never_picks_a_quiet_backend_by_itself(quiet: type[KeyringBackend]) -> None:
    assert quiet not in set(KeyringBackend.get_viable_backends())
