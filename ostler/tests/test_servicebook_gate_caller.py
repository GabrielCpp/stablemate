"""Who the gate says made a call, and when it asks for a name."""

from __future__ import annotations

import socket

import pytest
from ostler.servicebook.gate import Door, outside_address

ROUTES = """Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT
eth0\t000013AC\t00000000\t0001\t0\t0\t0\t0000FFFF\t0\t0\t0
eth0\t00000000\t010013AC\t0003\t0\t0\t0\t00000000\t0\t0\t0
"""


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    hosts: list[str] = []

    def name_of(host: str) -> tuple[str, list[str], list[str]]:
        hosts.append(host)
        return ("acme-web-1.acme_default", [], [host])

    monkeypatch.setattr(socket, "gethostbyaddr", name_of)
    return hosts


def test_a_call_from_outside_the_stack_is_seen_without_asking_for_a_name(asked: list[str]) -> None:
    door = Door(outside_address(ROUTES))

    assert door.caller("172.19.0.1") == ""
    assert asked == []


def test_a_call_from_a_container_carries_its_name(asked: list[str]) -> None:
    door = Door(outside_address(ROUTES))

    assert door.caller("172.19.0.7") == "acme-web-1"
    assert asked == ["172.19.0.7"]


def test_a_network_with_no_way_out_has_no_outside_address() -> None:
    assert outside_address("\n".join(ROUTES.splitlines()[:2])) == ""
