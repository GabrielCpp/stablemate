"""A book path in a prompt names the book root, and every flow that renders one passes it."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from loaded_code import names, strings

import workhorse_workflows
from workhorse_workflows.coder.book_qa.flow import BookQa
from workhorse_workflows.coder.dev import Dev
from workhorse_workflows.coder.qa.scenario_qa import ScenarioQa
from workhorse_workflows.coder.shared.resolution import resolver_args
from workhorse_workflows.coder.spec.spec import spec_brief
from workhorse_workflows.kit import book_args

SOURCE = Path(workhorse_workflows.__file__).parent


def test_no_prompt_names_a_book_path_under_the_docs_root() -> None:
    offenders = [
        str(path.relative_to(SOURCE))
        for path in SOURCE.glob("**/prompts/*.md")
        if "workhorse_var('docs_root') }}/services" in path.read_text(encoding="utf-8")
    ]

    assert offenders == []


def test_no_prompt_names_a_service_book_under_a_fixed_services_folder() -> None:
    offenders = [
        str(path.relative_to(SOURCE))
        for path in SOURCE.glob("coder/**/prompts/*.md")
        if re.search(r"\}\}/services/<name>|`services\.<name>`", path.read_text(encoding="utf-8"))
        or "workhorse_var('book_root') }}/services" in path.read_text(encoding="utf-8")
    ]

    assert offenders == []


@pytest.mark.parametrize(
    "owner",
    [BookQa._owner_args, spec_brief, book_args],  # pyright: ignore[reportPrivateUsage]
    ids=["book_qa", "spec", "book_args"],
)
def test_every_flow_that_renders_book_root_passes_it(owner: Any) -> None:
    assert "book_root" in strings(owner)
    assert "find_book_root" in names(owner)


@pytest.mark.parametrize(
    "owner",
    [BookQa._owner_args, spec_brief, book_args, resolver_args],  # pyright: ignore[reportPrivateUsage]
    ids=["book_qa", "spec", "book_args", "resolution"],
)
def test_every_flow_that_renders_service_books_passes_it(owner: Any) -> None:
    assert {"service_package", "service_books"} <= strings(owner)
    assert "package_folder" in names(owner)


@pytest.mark.parametrize(
    "owner",
    [Dev._story_args, ScenarioQa._owner_args],  # pyright: ignore[reportPrivateUsage]
    ids=["dev", "qa"],
)
def test_the_flows_that_read_the_books_take_their_paths_from_book_args(owner: Any) -> None:
    assert "book_args" in names(owner)
