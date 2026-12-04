"""A story's change is read by the review flow, its findings are filed for the dev owner, and its repair is closed by a fresh reading."""
from __future__ import annotations

import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal
from unittest.mock import patch

import pytest

from workhorse._vendor.stablemate_core import config as core_config
from workhorse.pyflow import park as pyflow_park
from workhorse.pyflow.engine import RunEnv

from coder.dev.fake_agent import FINDINGS, OPERATOR_ANSWER, REPAIR_FINDING, FakeAgent, git_head
from coder.dev.story import EPIC, STORY
from workhorse_workflows.coder.dev.flow import Dev
from workhorse_workflows.coder.dev.reviewing import _code_moved
from workhorse_workflows.coder.review.nodes import record_review, stored_review
from workhorse_workflows.coder.shared import work
from workhorse_workflows.coder.shared.owner import MAX_LAPS
from workhorse_workflows.coder.shared.schemas.review import RepoRange, ReviewReport

Drive = Callable[..., Any]
Env = Callable[..., RunEnv]


def _answers(seen: list[str]) -> Callable[..., None]:
    def answered(path: Path, **kwargs: Any) -> None:
        seen.append(path.read_text(encoding="utf-8"))
        path.write_text(f"STATUS: ANSWERED\n\n{OPERATOR_ANSWER}\n", encoding="utf-8")

    return answered


def make_dev(
    docs: Path,
    operator_mode: Literal["auto", "human", "operator"] = "auto",
    worklist_dir: str = "",
) -> Dev:
    return Dev(story=STORY, epic=EPIC, operator_mode=operator_mode, worklist_dir=worklist_dir)


def spec_review(docs: Path) -> Path:
    return core_config.ensure_artifacts_repo() / "specs" / STORY / "review.json"


def test_the_story_is_read_by_the_review_flow_and_its_confirmed_findings_are_filed(
    docs: Path, workspace: dict[str, Path], env: Env, drive_flow: Drive
) -> None:
    """The dev owner is shown what the review confirmed, under the ids it answers by."""
    agent = FakeAgent(workspace)

    result = drive_flow(make_dev(docs), env(), agent)

    assert agent.review_counts()["review-read"] == 2, agent.review_counts()
    assert agent.review_counts()["review-verify"] == 1, agent.review_counts()
    assert agent.review_args_for("review-read")[0]["has_story"] is True
    (turn,) = agent.args_for("dev-review")
    assert f"### {STORY}/review-1.1" in str(turn["findings"]), turn
    assert f"### {STORY}/review-1.2" in str(turn["findings"]), turn
    saved = json.loads(spec_review(docs).read_text(encoding="utf-8"))
    assert saved["filed"] == [f"{STORY}/review-1.1", f"{STORY}/review-1.2"], saved
    assert result.settled == [f"{STORY}/review-1.1"], result


def test_a_review_that_read_nothing_blocks_to_the_operator_with_its_top_line(
    docs: Path, workspace: dict[str, Path], env: Env, drive_flow: Drive
) -> None:
    """An unread story never goes on silently."""
    agent = FakeAgent(workspace, read_fails=True)
    seen: list[str] = []

    with patch.object(pyflow_park, "wait_for_answer", _answers(seen)):
        drive_flow(make_dev(docs, operator_mode="human"), env(), agent)

    (gate,) = seen
    assert "Unread" in gate, gate
    assert agent.review_counts()["review-verify"] == 0, agent.review_counts()


def test_a_red_gate_lap_is_read_with_the_rest_of_the_repair_once_the_checks_pass(
    docs: Path, workspace: dict[str, Path], env: Env, drive_flow: Drive
) -> None:
    """A red gate sends only the dev owner back, and the reading after the checks pass covers every lap."""
    agent = FakeAgent(workspace, red=1)

    drive_flow(make_dev(docs), env(), agent)

    assert agent.counts()["dev-review"] == 2, agent.counts()
    first, second = agent.review_args_for("review-read")
    assert second["repos"][0]["base"] == first["repos"][0]["head"], second["repos"]
    assert second["repos"][0]["head"] == git_head(workspace["api"]), second["repos"]


