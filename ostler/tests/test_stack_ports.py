"""The host ports a new stack copy takes are ones no outgoing connection of the machine can be given."""
from __future__ import annotations

import io
from pathlib import Path
from urllib.error import URLError

import pytest

from ostler.environments.runtime import free_port
from ostler.servicebook import stack
from ostler.servicebook.fresh import free_ports

FIRST_PORT_OF_OUTGOING_CONNECTIONS = 32768


def test_a_stack_takes_each_port_once_and_none_an_outgoing_connection_can_take() -> None:
    ports = free_ports(40)

    assert len(set(ports)) == 40
    assert max(ports) < FIRST_PORT_OF_OUTGOING_CONNECTIONS


def test_a_copy_takes_a_port_no_outgoing_connection_can_take() -> None:
    assert free_port() < FIRST_PORT_OF_OUTGOING_CONNECTIONS


def test_a_gate_that_is_starting_again_is_asked_until_it_answers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    refusals = [URLError(ConnectionRefusedError(61, "Connection refused"))]

    def asked(url: str, timeout: float) -> io.BytesIO:
        if refusals:
            raise refusals.pop()
        return io.BytesIO(b"[]")

    monkeypatch.setattr(stack, "urlopen", asked)
    started = stack.Stack(tmp_path / "stack" / "stack.yml", {}, tmp_path, state={"ports": {"gate": 20000}})

    assert started.calls(0) == []
