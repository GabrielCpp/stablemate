"""Staging a folder of repositories: the copied history, the ledger's repos and the data commit."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from smoke import git
from test_runner import MakeBenchmark, smoke

from paddock import fs, names
from paddock.loader import Benchmark
from paddock.names import RunName
from paddock.runner import Run, RunError, execute


def add_folder(parent: Path, name: str) -> Path:
    folder = parent / name
    folder.mkdir(parents=True)
    (folder / "README.md").write_text(f"{name}\n", encoding="utf-8")
    return folder


def make_folder_of_repos(benchmark: Benchmark) -> tuple[Path, Path]:
    for entry in benchmark.data.iterdir():
        if entry.is_dir():
            fs.remove_tree(entry)
        else:
            entry.unlink()
    return add_folder(benchmark.data, "api"), add_folder(benchmark.data, "web")


def test_each_folder_of_bench_is_staged_as_a_repo_under_its_name(
    make_benchmark: MakeBenchmark, root: Path, repo: Path
) -> None:
    benchmark = make_benchmark()
    api, _web = make_folder_of_repos(benchmark)
    (api / "more.txt").write_text("more\n", encoding="utf-8")
    result = execute(*smoke(benchmark), root=root, checkout=repo)
    assert (result.stage / "api" / "more.txt").is_file()
    assert (result.stage / "web" / "README.md").read_text(encoding="utf-8") == "web\n"
    assert git(result.stage / "api", "status", "--porcelain") == ""
    assert git(result.stage / "web", "remote") == ""


def test_the_data_commit_follows_every_file_of_every_folder(
    make_benchmark: MakeBenchmark, root: Path, repo: Path
) -> None:
    benchmark = make_benchmark()
    _api, web = make_folder_of_repos(benchmark)
    first = execute(*smoke(benchmark), root=root, checkout=repo)
    assert first.name.data_commit == names.data_commit(benchmark.data)
    (web / "more.txt").write_text("more\n", encoding="utf-8")
    second = execute(*smoke(benchmark), root=root, checkout=repo)
    assert second.name.data_commit != first.name.data_commit


def test_the_ledger_lists_each_staged_repos_head(
    make_benchmark: MakeBenchmark, root: Path, repo: Path
) -> None:
    benchmark = make_benchmark()
    make_folder_of_repos(benchmark)
    result = execute(*smoke(benchmark), root=root, checkout=repo)
    ledger = json.loads((result.result / "ledger.json").read_text(encoding="utf-8"))
    assert set(ledger["repos"]) == {"api", "web"}
    assert all(len(head) == 40 for head in ledger["repos"].values())


def test_a_bench_with_no_folder_is_refused(
    make_benchmark: MakeBenchmark, root: Path, repo: Path
) -> None:
    benchmark = make_benchmark()
    fs.remove_tree(benchmark.data / "smoke")
    with pytest.raises(RunError, match="holds no folder"):
        execute(*smoke(benchmark), root=root, checkout=repo)


def bare_run(benchmark: Benchmark, workspace: Path) -> Run:
    return Run(
        task=benchmark.task("smoke"),
        name=RunName(benchmark.name, "smoke", "d", "s", 0),
        stage=workspace / "stage",
        scratch=workspace / "scratch",
        workspace=workspace,
        config=workspace / "config.toml",
        data=benchmark.data,
        benchmark=benchmark,
        echo=False,
    )


def test_run_repo_is_the_folder_named_like_the_benchmark(
    make_benchmark: MakeBenchmark, tmp_path: Path
) -> None:
    benchmark = make_benchmark()
    add_folder(benchmark.data, "artifacts")
    handle = bare_run(benchmark, tmp_path / "ws")
    assert dict(handle.repos) == {"artifacts": handle.stage / "artifacts", "smoke": handle.stage / "smoke"}
    assert handle.repo == handle.stage / "smoke"


def test_a_folder_of_repos_run_maps_each_child_to_its_place_in_the_stage(
    make_benchmark: MakeBenchmark, tmp_path: Path
) -> None:
    benchmark = make_benchmark()
    make_folder_of_repos(benchmark)
    handle = bare_run(benchmark, tmp_path / "ws")
    assert dict(handle.repos) == {"api": handle.stage / "api", "web": handle.stage / "web"}


def test_repo_on_a_folder_of_repos_names_the_repos_and_the_way_to_reach_one(
    make_benchmark: MakeBenchmark, tmp_path: Path
) -> None:
    benchmark = make_benchmark()
    make_folder_of_repos(benchmark)
    handle = bare_run(benchmark, tmp_path / "ws")
    with pytest.raises(RunError, match=r"api, web.*run\.repos"):
        handle.repo


def test_cli_without_a_cwd_on_a_folder_of_repos_raises(
    make_benchmark: MakeBenchmark, tmp_path: Path
) -> None:
    benchmark = make_benchmark()
    make_folder_of_repos(benchmark)
    handle = bare_run(benchmark, tmp_path / "ws")
    with pytest.raises(RunError, match="several repos"):
        handle.cli(sys.executable, "-c", "pass")


def test_cli_in_one_repo_of_a_folder_of_repos_works(
    make_benchmark: MakeBenchmark, tmp_path: Path
) -> None:
    benchmark = make_benchmark()
    make_folder_of_repos(benchmark)
    handle = bare_run(benchmark, tmp_path / "ws")
    handle.stage.mkdir(parents=True)
    (handle.stage / "api").mkdir()
    assert handle.cli(sys.executable, "-c", "pass", cwd=handle.repos["api"]).ok


def test_data_commit_digests_names_and_contents_and_is_empty_without_a_folder(tmp_path: Path) -> None:
    folder = tmp_path / "bench"
    assert names.data_commit(folder) == ""
    add_folder(folder, "api")
    first = names.data_commit(folder)
    assert len(first) == 40
    assert names.data_commit(folder) == first
    (folder / "api" / "README.md").write_text("changed\n", encoding="utf-8")
    changed = names.data_commit(folder)
    assert changed != first
    (folder / "api" / "README.md").rename(folder / "api" / "OTHER.md")
    assert names.data_commit(folder) != changed
