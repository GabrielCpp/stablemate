from __future__ import annotations

import pytest

from stablemate_core.cli_errors import ErrorRoute, run_cli
from stablemate_core.frontmatter import split_front_matter


def test_split_front_matter_parses_yaml_and_body() -> None:
    fm = split_front_matter("---\ntitle: Hello\ntags: [a, b]\n---\n\n# Body\n")
    assert fm.present is True
    assert fm.data == {"title": "Hello", "tags": ["a", "b"]}
    assert fm.body == "\n# Body\n"
    assert fm.end_line == 4


def test_split_front_matter_handles_absent_or_malformed() -> None:
    plain = split_front_matter("# Just markdown\n")
    assert plain.present is False
    assert plain.data is None
    assert plain.end_line == 0
    assert plain.body == "# Just markdown\n"

    bad = split_front_matter("---\n: [\n---\nBody\n")
    assert bad.present is True
    assert bad.data == {}
    assert bad.body == "Body\n"


def test_run_cli_maps_routes_and_interrupts(capsys: pytest.CaptureFixture[str]) -> None:
    routes = (ErrorRoute(ValueError, exit_code=2),)

    assert run_cli(lambda: 0, routes) == 0
    assert run_cli(lambda: (_ for _ in ()).throw(ValueError("bad input")), routes) == 2
    assert "error: bad input" in capsys.readouterr().err

    assert run_cli(lambda: (_ for _ in ()).throw(KeyboardInterrupt()), routes) == 130
    assert "stopped" in capsys.readouterr().err

    assert run_cli(lambda: (_ for _ in ()).throw(BrokenPipeError()), routes) == 0
