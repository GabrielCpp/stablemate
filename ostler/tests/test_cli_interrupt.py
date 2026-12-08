from __future__ import annotations

import pytest


def test_ctrl_c_stops_an_ostler_command_with_one_line_and_no_traceback(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    from ostler import cli

    def interrupted(argv: object) -> int:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "_main", interrupted)
    assert cli.main(["book", "run", "services.events"]) == 130
    assert capsys.readouterr().err == "stopped\n"
