"""`ostler env up` writes hosts.json beside addresses.json, mapping each in-network host:port to its published one."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from test_environments import SERVICES, FakeDocker, _repo

from ostler.environments import commands, runtime, spec
from ostler.qa import addresses


def test_a_service_hosts_key_is_its_compose_name_and_container_port() -> None:
    service = spec.Service(book="acme", name="aws", ops_dir=Path("stack"),
                           define=Path("aws.yml.j2"), address="aws", port=4566)
    assert addresses.hosts_key(service.compose_name, service.port) == "acme-aws:4566"


def test_up_writes_hosts_json_from_the_published_ports(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    outcome = commands.cmd_up(root, ["web"], copy_name="story-1", runner=FakeDocker())
    assert outcome.ok, outcome.message
    directory = Path(outcome.data["address_book"]).parent
    assert json.loads((directory / runtime.HOSTS).read_text(encoding="utf-8")) == {
        "api-api:8080": "localhost:49201", "web-gateway:80": "localhost:49200"}


def test_up_writes_both_files_together_and_leaves_no_temp_file(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    outcome = commands.cmd_up(root, ["web"], copy_name="story-1", runner=FakeDocker())
    assert outcome.ok, outcome.message
    directory = Path(outcome.data["address_book"]).parent
    assert (directory / runtime.ADDRESSES).is_file()
    assert (directory / runtime.HOSTS).is_file()
    assert not list(directory.glob(".*.tmp"))


def test_a_failed_write_replaces_neither_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = tmp_path / "addresses.json"
    second = tmp_path / "missing" / "hosts.json"
    first.write_text('{"old": "http://localhost:1"}\n', encoding="utf-8")
    real = Path.write_text

    def fail_second(self: Path, data: str, encoding: str | None = None) -> int:
        if self.parent == second.parent:
            raise OSError("disk full")
        return real(self, data, encoding=encoding)

    monkeypatch.setattr(Path, "write_text", fail_second)
    with pytest.raises(OSError):
        addresses.write_books({first: {"new": "http://localhost:2"}, second: {"new": "x"}})
    monkeypatch.undo()
    assert json.loads(first.read_text(encoding="utf-8")) == {"old": "http://localhost:1"}
    assert not list(tmp_path.glob(".*.tmp"))


def test_a_restart_drops_a_service_the_stack_no_longer_has(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    first = commands.cmd_up(root, ["web"], copy_name="story-1", runner=FakeDocker())
    assert first.ok, first.message
    directory = Path(first.data["address_book"]).parent
    target = root / SERVICES / "web" / spec.STACK_DIRS[0] / spec.STACK_FILE
    data = yaml.safe_load(target.read_text(encoding="utf-8"))
    del data["services"]["gateway"]
    target.write_text(yaml.safe_dump(data), encoding="utf-8")
    second = commands.cmd_up(root, ["web"], copy_name="story-1", runner=FakeDocker())
    assert second.ok, second.message
    assert json.loads((directory / runtime.HOSTS).read_text(encoding="utf-8")) == {
        "api-api:8080": "localhost:49201"}
    assert json.loads((directory / runtime.ADDRESSES).read_text(encoding="utf-8")) == {
        "api": "http://localhost:49201"}
