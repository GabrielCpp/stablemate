"""The replay plan: which pinned stories run on which flows."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fakes import DOCS, STORY, commit_all, folder_run
from fakes import fake_run
from smoke import git

from paddock.tasks import replay
from paddock.tasks.stablemate import TrialError

FIXTURE = replay.Fixture(
    app="apps/x",
    pins=(
        replay.Pin("S-1", {"scenario_qa": "c1", "spec": "c2"}),
        replay.Pin("S-2", {"scenario_qa": "c3"}),
    ),
    flows=("scenario_qa", "spec"),
)


def test_the_plan_runs_every_pinned_story_on_every_flow_it_has(tmp_path: Path) -> None:
    plan = replay.plan_round(fake_run(tmp_path), FIXTURE)
    assert [(pin.story, flow) for pin, flow in plan] == [("S-1", "scenario_qa"), ("S-1", "spec"), ("S-2", "scenario_qa")]


def test_the_stories_and_flows_inputs_narrow_the_plan(tmp_path: Path) -> None:
    run = fake_run(tmp_path, inputs={"stories": ["S-1"], "flows": ["spec"]})
    assert [(pin.story, flow) for pin, flow in replay.plan_round(run, FIXTURE)] == [("S-1", "spec")]


def test_an_unpinned_story_or_unknown_flow_is_refused(tmp_path: Path) -> None:
    with pytest.raises(TrialError, match="no pin for: S-9"):
        replay.plan_round(fake_run(tmp_path, inputs={"stories": ["S-9"]}), FIXTURE)
    with pytest.raises(TrialError, match="this fixture replays"):
        replay.plan_round(fake_run(tmp_path, inputs={"flows": ["dev"]}), FIXTURE)


def test_a_pin_without_a_commit_for_the_flow_is_named() -> None:
    with pytest.raises(TrialError, match="no dev commit pinned"):
        FIXTURE.pins[0].commit("dev")
    assert FIXTURE.pins[0].entry_ref("scenario_qa") == "c1~"


def advance(repo: Path, rel: str, body: str) -> str:
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    (repo / rel).write_text(body, encoding="utf-8")
    return commit_all(repo, f"change {rel}")


def staged_pin(run, flow: str) -> tuple[replay.Pin, str, str, str]:
    """A pin on every member that has moved since its first commit, and the commits it names."""
    api = advance(run.stage / "api-service", "app.py", "api = 2\n")
    web = advance(run.stage / "web-app", "app.py", "web = 2\n")
    book = advance(run.stage / DOCS, "services/book/service.py", '"""The book, later."""\n')
    return replay.Pin(STORY, {flow: {"api-service": api, DOCS: book}}), api, web, book


def test_a_pin_names_a_commit_per_member_on_a_folder_stage(tmp_path: Path) -> None:
    pin = replay.Pin("S-1", {"scenario_qa": {"api-service": "c1"}, "dev": "c2"})
    members = ("api-service", "web-app")
    assert pin.commits_of("scenario_qa", members) == {"api-service": "c1"}
    assert pin.commit("scenario_qa", "api-service") == "c1"
    assert pin.entry_ref("scenario_qa", "api-service") == "c1~"
    with pytest.raises(TrialError, match="name each member"):
        pin.commits_of("dev", members)
    with pytest.raises(TrialError, match="names commits per member"):
        pin.commit("scenario_qa")
    with pytest.raises(TrialError, match="names nope"):
        replay.Pin("S-1", {"scenario_qa": {"nope": "c1"}}).commits_of("scenario_qa", members)
    assert pin.commits_of("dev", ()) == {"": "c2"}


@pytest.mark.parametrize("flow", ["scenario_qa", "book_qa"])
def test_a_folder_checkout_enters_each_pinned_member_at_its_commit_and_leaves_the_rest_at_head(
    tmp_path: Path, flow: str
) -> None:
    run = folder_run(tmp_path)
    first_api = git(run.stage / "api-service", "rev-parse", "HEAD")
    _, _api, web, _book = staged_pin(run, flow)
    pin = replay.Pin(STORY, {flow: {"api-service": first_api}})
    installed: list[str] = []

    dest = replay.checkout(
        run, replay.Fixture(app="x", pins=(pin,)), pin, flow, tmp_path / "trial" / "x",
        lambda repo: installed.append(repo.name),
    )

    assert git(dest / "api-service", "rev-parse", "HEAD") == first_api
    assert git(dest / "web-app", "rev-parse", "HEAD") == web
    assert (dest / "api-service" / "app.py").read_text(encoding="utf-8") == "api = 1\n"
    assert not (dest / DOCS / "specs").exists()
    assert (dest / DOCS / "epics" / "e1" / "stories" / STORY / "spec").is_dir()
    assert not (dest / DOCS / "epics" / "e1" / "stories" / STORY / "spec" / "qa-plan.yml").exists()
    assert sorted(installed) == ["api-service", "web-app"]


def test_a_folder_dev_replay_rewinds_every_pinned_member_and_finds_the_story(tmp_path: Path) -> None:
    run = folder_run(tmp_path)
    pin, *_ = staged_pin(run, "dev")

    dest = replay.checkout(
        run, replay.Fixture(app="x", pins=(pin,)), pin, "dev", tmp_path / "trial" / "x", lambda _repo: None
    )

    assert (dest / "api-service" / "app.py").read_text(encoding="utf-8") == "api = 1\n"
    assert (dest / "web-app" / "app.py").read_text(encoding="utf-8") == "web = 2\n"
    assert (dest / DOCS / "services" / "book" / "service.py").read_text(encoding="utf-8") == '"""The book."""\n'


def test_a_folder_spec_replay_rewinds_the_book_in_the_docs_home(tmp_path: Path) -> None:
    run = folder_run(tmp_path)
    pin, *_ = staged_pin(run, "spec")

    dest = replay.checkout(
        run, replay.Fixture(app="x", pins=(pin,)), pin, "spec", tmp_path / "trial" / "x", lambda _repo: None
    )

    assert (dest / DOCS / "services" / "book" / "service.py").read_text(encoding="utf-8") == '"""The book."""\n'


def test_a_plain_commit_on_a_folder_stage_is_refused_at_checkout(tmp_path: Path) -> None:
    run = folder_run(tmp_path)
    pin = replay.Pin(STORY, {"scenario_qa": "c1"})
    with pytest.raises(TrialError, match="name each member"):
        replay.checkout(
            run, replay.Fixture(app="x", pins=(pin,)), pin, "scenario_qa", tmp_path / "trial" / "x", lambda _repo: None
        )


def test_the_flow_launch_of_a_folder_carries_the_workspace_and_a_config_into_the_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = folder_run(tmp_path)
    calls: list[tuple[tuple[str, ...], dict]] = []
    monkeypatch.setattr(run, "cli", lambda *argv, **kwargs: calls.append((argv, kwargs)), raising=False)
    monkeypatch.setattr(replay.sm, "stablemate_checkout", lambda _run: tmp_path / "checkout")
    tree_root = tmp_path / "trial" / "x"

    replay.launch_flow(
        run, tree_root, "dev", run_id="r1", story=STORY, budget=60.0, runs_dir=tmp_path / "runs"
    )

    (argv, kwargs), = calls
    assert argv[argv.index("workhorse-coder") + 2] == "dev"
    assert argv[argv.index("--workspace") + 1] == "desk"
    config = Path(argv[argv.index("--config") + 1])
    assert str(tree_root / "web-app") in config.read_text(encoding="utf-8").replace("\\\\", "\\")
    assert kwargs["cwd"] == tree_root / DOCS
    assert kwargs["env"]["AGENT_REPO_DIR"] == str(tree_root / DOCS)


def launched(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flow: str) -> tuple[str, ...]:
    run = folder_run(tmp_path)
    calls: list[tuple[str, ...]] = []
    monkeypatch.setattr(run, "cli", lambda *argv, **kwargs: calls.append(argv), raising=False)
    monkeypatch.setattr(replay.sm, "stablemate_checkout", lambda _run: tmp_path / "checkout")
    replay.launch_flow(
        run, tmp_path / "trial" / "x", flow, run_id="r1", story=STORY, budget=60.0, runs_dir=tmp_path / "runs"
    )
    (argv,) = calls
    return argv


@pytest.mark.parametrize("flow", ["spec", "scenario_qa", "book_qa", "dev"])
def test_a_subflow_launch_hands_the_story_over_as_a_work_value(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flow: str
) -> None:
    argv = launched(tmp_path, monkeypatch, flow)

    assert argv[argv.index("workhorse-coder") + 2] == flow
    assert json.loads(argv[argv.index("--work") + 1]) == {"item": {"id": STORY, "kind": "story"}}
    assert "--story" not in argv


def test_the_story_launch_runs_the_whole_flow_for_one_story(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    argv = launched(tmp_path, monkeypatch, "story")

    assert argv[argv.index("workhorse-coder") + 2] == "--runs-dir"
    assert argv[argv.index("--mode") + 1] == "story"
    assert argv[argv.index("--story") + 1] == STORY
    assert "--work" not in argv
