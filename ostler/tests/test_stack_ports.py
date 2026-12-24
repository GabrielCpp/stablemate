"""The host ports a new stack copy takes are ones no outgoing connection of the machine can be given."""
from __future__ import annotations

import io
from pathlib import Path
from urllib.error import URLError

import pytest

from ostler.environments.runtime import free_port
from ostler.servicebook import stack
from ostler.servicebook.fresh import free_ports, ports_of

FIRST_PORT_OF_OUTGOING_CONNECTIONS = 32768


def test_a_stack_takes_each_port_once_and_none_an_outgoing_connection_can_take() -> None:
    ports = free_ports(40)

    assert len(set(ports)) == 40
    assert max(ports) < FIRST_PORT_OF_OUTGOING_CONNECTIONS


def test_two_copies_take_ports_of_their_own() -> None:
    services = [f"service-{number}" for number in range(20)]

    one, other = ports_of("/copies/one", services, {}), ports_of("/copies/other", services, {})

    assert len(set(one.values())) == 20
    assert max(one.values()) < FIRST_PORT_OF_OUTGOING_CONNECTIONS
    assert one != other


def test_a_service_added_to_a_copy_leaves_the_ports_it_kept() -> None:
    first = ports_of("/copies/one", ["notes"], {})
    taken = {"gate": first["notes"]}

    assert ports_of("/copies/one", ["notes", "gate"], taken)["gate"] == taken["gate"]
    assert ports_of("/copies/one", ["notes", "gate"], taken)["notes"] != taken["gate"]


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
