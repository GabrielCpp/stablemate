"""Run a registry of a test in a temporary directory and read what it printed."""

from __future__ import annotations

import contextlib
import io
import tempfile
from pathlib import Path

from workhorse.pyflow import Registry
from workhorse.pyflow import run as pyflow_run


class RegistryAt(Registry):
    """A registry whose workflow directory a test can point at a temp dir."""

    at: Path | None = None

    def directory(self) -> Path:
        return self.at if self.at is not None else super().directory()


def run_in_temp(registry: RegistryAt, run_id: str, *, dry_run: bool) -> tuple[int, str]:
    """The exit code of one run and its output."""
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as tmp:
        registry.at = Path(tmp)
        with contextlib.redirect_stdout(out):
            code = pyflow_run.run_pyflow(
                pyflow_run.RunInvocation(registry, runs_dir=Path(tmp) / "runs", run_id=run_id, dry_run=dry_run)
            )
    return code, out.getvalue()
