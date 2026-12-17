"""A book that stamps its claims: what the owner is told changed, and the files its diff covers."""
from __future__ import annotations

from pathlib import Path

import pytest
from okf_book.catch_up.flows import UPDATE, book_exits, build_flow, first_prompt, make_app
from okf_book.support import git
from ostler.book.stamps import STAMPS, Claim, Stamp

from workhorse_workflows.okf_book.catch_up.report import read_stale
from workhorse_workflows.okf_book.shared import book_gates

GONE_FILES = "## Pointers to files that no longer exist"
GONE_SYMBOLS = "## Pointers to symbols that no longer exist"


def printed(verified: str, claims: list[Claim], gone: list[str]) -> str:
    lines = [f"verified at {verified}, app at 9f8e7d6", "", "## Stale elements", *(line for claim in claims for line in claim.lines())]
    return "\n".join([*lines, "", GONE_FILES, "", GONE_SYMBOLS, *gone, "", "## Decisions touching stale elements"]) + "\n"


def claim(element: str, pointer: str, *changes: str) -> Claim:
    return Claim(element, pointer, "d2", Stamp("a1b2c3d", "d1"), changes=changes, commits=("e4f5a6b",))


def test_a_claim_carries_what_changed_in_the_code_it_reaches_and_the_diff_covers_that_file() -> None:
    said = printed("a1b2c3d", [claim("Ping", "ledger/ping.py::ping", "changed ledger/clock.py::now"), claim("Entry", "ledger/ping.py::entry", "removed ledger/ping.py::old")], [])

    report = read_stale("services.ledger", 1, said)

    assert report.elements == {"Ping": ["ledger/ping.py::ping"], "Entry": ["ledger/ping.py::entry"]}
    assert report.changes == {"Ping": ["changed ledger/clock.py::now"], "Entry": ["removed ledger/ping.py::old"]}
    assert report.files == ["ledger/clock.py", "ledger/ping.py"]


def test_a_claim_never_read_says_so_and_adds_no_file() -> None:
    report = read_stale("services.ledger", 1, printed("a1b2c3d", [Claim("Ping", "ledger/ping.py::ping", "d2", commits=("e4f5a6b",))], []))

    assert report.changes == {"Ping": ["never read: no stamp"]}
    assert report.files == ["ledger/ping.py"]


def test_a_pointer_to_a_symbol_that_is_gone_names_its_element_as_changed() -> None:
    report = read_stale("services.ledger", 1, printed("a1b2c3d", [], ["- Ping: ledger/ping.py::pong"]))

    assert report.elements == {"Ping": []}
    assert report.gone == ["Ping: ledger/ping.py::pong"]


def test_the_stamps_file_is_the_one_the_tool_writes(tmp_path: Path) -> None:
    assert book_gates.stamps_file(tmp_path, "services.ledger.http") == tmp_path / "services/ledger/http" / STAMPS


@pytest.mark.parametrize("stamped", [True, False])
def test_only_the_owner_of_a_stamped_book_is_asked_to_stamp_what_it_read(stamped: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    flow, runner, _env = build_flow(tmp_path, {UPDATE: lambda _args: {"added": []}})
    first = make_app(flow.root)
    if stamped:
        (flow.root / "services/ledger" / STAMPS).write_text("", encoding="utf-8")
        git(flow.root, "add", "services/ledger")
        git(flow.root, "commit", "-q", "-m", "docs: stamp")
    book_exits(monkeypatch, stale={"services.ledger": (1, printed(first, [claim("Ping", "ledger/ping.py::ping", "changed ledger/new.py::now")], []))}, calls={"services.ledger": ["Ping"]})
    flow.fill()

    rendered = first_prompt(flow, runner, tmp_path / "home", monkeypatch)

    assert "- `Ping`: ledger/ping.py::ping\n" in rendered
    assert "  - changed ledger/new.py::now\n" in rendered
    assert "+print('newer')" in rendered
    assert ("ostler.book stamp <module> <Element>" in rendered) is stamped
    assert ("stays listed until the run records the commit" in rendered) is not stamped


def test_a_three_layer_book_report_names_its_changed_elements_and_new_files() -> None:
    said = "\n".join([
        "verified at a1b2c3d, app at 9f8e7d6",
        "",
        "## Stale elements",
        "- ReadEvents: viewer/server.go::list (1 commits: e4f5a6b)",
        "    changed viewer/server.go",
        "    changed viewer/store.go",
        "- NewKey: evctl/new_key.go::run (0 commits: )",
        "    never read: no stamp",
        "",
        "## Changed files no element names",
        "- viewer/extra.go (1 commits: e4f5a6b)",
        "",
    ])

    report = read_stale("services.acme.viewer", 1, said)

    assert (report.verified, report.new_files) == ("a1b2c3d", ["viewer/extra.go"])
    assert report.files == ["evctl/new_key.go", "viewer/extra.go", "viewer/server.go", "viewer/store.go"]
