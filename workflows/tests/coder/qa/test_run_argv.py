"""The argument list of a book run names calls with `--only` only when it has some, because an empty `--only` is refused."""

from __future__ import annotations

import logging

from workhorse_workflows.coder.qa.nodes import _run_argv


def test_a_run_of_no_named_calls_leaves_the_only_flag_out() -> None:
    assert "--only" not in _run_argv("services.api", [], "copy", "out")


def test_a_run_of_named_calls_joins_them_after_the_only_flag() -> None:
    argv = _run_argv("services.api", ["AddTodo", "FindTodos"], "copy", "out")
    assert argv[argv.index("--only") + 1] == "AddTodo,FindTodos"


def test_a_fresh_run_reloads_the_data_first() -> None:
    assert "--fresh-data" in _run_argv("services.api", [], "copy", "out", fresh=True)
    assert "--fresh-data" not in _run_argv("services.api", [], "copy", "out")


def test_no_run_passes_a_flag_for_videos() -> None:
    assert "--keep-videos" not in _run_argv("services.api", [], "copy", "out")
    assert "--keep-videos" not in _run_argv("services.api", ["AddTodo"], "copy", "out", journeys=["One"], fresh=True)


def test_journeys_with_no_named_calls_run_partial_one_flag_each() -> None:
    argv = _run_argv("services.api", [], "copy", "out", journeys=["One", "Two words"])

    assert "--only" not in argv and "--partial" in argv
    assert [argv[i + 1] for i, arg in enumerate(argv) if arg == "--journey"] == ["One", "Two words"]


def test_named_calls_win_over_journeys_in_one_argument_list() -> None:
    argv = _run_argv("services.api", ["AddTodo"], "copy", "out", journeys=["One"])

    assert "--journey" not in argv and "--partial" not in argv


def test_a_play_carries_the_holder_of_the_copy_so_it_may_reset_its_data(monkeypatch, tmp_path) -> None:
    from workhorse_workflows.coder.qa import nodes

    seen: dict[str, str] = {}

    def run(argv, cwd=None, env=None, timeout=None):
        seen.update(env or {})
        return type("Done", (), {"returncode": 0, "stdout": "", "stderr": ""})()

    monkeypatch.setattr(nodes, "run_tool", run)
    monkeypatch.setattr(nodes, "stack_env", lambda root, near="", lease="": {"STABLEMATE_LEASE": lease, "STABLEMATE_LEASE_HOLDER": "41"})
    nodes.play_tool(["x"], tmp_path, 5, nodes.stack_env(tmp_path, lease="story-7"))
    assert (seen["STABLEMATE_LEASE_HOLDER"], seen["STABLEMATE_LEASE"]) == ("41", "story-7")


def test_the_run_play_starts_in_the_code_checkout(monkeypatch, tmp_path) -> None:
    from workhorse_workflows.coder.qa import nodes

    code = tmp_path / "acme"
    (code / ".git").mkdir(parents=True)
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(tmp_path / "book-home"))
    seen: list[object] = []

    def run(argv, cwd=None, env=None, timeout=None):
        seen.append(cwd)
        return type("Done", (), {"returncode": 0, "stdout": "", "stderr": ""})()

    monkeypatch.setattr(nodes, "run_tool", run)
    play = nodes.book_run(
        logging.getLogger("t"), "api", ["AddTodo"], "copy", str(tmp_path / "out"), repo_dir=str(code)
    )

    assert play.exit_code == 0
    assert seen == [code.resolve()]


def _listing(*journeys: str):
    return lambda root, modules: {module: set(journeys) for module in modules}


def _direct_plays(monkeypatch, tmp_path, codes):
    from workhorse_workflows.coder.qa import nodes

    code = tmp_path / "acme"
    (code / ".git").mkdir(parents=True)
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(tmp_path / "book-home"))
    plays: list[tuple[list[str], float | None]] = []
    answers = iter(codes)

    def run(argv, cwd=None, env=None, timeout=None):
        plays.append((argv, timeout))
        return type("Done", (), {"returncode": next(answers), "stdout": "", "stderr": ""})()

    monkeypatch.setattr(nodes, "run_tool", run)
    monkeypatch.setattr(nodes, "_named_by_module", _listing("First", "Second words"))
    play = nodes.book_run(
        logging.getLogger("t"), "api", ["AddTodo"], "copy", str(tmp_path / "out"),
        journeys=["First", "Second words"], repo_dir=str(code), direct=True,
    )
    return play, plays


