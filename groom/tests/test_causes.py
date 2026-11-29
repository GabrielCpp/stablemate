"""The one place a recorded interrupt cause becomes words."""

from __future__ import annotations

import pytest

from groom import causes


@pytest.mark.parametrize(
    ("cause", "said"),
    [
        ("ctrl-c", "Ctrl-C"),
        ("SIGTERM", "killed (SIGTERM)"),
        ("SIGHUP", "killed (SIGHUP)"),
        ("stop command", "stop command"),
        ("KeyboardInterrupt", ""),
        ("signal 9999", ""),
        ("", ""),
    ],
)
def test_a_recorded_cause_reads_in_words(cause: str, said: str) -> None:
    assert causes.words(cause) == said


@pytest.mark.parametrize(
    ("ending", "cause", "text"),
    [
        ("interrupted", "ctrl-c", "interrupted: Ctrl-C"),
        ("interrupted", "SIGTERM", "interrupted: killed (SIGTERM)"),
        ("interrupted", "stop command", "interrupted: stop command"),
        ("interrupted", "KeyboardInterrupt", "interrupted"),
        ("interrupted", "", "interrupted"),
        ("failed", "ctrl-c", "failed"),
    ],
)
def test_only_an_interrupt_carries_its_cause_in_its_label(ending: str, cause: str, text: str) -> None:
    assert causes.label(ending, cause) == text
