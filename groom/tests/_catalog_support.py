"""A catalog of installed workflows for tests, so none of them runs workhorse's own listing."""
from __future__ import annotations

import contextlib
from pathlib import Path
from unittest.mock import patch

import pytest
from workhorse.catalog import CatalogEntry, CatalogParam

from groom import catalog


def param(
    name: str,
    type: str = "string",
    *,
    required: bool = False,
    default: object = None,
    choices: list[str] | None = None,
) -> CatalogParam:
    return CatalogParam.model_validate(
        dict(name=name, type=type, required=required, default=default, choices=choices)
    )


def entry(workflow: str, *params: CatalogParam, flow: str = "default", command: str = "") -> CatalogEntry:
    return CatalogEntry(
        workflow=workflow, command=command or f"workhorse-{workflow}", flow=flow, params=list(params)
    )


def install(monkeypatch: pytest.MonkeyPatch, *entries: CatalogEntry) -> None:
    by_name = {each.workflow: each for each in entries}
    monkeypatch.setattr(catalog, "load", lambda: by_name)


def write_concurrency(tmp_path: Path, **caps: int) -> None:
    lines = [f"[groom.dispatch.{name}]\nconcurrency = {cap}\n" for name, cap in caps.items()]
    (tmp_path / "config.toml").write_text("\n".join(lines))


@contextlib.contextmanager
def plans_installed():
    plans = entry(
        "plans",
        param("plan", required=True),
        param("cli", "select", choices=["fast", "slow"]),
        command="true",
    )
    with patch("groom.catalog.load", lambda: {"plans": plans}), patch("groom.dispatch.drain_all", lambda: None):
        yield
