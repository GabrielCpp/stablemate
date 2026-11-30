"""A run of a platform book against the stand-in platform: the routes its front door hands, and what the platform holds for each runtime and resource."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any, Iterator

import pytest

from book_todo import module, run_book

BUCKET = "acme-uploads-dev"
LINE = "platform: 2 routes, 4 resources, 1 runtime played, 1 unplayed, 0 fail"


@pytest.fixture
def stand_in() -> Iterator[Any]:
    server = module("stand_in").PlatformServer().start()
    yield server
    server.stop()


def _play(server: Any, tmp_path: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return run_book(["run", "services.infra", "--no-stack", "--out", str(tmp_path / "out"), *extra], 0, platform=server.port)


def test_a_whole_run_of_the_platform_book_is_green_and_counts_what_it_played(stand_in, tmp_path: Path):
    done = _play(stand_in, tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    assert LINE in done.stdout
    assert "FAIL  platform" not in done.stdout


def test_a_front_door_that_hands_a_path_to_the_wrong_host_turns_the_run_red_and_names_the_route(stand_in, tmp_path: Path):
    stand_in.hands["/api"] = "digest"
    done = _play(stand_in, tmp_path)
    assert done.returncode == 1, done.stdout
    assert "FAIL  platform route Gateway /api/**" in done.stdout
    assert "/api/ostler-probe" in done.stdout and "`digest`" in done.stdout and "`api`" in done.stdout
    assert "platform: 2 routes, 4 resources, 1 runtime played, 1 unplayed, 1 fail" in done.stdout
    assert "red: platform" in done.stdout


def test_a_grant_the_platform_lacks_turns_the_run_red_and_names_the_grant(stand_in, tmp_path: Path):
    stand_in.held["bucket"][BUCKET]["grants"].pop(0)
    done = _play(stand_in, tmp_path)
    assert done.returncode == 1, done.stdout
    assert "FAIL  platform resource Uploads" in done.stdout
    assert "acme-api-dev roles/storage.objectAdmin" in done.stdout and "not held" in done.stdout


def test_a_grant_the_platform_holds_and_the_book_does_not_state_turns_the_run_red(stand_in, tmp_path: Path):
    stand_in.held["bucket"][BUCKET]["grants"].append(["allUsers", "roles/storage.objectViewer", ""])
    done = _play(stand_in, tmp_path)
    assert done.returncode == 1, done.stdout
    assert "FAIL  platform resource Uploads" in done.stdout
    assert "allUsers roles/storage.objectViewer" in done.stdout and "not stated" in done.stdout


def test_a_grant_whose_part_of_the_resource_differs_is_one_stated_and_one_held_without_it(stand_in, tmp_path: Path):
    stand_in.held["bucket"][BUCKET]["grants"][1][2] = "private/"
    done = _play(stand_in, tmp_path)
    assert done.returncode == 1, done.stdout
    assert "within reports/" in done.stdout and "within private/" in done.stdout


def test_a_bucket_no_element_declares_is_a_stray_and_turns_the_run_red(stand_in, tmp_path: Path):
    stand_in.held["bucket"]["acme-scratch-dev"] = dict(stand_in.held["bucket"][BUCKET], grants=[])
    done = _play(stand_in, tmp_path)
    assert done.returncode == 1, done.stdout
    assert "FAIL  platform bucket acme-scratch-dev" in done.stdout and "no element of the book declares it" in done.stdout


def test_a_runtime_the_platform_does_not_hold_turns_the_run_red(stand_in, tmp_path: Path):
    del stand_in.held["runtime"]["acme-api-dev"]
    done = _play(stand_in, tmp_path)
    assert done.returncode == 1, done.stdout
    assert "FAIL  platform runtime TodoRuntime" in done.stdout and "does not hold" in done.stdout


def test_a_runtime_that_runs_as_another_account_or_reaches_another_resource_turns_the_run_red(stand_in, tmp_path: Path):
    held = stand_in.held["runtime"]["acme-api-dev"]
    held["runs_as"], held["reaches"] = "acme-reader-dev", []
    done = _play(stand_in, tmp_path)
    assert done.returncode == 1, done.stdout
    assert "runs as `acme-reader-dev`" in done.stdout and "acme-api-dev" in done.stdout
    assert "reaches" in done.stdout and BUCKET in done.stdout


def test_a_schedule_that_sends_another_request_than_the_book_states_turns_the_run_red(stand_in, tmp_path: Path):
    stand_in.held["schedule"]["acme-nightly-dev"]["asks"] = [["POST", "/todos"]]
    done = _play(stand_in, tmp_path)
    assert done.returncode == 1, done.stdout
    assert "FAIL  platform schedule" not in done.stdout
    assert "FAIL  platform resource Nightly" in done.stdout and "GET /todos" in done.stdout and "POST /todos" in done.stdout


def test_the_runtime_declared_unseen_is_listed_as_not_played_and_is_not_counted(stand_in, tmp_path: Path):
    done = _play(stand_in, tmp_path)
    assert "not played: runtime DigestRuntime (NOT_DEPLOYED): the digest is not deployed to the platform the book runs in" in done.stdout
    assert "1 runtime played" in done.stdout and "1 unplayed" in done.stdout


def test_a_platform_that_holds_the_runtime_declared_unseen_turns_the_run_red(stand_in, tmp_path: Path):
    stand_in.held["runtime"]["acme-digest-dev"] = dict(stand_in.held["runtime"]["acme-api-dev"], grants=[], reaches=[], runs_as="")
    done = _play(stand_in, tmp_path)
    assert done.returncode == 1, done.stdout
    assert "FAIL  platform runtime DigestRuntime" in done.stdout and "delete the `Unseen`" in done.stdout


def test_a_narrowed_run_of_a_router_plays_its_routes_and_no_journey_and_is_red_on_a_wrong_route(stand_in, tmp_path: Path):
    done = _play(stand_in, tmp_path, "--only", "Gateway")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "platform: 2 routes, 0 resources, 0 runtimes played, 0 unplayed, 0 fail (only Gateway)" in done.stdout
    assert "0 of 0 journeys" in done.stdout
    stand_in.hands["/digest"] = "api"
    red = _play(stand_in, tmp_path, "--only", "Gateway")
    assert red.returncode == 1, red.stdout
    assert "FAIL  platform route Gateway /digest/**" in red.stdout


def test_a_narrowed_run_of_a_bucket_is_red_on_a_missing_grant_and_green_when_another_bucket_is_a_stray(stand_in, tmp_path: Path):
    stand_in.held["bucket"]["acme-scratch-dev"] = dict(stand_in.held["bucket"][BUCKET], grants=[])
    green = _play(stand_in, tmp_path, "--only", "Uploads")
    assert green.returncode == 0, green.stdout + green.stderr
    assert "platform: 0 routes, 1 resource, 0 runtimes played, 0 unplayed, 0 fail (only Uploads)" in green.stdout
    assert "acme-scratch-dev" not in green.stdout
    stand_in.held["bucket"][BUCKET]["grants"].pop(0)
    red = _play(stand_in, tmp_path, "--only", "Uploads")
    assert red.returncode == 1, red.stdout
    assert "FAIL  platform resource Uploads" in red.stdout


def test_a_narrowed_run_reads_only_the_kinds_of_the_elements_it_names(stand_in, tmp_path: Path):
    stand_in.held["runtime"]["acme-api-dev"]["runs_as"] = "acme-reader-dev"
    done = _play(stand_in, tmp_path, "--only", "Uploads")
    assert done.returncode == 0, done.stdout + done.stderr


def test_a_narrowed_run_of_an_element_declared_unseen_is_red_when_the_platform_holds_it(stand_in, tmp_path: Path):
    stand_in.held["runtime"]["acme-digest-dev"] = dict(stand_in.held["runtime"]["acme-api-dev"], grants=[], reaches=[], runs_as="")
    done = _play(stand_in, tmp_path, "--only", "DigestRuntime")
    assert done.returncode == 1, done.stdout
    assert "(only DigestRuntime)" in done.stdout and "FAIL  platform runtime DigestRuntime" in done.stdout


def test_a_run_of_a_journey_leaves_the_platform_alone(stand_in, tmp_path: Path):
    done = _play(stand_in, tmp_path, "--journey", "Nothing", "--partial")
    assert "platform:" not in done.stdout


def test_a_narrowed_run_of_an_endpoint_on_a_book_with_platform_elements_prints_no_platform_line(todo_app, root: Path, tmp_path: Path):
    (root / "services" / "api" / "elements.py").write_text(
        "from ostler.book import Runtime\n\n\nclass ApiRuntime(Runtime):\n    \"\"\"Where the todo API runs.\"\"\"\n\n    host = \"api\"\n    name = \"acme-api\"\n    source = (\"app.py\",)\n")
    service = root / "services" / "api" / "service.py"
    text = service.read_text()
    service.write_text(text.replace("from .endpoints import", "from .elements import ApiRuntime\nfrom .endpoints import").replace("    endpoints=ENDPOINTS,", "    endpoints=ENDPOINTS,\n    runtimes=(ApiRuntime,),"))
    done = run_book(["run", "services.api", "--no-stack", "--only", "AddTodo", "--out", str(tmp_path / "out")], todo_app.port, cwd=root)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "platform:" not in done.stdout and "FAIL  platform" not in done.stdout


def test_a_run_of_a_book_that_declares_none_of_the_kinds_prints_no_platform_line(todo_app, tmp_path: Path):
    done = run_book(["run", "services.api", "--no-stack", "--out", str(tmp_path / "out")], todo_app.port)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "platform" not in done.stdout
    checked = run_book(["check", "services.api"], todo_app.port)
    assert "check: 0 findings" in checked.stdout and "platform" not in checked.stdout
