"""A journey takes the secret store from a desktop app and gives it back."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from ostler.book.desktop import Desktop
from ostler.book.desktopsession import session_of
from ostler.book.desktopsession.mac import MacSession
from ostler.book.desktopsession.windows import WindowsSession
from ostler.book.errors import BookError as DriverError
from ostler.servicebook import lock, unlock
from ostler.servicebook.loading import BookError
from ostler.servicebook.play import Player
from ostler.servicebook.report import Report
from ostler.servicebook.stack import Part, Stack
from servicebook_desk import alone, lay_typed

FILES = {
    "shared/__init__.py": "format = 1\n",
    "keeper/service.py": (
        "from ostler.servicebook import Entry, Service\n"
        "service = Service('keeper', format=1, about='Keeps.', app='keeper', entries=("
        "Entry('window', 'desktop', address='keeper'), Entry('bare', 'desktop', address='bare'), Entry('api', 'http', address='keeper')))\n"
    ),
}


class Shelf(Stack):
    def behind(self, address: str) -> Part:
        return Part(address, address, "")

    def launch(self, name: str) -> dict[str, Any]:
        return {"keyring": name == "keeper"}


class Held:
    def __init__(self) -> None:
        self.done: list[str] = []

    def lock(self) -> None:
        self.done.append("lock")

    def unlock(self) -> None:
        self.done.append("unlock")


@pytest.fixture
def played(tmp_path: Path) -> Iterator[tuple[Player, Any, Held]]:
    with alone():
        library = lay_typed(tmp_path, "lockwork", FILES)
        book = library.book("services.lockwork.keeper")
        stack = Shelf(tmp_path / "stack.yml", {}, tmp_path)
        player = Player(library, stack, Report("services.lockwork.keeper", "local", lambda _: None))
        held = Held()
        player.pages = SimpleNamespace(window=lambda account: SimpleNamespace(page=held), open_for={})
        yield player, book, held


def test_a_journey_locks_and_unlocks_and_its_end_unlocks(played: Any) -> None:
    player, book, held = played

    player.entries.act(book, lock("window"))
    player.entries.act(book, unlock("window"))
    player.entries.act(book, lock("window"))
    player.entries.start_all()
    player.entries.start_all()

    assert held.done == ["lock", "unlock", "lock", "unlock"]


@pytest.mark.parametrize(("entry", "told"), [("api", "is a http"), ("bare", "keeps no keyring")])
def test_only_a_desktop_entry_with_a_keyring_is_locked(played: Any, entry: str, told: str) -> None:
    player, book, held = played

    with pytest.raises(BookError, match=told):
        player.entries.act(book, lock(entry))

    assert held.done == []


def test_unlock_names_a_store_a_step_locked(played: Any) -> None:
    player, book, _ = played

    with pytest.raises(BookError, match="no step locked"):
        player.entries.act(book, unlock("window"))


def test_a_journey_step_of_another_book_is_refused(played: Any) -> None:
    player, _, _ = played

    with pytest.raises(BookError, match="lock and unlock"):
        player.perform(lock("window"))


@pytest.mark.parametrize("system", [MacSession, WindowsSession])
def test_a_system_with_one_store_for_everyone_says_it_cannot_be_locked(system: type[Any], tmp_path: Path) -> None:
    session = system(tmp_path, log=cast(Any, None), until=cast(Any, None))

    with pytest.raises(DriverError, match="cannot be locked for one app"):
        session.lock_secrets()


@pytest.fixture
def window(tmp_path: Path) -> Iterator[Desktop]:
    missing = session_of()(tmp_path, lambda name: (tmp_path / name).open("ab"), lambda holds, failed: holds(), keyring=True).missing()
    missing += [] if shutil.which("secret-tool") else ["secret-tool (libsecret-tools)"]
    if missing:
        pytest.skip(", ".join(missing))
    desktop = Desktop(("app",), keyring=True, timeout=30.0)
    desktop.start()
    try:
        desktop.home = desktop.fresh_home()
        desktop.opened_session().open_secrets(desktop.home)
        yield desktop
    finally:
        desktop.stop()


def secret(window: Desktop, verb: str, *more: str) -> subprocess.CompletedProcess[str]:
    label = ["--label=kept"] if verb == "store" else []
    return subprocess.run(["secret-tool", verb, *label, "app", "keeper", *more], env=window.opened_session().env, input="s3same",
                          capture_output=True, text=True, timeout=10, check=False)


def test_a_locked_store_fails_every_try_and_an_unlocked_one_holds_what_it_held(window: Desktop) -> None:
    assert secret(window, "store").returncode == 0

    window.lock()

    assert [secret(window, verb).returncode != 0 for verb in ("lookup", "store", "clear")] == [True, True, True]
    assert secret(window, "lookup").stdout == ""

    window.unlock()

    assert secret(window, "lookup").stdout == "s3same"


def test_an_app_started_new_stays_locked(window: Desktop) -> None:
    window.lock()

    window.clear()
    window.home = window.fresh_home()
    window.opened_session().open_secrets(window.home)

    assert secret(window, "store").returncode != 0