def test_checks_that_pass_with_confirmed_findings_hand_the_repair_to_the_closing_reading(
    docs: Path, workspace: dict[str, Path], env: Env, drive_flow: Drive
) -> None:
    """Each confirmed finding is marked, and the marks reach `review.json` with a recomputed top line."""
    agent = FakeAgent(workspace)

    drive_flow(make_dev(docs), env(), agent)

    (closing,) = agent.review_args_for("review-close")
    assert [f["id"] for f in closing["findings"]] == [f"{STORY}/review-1.1", f"{STORY}/review-1.2"]
    assert "fixed" in closing["findings"][0]["answer"], closing
    assert "Reason" in closing["findings"][1]["answer"], closing
    saved = json.loads(spec_review(docs).read_text(encoding="utf-8"))
    assert [m["outcome"] for m in saved["marks"]] == ["closed", "closed"], saved
    assert saved["summary"].endswith("2 confirmed, 2 closed, 0 declined and accepted, 0 open."), saved["summary"]


def test_a_finding_the_closing_reading_holds_open_sends_a_repair_lap_that_names_it(
    docs: Path, workspace: dict[str, Path], env: Env, drive_flow: Drive
) -> None:
    """An open mark is a failed check like a red gate, and the lap after it reaches `finish` when the next mark closes."""
    agent = FakeAgent(workspace, marks=(("open", "decline-accepted"),))

    result = drive_flow(make_dev(docs), env(), agent)

    first, second = agent.args_for("dev-review")
    assert "closing check holds these findings open" in str(second["report"]), second
    assert f"`{STORY}/review-1.1`" in str(second["report"]), second
    assert f"`{STORY}/review-1.2`" not in str(second["report"]), second
    assert result.status == "ready", result
    saved = json.loads(spec_review(docs).read_text(encoding="utf-8"))
    assert [m["outcome"] for m in saved["marks"]] == ["closed", "decline-accepted"], saved


def test_a_finding_already_marked_is_not_read_again(
    docs: Path, workspace: dict[str, Path], env: Env, drive_flow: Drive
) -> None:
    """The second closing reading is handed only the finding the first one held open."""
    agent = FakeAgent(workspace, marks=(("closed", "open"),))

    drive_flow(make_dev(docs), env(), agent)

    first, second = agent.review_args_for("review-close")
    assert [f["id"] for f in first["findings"]] == [f"{STORY}/review-1.1", f"{STORY}/review-1.2"]
    assert [f["id"] for f in second["findings"]] == [f"{STORY}/review-1.2"], second
    assert agent.review_counts()["review-close"] == 2, agent.review_counts()


def test_the_closing_reading_failing_twice_holds_every_finding_open(
    docs: Path, workspace: dict[str, Path], env: Env, drive_flow: Drive
) -> None:
    """A reading that never answered closed nothing."""
    agent = FakeAgent(workspace, close_fails=2)

    drive_flow(make_dev(docs), env(), agent)

    second = agent.args_for("dev-review")[1]
    assert "closing check holds these findings open" in str(second["report"]), second
    assert "failed twice" in str(second["report"]), second


def test_the_repair_of_the_review_findings_is_read_from_the_heads_the_review_read(
    docs: Path, workspace: dict[str, Path], env: Env, drive_flow: Drive
) -> None:
    """A fix can break what worked before it, so the repair is read after it closes, and what that reading confirms is answered before the story finishes."""
    agent = FakeAgent(workspace, repair_finds=True)

    result = drive_flow(make_dev(docs), env(), agent)

    first, second, *_ = agent.review_args_for("review-read")
    assert second["repos"][0]["base"] == first["repos"][0]["head"], second["repos"]
    assert agent.counts()["dev-review"] == 2, agent.counts()
    assert "refuses a caller the check let through before" in str(agent.args_for("dev-review")[1]["findings"])
    assert result.status == "ready", result


def test_the_repair_of_a_repair_is_read_too(
    docs: Path, workspace: dict[str, Path], env: Env, drive_flow: Drive
) -> None:
    """Each reading starts where the last one ended, so the lap that answers the repair reading is read before the story finishes."""
    agent = FakeAgent(workspace, repair_finds=True)

    drive_flow(make_dev(docs), env(), agent)

    reads = agent.review_args_for("review-read")
    assert len(reads) == 3, agent.review_counts()
    assert [r["repos"][0]["base"] for r in reads[1:]] == [r["repos"][0]["head"] for r in reads[:-1]], reads
    assert reads[-1]["repos"][0]["head"] == git_head(workspace["api"])