def test_the_calls_play_skips_the_direct_journeys_that_just_passed(monkeypatch, tmp_path) -> None:
    play, plays = _direct_plays(monkeypatch, tmp_path, [0, 0])

    assert play.exit_code == 0
    journeys_argv, calls_argv = plays[0][0], plays[1][0]
    assert "--only" not in journeys_argv and "--skip-journey" not in journeys_argv
    assert calls_argv[calls_argv.index("--only") + 1] == "AddTodo"
    assert [calls_argv[i + 1] for i, arg in enumerate(calls_argv) if arg == "--skip-journey"] == ["First", "Second words"]


def test_a_failed_journeys_play_leaves_no_calls_play_and_no_skips(monkeypatch, tmp_path) -> None:
    play, plays = _direct_plays(monkeypatch, tmp_path, [1, 0])

    assert play.exit_code == 1
    assert len(plays) == 1
    assert "--skip-journey" not in plays[0][0]


def test_a_calls_play_with_no_journeys_before_it_carries_no_skips(monkeypatch, tmp_path) -> None:
    from workhorse_workflows.coder.qa import nodes

    argv = nodes._run_argv("services.api", ["AddTodo"], "copy", "out")
    assert "--skip-journey" not in argv


def test_the_run_play_reads_the_copy_the_run_brought_up_not_one_named_after_the_app(monkeypatch, tmp_path) -> None:
    from workhorse_workflows.coder.qa import nodes
    from workhorse_workflows.coder.qa.apps import ServiceApp

    artifacts = tmp_path / "artifacts"
    (artifacts / ".git").mkdir(parents=True)
    app = tmp_path / "app"
    (app / ".git").mkdir(parents=True)
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(tmp_path / "book-home"))
    seen: list[str] = []

    def stack_env(root, near="", lease="", repo_dir=""):
        seen.append(repo_dir)
        return {}

    def run(argv, cwd=None, env=None, timeout=None):
        return type("Done", (), {"returncode": 0, "stdout": "", "stderr": ""})()

    monkeypatch.setattr(nodes, "service_app", lambda repo_dir, workspace, service: ServiceApp(package="services", app=app, cwd=app))
    monkeypatch.setattr(nodes, "stack_env", stack_env)
    monkeypatch.setattr(nodes, "run_tool", run)
    play = nodes.book_run(
        logging.getLogger("t"), "api", ["AddTodo"], "copy", str(tmp_path / "out"), repo_dir=str(artifacts),
        cells={"services.api": "listing"}, module="services.api",
    )

    assert play.exit_code == 0
    assert seen == [str(artifacts), str(artifacts)]


def test_a_play_over_cells_reloads_the_data_the_journeys_before_it_left(monkeypatch, tmp_path) -> None:
    from workhorse_workflows.coder.qa import nodes

    code = tmp_path / "acme"
    (code / ".git").mkdir(parents=True)
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(tmp_path / "book-home"))
    plays: list[list[str]] = []

    def run(argv, cwd=None, env=None, timeout=None):
        plays.append(argv)
        return type("Done", (), {"returncode": 0, "stdout": "", "stderr": ""})()

    monkeypatch.setattr(nodes, "run_tool", run)
    monkeypatch.setattr(nodes, "_named_by_module", _listing("First"))
    for fresh in (True, False):
        nodes.book_run(
            logging.getLogger("t"), "api", [], "copy", str(tmp_path / "out"), journeys=["First"], fresh=fresh,
            repo_dir=str(code), cells={"services.api": "listing"}, module="services.api",
        )

    assert ["--cells" in argv for argv in plays] == [False, True, False, True]
    assert ["--fresh-data" in argv for argv in plays] == [True, True, False, False]
