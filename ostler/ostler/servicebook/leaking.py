"""Holds what a service and an app print, and the files an app keeps, against the secrets of the play: none may hold one."""

from __future__ import annotations

import base64
from collections.abc import Mapping
from typing import Any

from ostler.servicebook.report import Finding

SHORTEST = 8
WHOLE_LOG = 100_000


def play_leaks(probes: Any) -> None:
    """Reads what every service of the book and its app printed, and the files the app kept. A finding names the secret and never writes it."""
    stack, book = probes.player.stack, probes.book
    secrets = {**{value: f"the stack's secret {name}" for name, value in stack.secret.items()},
               **{account.proof: f"the proof of {account.actor.role}" for account in probes.player.accounts.values() if account.proof},
               **dict.fromkeys(probes.pages.hidden(), "a text typed into a secret field")}
    reached = {entry.address for entry in book.service.entries}
    printed = {part.name: stack.said(part.name, lines=WHOLE_LOG) for part in stack.parts.values()
               if reached & {part.address, part.name} and not (part.program or part.desktop)}
    for name, text in {**printed, "the app": probes.pages.printed()}.items():
        for told in leaked(text, secrets):
            probes.report.found(Finding("Leaked", book.service.name, "", "prints no secret", f"{name} printed {told}", str(book.folder / "service.py")))
    for told in leaked(probes.pages.wrote(), secrets):
        probes.report.found(Finding("Leaked", book.service.name, "", "keeps no secret in a file", f"a file of the app holds {told}", str(book.folder / "service.py")))


def leaked(text: str, secrets: Mapping[str, str]) -> list[str]:
    """What each secret found in the text is, as it was given or inside a base64 text such as a Basic header."""
    return sorted({told for secret, told in secrets.items() if len(secret) >= SHORTEST and any(each in text for each in _spelled(secret))})


def _spelled(secret: str) -> list[str]:
    """A secret as it reads plain, and as base64 writes it after each number of bytes that can come before it."""
    held = secret.encode()
    coded = [base64.b64encode(bytes(before) + held).decode()[first : (before + len(held)) * 8 // 6] for before, first in ((0, 0), (1, 2), (2, 3))]
    return [secret, *coded]
