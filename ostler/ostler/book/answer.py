"""`python -m ostler.book.answer`: book commands one after the other in one process.

Each line of stdin is a request, `{"argv": ["check", "services.shop.api"], "cwd": "/repo"}`. Each line of
stdout is its answer, `{"exit": 0, "out": "...", "err": "..."}`. The commands share the books and the table of
cases they read, so a caller keeps the process only while nobody edits a book."""

from __future__ import annotations

import contextlib
import gc
import io
import json
import os
import sys
import traceback
from collections.abc import Callable, Iterable
from typing import IO, Any

from ostler.cli import main as command
from ostler.servicebook.loading import held_libraries


def answer(request: dict[str, Any], run: Callable[[list[str]], int] = command) -> dict[str, Any]:
    """The exit code and the text of one command, as a process of its own would have given them."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            os.chdir(request["cwd"])
            code = run(["book", *request["argv"]])
        except SystemExit as left:
            code = left.code if isinstance(left.code, int) else int(left.code is not None)
        except Exception:
            traceback.print_exc()
            code = 1
    return {"exit": code or 0, "out": out.getvalue(), "err": err.getvalue()}


def serve(requests: Iterable[str], replies: IO[str]) -> None:
    """Answer each request in turn, over one set of books."""
    with held_libraries():
        for line in requests:
            replies.write(json.dumps(answer(json.loads(line))) + "\n")
            replies.flush()


def main() -> int:
    """Keep the pipes for the protocol alone, so what a child process prints never lands in a reply."""
    requests = os.fdopen(os.dup(0), encoding="utf-8")
    replies = os.fdopen(os.dup(1), "w", encoding="utf-8")
    with open(os.devnull, encoding="utf-8") as nothing:
        os.dup2(nothing.fileno(), 0)
    os.dup2(2, 1)
    gc.disable()
    with requests, replies:
        serve(requests, replies)
    return 0


if __name__ == "__main__":
    sys.exit(main())
