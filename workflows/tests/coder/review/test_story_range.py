"""A story's own review range: its first commit, and the repos that hold its work."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader
from workhorse.pyflow.engine import RunEnv

from _epics import spec_dir
from coder.review.scripted import READ, VERIFY, ScriptedAgent, candidate, confirmed, read, verified
from coder.review.test_flow import commit, story_work
from workhorse_workflows.coder.review import review as review_module
from workhorse_workflows.coder.review.nodes import stored_review
from workhorse_workflows.coder.review.review import Review

PROMPTS = Path(review_module.__file__).parent / "prompts"

Drive = Callable[..., Any]
Env = Callable[..., RunEnv]
Git = Callable[..., Any]
Write = Callable[[Path, str], Path]


def test_a_story_is_read_from_its_own_first_commit(
    workspace: dict[str, Path], story: str, env: Env, drive_as: Drive, git: Git, write: Write
) -> None:
    api = workspace["api"]
    git(api, "reset", "-q", "--hard", "main")
    commit(git, write, api, "other", "OTHER-1")
    commit(git, write, api, "mine", story)
    agent = ScriptedAgent({READ: [read()]})

    drive_as(Review(work=story_work(story)), env(), agent)

    [first] = agent.args_for(READ)
    assert [(Path(r["path"]).name, r["base"] != "main") for r in first["repos"]] == [("api", True)], first


def test_a_repo_with_no_commit_of_the_story_and_a_clean_tree_is_left_out(
    workspace: dict[str, Path], story: str, env: Env, drive_as: Drive, git: Git, write: Write
) -> None:
    api = workspace["api"]
    git(api, "reset", "-q", "--hard", "main")
    commit(git, write, api, "mine", story)
    agent = ScriptedAgent({READ: [read()]})

    drive_as(Review(work=story_work(story)), env(), agent)

    [first] = agent.args_for(READ)
    assert [Path(r["path"]).name for r in first["repos"]] == ["api"], first


def test_a_later_reading_starts_where_the_last_one_ended_and_keeps_what_it_found(
    workspace: dict[str, Path], story: str, env: Env, drive_as: Drive, git: Git, write: Write
) -> None:
    api = workspace["api"]
    git(api, "reset", "-q", "--hard", "main")
    first_build = commit(git, write, api, "first", story)
    work = story_work(story)
    agent = ScriptedAgent({READ: [read(candidate()), read()], VERIFY: [verified(confirmed(1))]})
    found = drive_as(Review(work=work), env(), agent)
    assert found.read == {str(api): first_build}, found

    commit(git, write, api, "second", story)
    drive_as(Review(work=work.model_copy(update={"read": found.read})), env(), agent)

    [first, later] = agent.args_for(READ)
    assert [r["base"] for r in later["repos"]] == [first_build], later
    assert [r["story_start"] for r in later["repos"]] == [first["repos"][0]["base"]], later
    kept = stored_review(str(spec_dir(story)))
    assert kept is not None and [c.id for c in kept.cases] == [c.id for c in found.cases], kept


def test_a_later_reading_with_no_new_code_is_clean_without_a_turn(
    workspace: dict[str, Path], story: str, env: Env, drive_as: Drive, git: Git, write: Write
) -> None:
    api = workspace["api"]
    git(api, "reset", "-q", "--hard", "main")
    head = commit(git, write, api, "first", story)
    agent = ScriptedAgent({})

    report = drive_as(Review(work=story_work(story).model_copy(update={"read": {str(api): head}})), env(), agent)

    assert (report.status, agent.calls) == ("clean", [])


def test_a_story_built_before_others_is_read_without_their_commits(
    workspace: dict[str, Path], story: str, env: Env, drive_as: Drive, git: Git, write: Write
) -> None:
    api = workspace["api"]
    git(api, "reset", "-q", "--hard", "main")
    commit(git, write, api, "mine", story)
    first_own = git(api, "rev-parse", "HEAD").stdout.strip()
    commit(git, write, api, "other", "OTHER-1")
    other = git(api, "rev-parse", "HEAD").stdout.strip()
    commit(git, write, api, "again", story)
    last_own = git(api, "rev-parse", "HEAD").stdout.strip()
    agent = ScriptedAgent({READ: [read()]})

    drive_as(Review(work=story_work(story)), env(), agent)

    [args] = agent.args_for(READ)
    [target] = args["repos"]
    assert target["commits"] == [first_own, last_own], target
    prompt = Environment(loader=FileSystemLoader(PROMPTS)).get_template("_review-target.md").render(repos=[target])
    assert first_own in prompt and last_own in prompt and other not in prompt


def test_a_range_with_no_other_story_is_read_whole(
    workspace: dict[str, Path], story: str, env: Env, drive_as: Drive, git: Git, write: Write
) -> None:
    api = workspace["api"]
    git(api, "reset", "-q", "--hard", "main")
    commit(git, write, api, "mine", story)
    git(api, "commit", "-q", "--allow-empty", "-m", "chore(api): carry no story")
    agent = ScriptedAgent({READ: [read()]})

    drive_as(Review(work=story_work(story)), env(), agent)

    [args] = agent.args_for(READ)
    assert [r["commits"] for r in args["repos"]] == [[]], args
