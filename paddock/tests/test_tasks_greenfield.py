"""The greenfield round's inputs and the fixtures it reads beside the benchmark's tasks."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from fakes import (
    DOCS, FOLDER_FIXTURE, PRODUCTS, fake_run, folder_run, init_repo, seed_milestone_source,
)

from ostler.milestones import BOOKS_DIR
from stablemate_core import config as core_config
from paddock import homeconfig
from paddock.runner import CommandResult, Run, run_scope
from paddock.tasks import greenfield, operator_gates, phase_ledger, replay
from paddock.tasks.stablemate import TrialError
from smoke import git

FIXTURE = greenfield.Fixture(
    milestone="milestones/m1",
    decision_records="records",
    surfaces=(greenfield.Surface(service="api", service_root="api"),),
    budget_s={"init": 60.0},
)


def test_a_budget_input_overrides_the_fixtures_phase_budget(tmp_path: Path) -> None:
    assert greenfield.budget_of(fake_run(tmp_path), FIXTURE, "init") == 60.0
    assert greenfield.budget_of(fake_run(tmp_path), FIXTURE, "author") == 0.0
    run = fake_run(tmp_path, inputs={"budget_init": 5.0})
    assert greenfield.budget_of(run, FIXTURE, "init") == 5.0


def test_the_milestone_is_copied_from_beside_the_tasks_module(tmp_path: Path) -> None:
    run = fake_run(tmp_path)
    (greenfield.artifacts_of(run) / "epics").mkdir(parents=True)
    milestone = run.benchmark.root / "milestones" / "m1"
    milestone.mkdir(parents=True)
    (milestone / greenfield.MILESTONE_FILE).write_text("# m\n", encoding="utf-8")

    greenfield.seed_milestone(run, FIXTURE)

    kept = list(greenfield.artifacts_of(run).glob(f"products/*/milestones/m1/{greenfield.MILESTONE_FILE}"))
    assert len(kept) == 1, kept
    assert kept[0] == greenfield.produced_milestone(run, FIXTURE)
    assert not (run.stage / "docs" / "milestones").exists()
    assert (run.stage / BOOKS_DIR / "api").is_dir()


def test_the_milestone_finds_its_product_when_the_round_sits_inside_the_operators_artifacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = fake_run(tmp_path)
    base = tmp_path / "home-config.toml"
    base.write_text(f'artifacts_dir = "{tmp_path.as_posix()}"\n', encoding="utf-8")
    run.config = homeconfig.materialize(base, {}, tmp_path / "config.toml", stage=run.stage)
    monkeypatch.setenv(core_config.ARTIFACTS_DIR_ENV, str(tmp_path))
    (greenfield.artifacts_of(run) / "epics").mkdir(parents=True)
    milestone = run.benchmark.root / "milestones" / "m1"
    milestone.mkdir(parents=True)
    (milestone / greenfield.MILESTONE_FILE).write_text("# m\n", encoding="utf-8")

    with run_scope(run.config):
        greenfield.seed_milestone(run, FIXTURE)
        produced = greenfield.produced_milestone(run, FIXTURE)

    assert produced.is_relative_to(greenfield.artifacts_of(run))
    assert produced.is_file()


def test_a_missing_milestone_is_named(tmp_path: Path) -> None:
    with pytest.raises(TrialError, match="no milestone at"):
        greenfield.seed_milestone(fake_run(tmp_path), FIXTURE)


def test_decision_records_land_in_the_product_folder_and_no_docs_decisions_is_made(tmp_path: Path) -> None:
    run = fake_run(tmp_path)
    records = run.benchmark.root / "records"
    records.mkdir(parents=True)
    (records / "0001.md").write_text("# one\n", encoding="utf-8")

    greenfield.seed_decision_records(run, FIXTURE)

    kept = list(greenfield.artifacts_of(run).glob("products/*/0001.md"))
    assert [path.read_text(encoding="utf-8") for path in kept] == ["# one\n"]
    assert not (run.stage / "docs" / "decisions").exists()
    assert not (greenfield.artifacts_of(run) / "docs" / "decisions").exists()


def test_a_book_kept_in_the_repo_takes_the_records_in_its_product_folder(tmp_path: Path) -> None:
    run = fake_run(tmp_path)
    records = run.benchmark.root / "records"
    records.mkdir(parents=True)
    (records / "0001.md").write_text("# one\n", encoding="utf-8")
    replay.keep_book_in_repo(run.stage)

    greenfield.seed_decision_records(run, FIXTURE)

    assert (run.stage / "product" / "0001.md").read_text(encoding="utf-8") == "# one\n"
    assert not (run.stage / "docs" / "decisions").exists()


def test_a_fixture_has_no_decision_records_path() -> None:
    assert not hasattr(FIXTURE, "decision_records_path")


def test_missing_decision_records_are_named(tmp_path: Path) -> None:
    with pytest.raises(TrialError, match="no decision records at"):
        greenfield.seed_decision_records(fake_run(tmp_path), FIXTURE)


def test_a_surface_names_a_repo_only_on_a_folder(tmp_path: Path) -> None:
    single = greenfield.Surface(service="api", service_root="api", repo="x")
    with pytest.raises(TrialError, match="stages one repo"):
        greenfield.surface_root(fake_run(tmp_path), single)
    folder = folder_run(tmp_path)
    with pytest.raises(TrialError, match="name one of"):
        greenfield.surface_root(folder, greenfield.Surface(service="api", service_root="api"))


def test_a_folder_seeds_each_surfaces_book_in_its_member_folder_of_the_docs_home(tmp_path: Path) -> None:
    run = folder_run(tmp_path)
    seed_milestone_source(run)

    greenfield.seed_milestone(run, FOLDER_FIXTURE)

    books = run.stage / DOCS / BOOKS_DIR
    assert (books / "api_service" / "api" / "service.py").is_file()
    assert (books / "web_app" / "web" / "service.py").is_file()
    assert not (books / PRODUCTS[0]).exists()
    assert not (books / "api").exists()
    assert not (books / "web").exists()


def test_init_starts_each_surface_in_its_member(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run = folder_run(tmp_path)
    seed_milestone_source(run)
    calls: list[tuple[list[str], Path]] = []

    def cli(*argv: str, cwd: Path, **_: object) -> CommandResult:
        calls.append((list(argv), cwd))
        return CommandResult(argv=argv, returncode=0, log=tmp_path / "log")

    monkeypatch.setattr(run, "cli", cli, raising=False)
    monkeypatch.setattr(greenfield, "stablemate_checkout", lambda _run: tmp_path)

    with run_scope(run.config):
        greenfield.run_init(run, FOLDER_FIXTURE)

    assert [cwd for _, cwd in calls] == [run.stage / PRODUCTS[0], run.stage / PRODUCTS[1]]
    for argv, cwd in calls:
        assert argv[argv.index("init") - 1 : argv.index("init") + 1] == ["farrier", "init"]
        assert argv[argv.index("--repo") + 1] == str(cwd)
        assert "workhorse-coder" not in argv
    home = run.stage / DOCS
    assert (home / "products" / PRODUCTS[0] / "milestones" / "m1" / greenfield.MILESTONE_FILE).is_file()
    assert not (home / "docs" / "milestones").exists()
    assert (home / BOOKS_DIR / "web_app" / "web").is_dir()
    assert (home / "products" / PRODUCTS[0] / "0001.md").is_file()
    assert not (home / "docs" / "decisions").exists()
    assert not (run.stage / PRODUCTS[0] / "docs" / "milestones").exists()


def test_a_phase_runs_in_the_code_repo_on_the_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run = folder_run(tmp_path)
    seen: list[tuple[list[str], Path, dict[str, str]]] = []

    def cli(*argv: str, cwd: Path, env: dict[str, str], **_: object) -> CommandResult:
        seen.append((list(argv), cwd, env))
        return CommandResult(argv=argv, returncode=0, log=tmp_path / "log")

    monkeypatch.setattr(run, "cli", cli, raising=False)
    monkeypatch.setattr(greenfield, "stablemate_checkout", lambda _run: tmp_path)

    greenfield.run_phase(run, FOLDER_FIXTURE, "author", "workhorse-author", "run")

    argv, cwd, env = seen[0]
    assert argv[argv.index("--workspace") + 1] == "desk"
    assert cwd == run.stage / PRODUCTS[0]
    assert env["AGENT_REPO_DIR"] == str(run.stage / PRODUCTS[0])


def test_the_baseline_is_committed_in_every_member(tmp_path: Path) -> None:
    run = folder_run(tmp_path)
    for name in (*PRODUCTS, DOCS):
        (run.stage / name / "scaffold.txt").write_text("x\n", encoding="utf-8")
    before = {name: greenfield.git_commits(run.stage / name) for name in (*PRODUCTS, DOCS)}

    greenfield.ignore_agent_runtime(run)
    greenfield.commit_baseline(run)

    for name in (*PRODUCTS, DOCS):
        assert greenfield.git_commits(run.stage / name) == before[name] + 1
        assert greenfield.IGNORE_HEADER in (run.stage / name / ".gitignore").read_text(encoding="utf-8")


def test_the_rounds_own_ledger_never_dirties_the_repo_it_builds(tmp_path: Path) -> None:
    run = fake_run(tmp_path)
    init_repo(run.stage, {"main.go": "package main\n"})
    run.write_json(greenfield.runs_dir(run) / "init" / "run.json", {"rc": 0})

    greenfield.ignore_agent_runtime(run)
    greenfield.commit_baseline(run)
    run.write_json(phase_ledger.ledger_path(run), [{"phase": "coder"}])
    run.write_json(greenfield.runs_dir(run) / "coder" / "run.json", {"rc": None})

    assert git(run.stage, "status", "--porcelain") == ""
    assert git(run.stage, "ls-files", ".round") == ""


def test_the_rounds_own_records_stay_out_of_every_staged_repo(tmp_path: Path) -> None:
    run = folder_run(tmp_path)
    greenfield.ignore_agent_runtime(run)
    greenfield.commit_baseline(run)

    run.write_json(greenfield.runs_dir(run) / "author" / "run.json", {"rc": 0})
    run.write_json(replay.trials_dir(run) / "trials.json", [])
    operator_gates.record_gate(run, {"gate": "g", "action": "parked"})

    for name in (*PRODUCTS, DOCS):
        assert git(run.stage / name, "status", "--porcelain") == ""


def test_commits_are_summed_across_members(tmp_path: Path) -> None:
    run = folder_run(tmp_path)
    total = sum(greenfield.git_commits(repo) for repo in greenfield.repos_of(run))
    assert total == 3
    assert greenfield.home_of(run) == run.stage / DOCS


def test_farrier_init_accepts_every_option_the_round_passes(tmp_path: Path) -> None:
    cli = pytest.importorskip("farrier.cli")
    surface = greenfield.Surface(
        service="api", service_root="api", packs="go", scaffolds="go:api", init_cmd="go mod init x", marker="go.mod"
    )
    fixture = greenfield.Fixture(milestone="m", surfaces=(surface,), packs="general", docs_scaffold="docs")

    args = cli._build_parser().parse_args(["init", *fixture.flags(tmp_path, surface)])

    assert args.repo == tmp_path
    assert (args.service, args.service_root, args.marker) == ("api", "api", "go.mod")
    assert (args.packs, args.scaffolds) == ("general,go", "docs,go:api")
    assert (args.init_cmd, args.assistants) == ("go mod init x", "claude,codex")


@pytest.mark.parametrize(("make_run", "fixture"), [(fake_run, FIXTURE), (folder_run, FOLDER_FIXTURE)])
def test_a_phase_keeps_its_artifacts_inside_the_round(
    tmp_path: Path, make_run: Callable[[Path], Run], fixture: greenfield.Fixture
) -> None:
    run = make_run(tmp_path)
    env = greenfield.phase_env(run, fixture, "author")
    assert Path(env[core_config.ARTIFACTS_DIR_ENV]).is_relative_to(tmp_path)


def test_epics_are_read_from_the_rounds_artifacts_by_their_slug(tmp_path: Path) -> None:
    run = fake_run(tmp_path)
    milestone = greenfield.produced_milestone(run, FIXTURE)
    milestone.parent.mkdir(parents=True)
    milestone.write_text("---\nepics: [shorten-links]\n---\n", encoding="utf-8")
    for folder, slug in (("STAG-01", "shorten-links"), ("STAG-02", "stray")):
        epic = greenfield.artifacts_of(run) / "epics" / folder / "epic.md"
        epic.parent.mkdir(parents=True)
        epic.write_text(f"---\nslug: {slug}\n---\n", encoding="utf-8")
    assert greenfield.unlisted_epics(run, FIXTURE) == ["STAG-02"]


def test_the_score_counts_the_stories_of_the_epics_the_milestone_lists(tmp_path: Path) -> None:
    run = fake_run(tmp_path)
    milestone = greenfield.produced_milestone(run, FIXTURE)
    milestone.parent.mkdir(parents=True)
    milestone.write_text("---\nepics: [shorten-links]\n---\n", encoding="utf-8")
    epics = greenfield.artifacts_of(run) / "epics"
    for epic, slug, story, status in (
        ("STAG-01", "shorten-links", "STAG-11", "QA passed"),
        ("STAG-01", "shorten-links", "STAG-12", "Not started"),
        ("STAG-02", "stray", "STAG-21", "QA passed"),
    ):
        folder = epics / epic / "stories" / story
        folder.mkdir(parents=True)
        (epics / epic / "epic.md").write_text(f"---\nslug: {slug}\nlines: [R1]\n---\n# e\n", encoding="utf-8")
        (folder / "story.md").write_text(f"---\nstatus: {status}\n---\n# s\n", encoding="utf-8")

    stories = greenfield.round_stories(run, FIXTURE)
    journeys = greenfield.structural_only([{"id": "open-a-link", "title": "Open a link", "text": ""}], stories)

    assert [s["slug"] for s in stories] == ["STAG-11", "STAG-12"]
    assert [j["level"] for j in journeys] == [1]
    assert "  stories done: 1/2" in greenfield.journey_table(journeys, stories)


def test_author_and_coder_work_the_rounds_own_milestone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    run = folder_run(tmp_path)
    seed_milestone_source(run)
    greenfield.seed_milestone(run, FOLDER_FIXTURE)
    phases: dict[str, tuple[str, ...]] = {}
    monkeypatch.setattr(greenfield, "find_epics", lambda _root: [tmp_path])
    monkeypatch.setattr(greenfield, "run_phase", lambda _run, _fixture, phase, *argv: phases.update({phase: argv}))

    greenfield.run_author(run, FOLDER_FIXTURE)
    greenfield.run_coder(run, FOLDER_FIXTURE)

    for argv in (phases["author"], phases["coder"]):
        assert argv[argv.index("--milestone") + 1] == FOLDER_FIXTURE.slug
