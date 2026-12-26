"""A service or an app that prints a secret of the play is told, and the finding does not print it again."""

from __future__ import annotations

import base64
from pathlib import Path

import pytest
from ostler.book.desktop import Component
from ostler.servicebook.leaking import leaked
from ostler.servicebook.loading import Library
from ostler.servicebook.pages import Pages
from ostler.servicebook.play import Player
from ostler.servicebook.probes import Probes
from ostler.servicebook.report import Report
from ostler.servicebook.windows import Window
from servicebook_desk import MODULE, Notes, alone, desk_stack, lay, served

SECRET = "s3cr3t-t0ken"


class Typing(Pages):
    def printed(self) -> str:
        return "opened\nsigning in with typed-secret\n"

    def hidden(self) -> set[str]:
        return {"typed-secret"}


def found_in(root: Path, printed: str, pages: type[Pages] = Pages) -> list[str]:
    lay(root)
    with alone(), served(Notes()) as address:
        library = Library(root)
        stack = desk_stack(root, address)
        stack.kept_secret, stack.container_printed = {"API_KEY": SECRET}, printed
        report = Report(MODULE, "local", lambda _: None)
        player = Player(library, stack, report)
        Probes(player, pages(player), library.book(MODULE), only=("NoSuchElement",)).play()
    return [each.text() for each in report.findings]


def test_a_secret_in_the_log_of_a_service_is_told_and_not_written(tmp_path: Path) -> None:
    told = "\n".join(found_in(tmp_path, f"started\ncalling with key={SECRET}\n"))

    assert "notes printed the stack's secret API_KEY" in told
    assert SECRET not in told


def test_a_log_with_no_secret_is_quiet(tmp_path: Path) -> None:
    assert found_in(tmp_path, "started\nanswered 200\n") == []


def test_a_text_typed_into_a_secret_field_and_printed_by_the_app_is_told(tmp_path: Path) -> None:
    told = "\n".join(found_in(tmp_path, "started\n", Typing))

    assert "the app printed a text typed into a secret field" in told
    assert "typed-secret" not in told


class Keeping(Typing):
    def printed(self) -> str:
        return ""

    def wrote(self) -> str:
        return '{"email": "ann@acme.test", "token": "typed-secret"}'


def test_a_text_typed_into_a_secret_field_and_kept_in_a_file_is_told(tmp_path: Path) -> None:
    told = "\n".join(found_in(tmp_path, "started\n", Keeping))

    assert "a file of the app holds a text typed into a secret field" in told
    assert "typed-secret" not in told


def test_the_files_of_every_home_the_play_gave_the_app_are_read(tmp_path: Path) -> None:
    window = Window(("notes",))
    window.root = tmp_path
    for home, text in (("home-a", "first"), ("home-b", "second")):
        (tmp_path / home / "config").mkdir(parents=True)
        (tmp_path / home / "config" / "kept.json").write_text(text)
    (tmp_path / "home-b" / "link").symlink_to(tmp_path / "home-b" / "config" / "kept.json")

    assert sorted(window.wrote().split()) == ["first", "second"]


@pytest.mark.parametrize("person", ["a@acme.test", "ab@acme.test", "abc@acme.test"])
@pytest.mark.parametrize("after", ["", "x", "xy"])
def test_a_secret_inside_a_basic_header_is_told(person: str, after: str) -> None:
    header = base64.b64encode(f"{person}:{SECRET}{after}".encode()).decode()

    assert leaked(f"Authorization: Basic {header}", {SECRET: "the key"}) == ["the key"]


def test_a_text_too_short_to_tell_from_a_word_is_let_past() -> None:
    assert leaked("a note is open", {"open": "the key"}) == []


def test_a_window_keeps_what_was_typed_and_what_the_app_printed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    window = Window(("notes",))
    window.root = tmp_path
    monkeypatch.setattr(window, "secret", lambda component, within: True)
    monkeypatch.setattr(window, "type_into", lambda component, value, within: None)
    window.fill(Component("Token", "textbox"), "typed-secret")
    with window.log("app") as log:
        log.write(b"opened\n")

    window.quit_app()

    assert window.hidden == {"typed-secret"}
    assert window.printed() == "opened\n"