def test_the_reading_of_a_repair_is_handed_the_findings_it_repairs(
    docs: Path, workspace: dict[str, Path], env: Env, drive_flow: Drive
) -> None:
    """The reader of a repair sees what the earlier reading confirmed, so it can check the repair against what worked before."""
    agent = FakeAgent(workspace, repair_finds=True)

    drive_flow(make_dev(docs), env(), agent)

    first, second, third = agent.review_args_for("review-read")
    assert first["repairs"] == [], first["repairs"]
    assert [r["issue"] for r in second["repairs"]] == [f["issue"] for f in FINDINGS], second
    assert REPAIR_FINDING["issue"] in [r["issue"] for r in third["repairs"]], third["repairs"]


def test_a_reading_that_keeps_finding_blocks_after_the_lap_budget(
    docs: Path, workspace: dict[str, Path], env: Env, drive_flow: Drive
) -> None:
    """A reviewer that confirms something in every repair sends the story to the operator, not round forever."""
    agent = _EveryReadFinds(workspace)
    seen: list[str] = []

    def gate(path: Path, **kwargs: Any) -> None:
        seen.append(path.read_text(encoding="utf-8"))
        raise _Stopped

    with patch.object(pyflow_park, "wait_for_answer", gate), pytest.raises(_Stopped):
        drive_flow(make_dev(docs, operator_mode="human"), env(), agent)

    assert "still confirms findings" in seen[0], seen
    assert agent.counts()["dev-review"] == MAX_LAPS + 1, agent.counts()


class _Stopped(Exception):
    pass


class _EveryReadFinds(FakeAgent):
    def _review_read(self, data: dict[str, Any], nth: int) -> dict[str, Any]:
        return {"status": "read", "candidates": [{**REPAIR_FINDING, "issue": f"repair {nth} breaks a caller"}]}


def test_a_commit_after_a_clean_reading_is_read_before_the_story_finishes(
    docs: Path, workspace: dict[str, Path], env: Env, drive_flow: Drive
) -> None:
    """A review turn that commits after a reading that confirmed nothing still leaves unread code, so it is read."""
    agent = FakeAgent(workspace, clean=True)

    drive_flow(make_dev(docs), env(), agent)

    first, second = agent.review_args_for("review-read")
    assert second["repos"][0]["base"] == first["repos"][0]["head"], second["repos"]


def test_the_findings_are_on_the_work_list_under_the_review_round(
    docs: Path, workspace: dict[str, Path], env: Env, drive_flow: Drive, tmp_path: Path
) -> None:
    """The ids are `<work id>/review-<n>.<k>`, and an unverified candidate is filed with its prefix."""
    agent = FakeAgent(workspace, unverified=True, also_fixed=(f"{STORY}/review-1.3",))
    parent = tmp_path / "parent-run"

    drive_flow(make_dev(docs, worklist_dir=str(parent)), env(), agent)

    items = work.findings_of(work.worklist(parent), STORY)
    by_id = {it.id: str(it.payload.get("issue")) for it in items}
    assert any(i.startswith("Unverified: ") for i in by_id.values()), by_id
    assert f"{STORY}/review-1.3" in by_id, by_id


QA = {
    "target": "web/app/routes/reports.tsx:516",
    "issue": "the empty state still shows the report tabs",
    "repair": "hide the tabs when no report is calculable",
    "category": "Bug",
    "score": 80,
}


def _sent_back(tmp_path: Path) -> Path:
    parent = tmp_path / "parent-run"
    work.file(work.worklist(parent), work.finding_items(STORY, "qa", 1, [QA]), by="qa")
    return parent


def test_a_qa_send_back_whose_repair_draws_a_finding_gets_one_more_review_lap(
    tmp_path: Path, docs: Path, workspace: dict[str, Path], env: Env, drive_flow: Drive
) -> None:
    """The repair of a send-back is read from the heads it started at, and what the reading confirms is answered before the story finishes."""
    parent = _sent_back(tmp_path)
    head = git_head(workspace["api"])
    agent = FakeAgent(workspace, also_fixed=(f"{STORY}/qa-1.1",))

    result = drive_flow(make_dev(docs, worklist_dir=str(parent)), env(), agent)

    assert agent.review_args_for("review-read")[0]["repos"][0]["base"] == head
    assert agent.counts()["dev-review"] == 2, agent.counts()
    assert f"{STORY}/review-1.1" in str(agent.args_for("dev-review")[1]["findings"])
    assert f"{STORY}/review-1.1" in result.settled, result


def test_a_clean_send_back_repair_finishes_after_exactly_one_read(
    tmp_path: Path, docs: Path, workspace: dict[str, Path], env: Env, drive_flow: Drive
) -> None:
    """A repair the review finds nothing in ends the story with the one reading."""
    parent = _sent_back(tmp_path)
    agent = FakeAgent(workspace, also_fixed=(f"{STORY}/qa-1.1",), clean=True)

    drive_flow(make_dev(docs, worklist_dir=str(parent)), env(), agent)

    assert agent.review_counts()["review-read"] == 1, agent.review_counts()
    assert agent.counts()["dev-review"] == 1, agent.counts()


def test_the_readings_of_a_send_back_cover_each_commit_once(
    tmp_path: Path, docs: Path, workspace: dict[str, Path], env: Env, drive_flow: Drive
) -> None:
    """However many laps a send-back takes, each reading starts where the last ended and the last ends at the final head."""
    parent = _sent_back(tmp_path)
    head = git_head(workspace["api"])
    agent = FakeAgent(workspace, also_fixed=(f"{STORY}/qa-1.1",), unanswered=1)

    drive_flow(make_dev(docs, worklist_dir=str(parent)), env(), agent)

    reads = [r["repos"][0] for r in agent.review_args_for("review-read")]
    assert [r["base"] for r in reads] == [head, *(r["head"] for r in reads[:-1])], reads
    assert reads[-1]["head"] == git_head(workspace["api"]), reads


def test_a_later_reading_keeps_the_heads_of_the_repos_it_did_not_read(tmp_path: Path) -> None:
    """A reading of one repo leaves the other repo's last read head where it was."""
    log = logging.getLogger("test")
    spec = str(tmp_path / "spec")
    first = [RepoRange(path="/w/api", base="a0", head="a1", dirty=False), RepoRange(path="/w/web", base="w0", head="w1", dirty=False)]
    record_review(log, ReviewReport(status="clean", reviewed=first), [], spec)
    record_review(log, ReviewReport(status="clean", reviewed=[RepoRange(path="/w/api", base="a1", head="a2", dirty=False)]), [], spec)

    held = stored_review(spec)

    assert held is not None
    assert {r.path: r.head for r in held.report.reviewed} == {"/w/api": "a2", "/w/web": "w1"}


def test_a_commit_of_the_spec_dir_alone_leaves_nothing_unread(
    workspace: dict[str, Path], git: Callable[..., Any], write: Callable[[Path, str], Path]
) -> None:
    """The run commits its own plan records, so only a change outside the spec dir counts as unread code."""
    api = workspace["api"]
    base = git_head(api)
    write(api / "specs" / "story" / "review.json", "{}\n")
    git(api, "add", "-A")
    git(api, "commit", "-qm", "docs: record the plan")

    assert not _code_moved(str(api), base, str(api / "specs" / "story"))
    write(api / "links.go", "package links\n")
    git(api, "add", "-A")
    git(api, "commit", "-qm", "fix: a repair")
    assert _code_moved(str(api), base, str(api / "specs" / "story"))


def test_a_confirmed_finding_merged_into_an_open_one_is_still_read_under_its_own_id(
    tmp_path: Path, docs: Path, workspace: dict[str, Path], env: Env, drive_flow: Drive
) -> None:
    """The ids the closing check reads are the ones the filing made, whichever older finding a new one merged."""
    parent = tmp_path / "parent-run"
    old = {**FINDINGS[0], "target": "api/links.go:3"}
    work.file(work.worklist(parent), work.finding_items(STORY, "review", 1, [old]), by="review")
    agent = FakeAgent(workspace, also_fixed=(f"{STORY}/review-1.1",))

    drive_flow(make_dev(docs, worklist_dir=str(parent)), env(), agent)

    saved = json.loads(spec_review(docs).read_text(encoding="utf-8"))
    merged = work.find(work.worklist(parent), f"{STORY}/review-1.1")
    assert merged is not None and merged.status == work.MERGED, merged
    assert saved["filed"] == [f"{STORY}/review-2.1", f"{STORY}/review-2.2"], saved
    read = {f["id"]: f["issue"] for f in agent.review_args_for("review-close")[0]["findings"]}
    assert read == {
        fid: confirmed["issue"] for fid, confirmed in zip(saved["filed"], saved["report"]["confirmed"], strict=True)
    }, read
