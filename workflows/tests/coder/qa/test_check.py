"""The run proves the checker's tests before it believes them, and holds them once the builder repairs."""
from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

import pytest

from workhorse_workflows.coder.qa.check import accept_tests, close_check, hold_tests, open_check, prove_tests, stored_check, without_generated
from workhorse_workflows.coder.review.value import RepoRange
from workhorse_workflows.coder.qa.value import CheckProof, CheckRecord, QaCheckResult, QaDefect, QaRemark, StackCopy, StackTarget

LOG = logging.getLogger("test")
CRITERIA = ["A total adds its parts."]
TEST = "tests/test_total.py"
RED = "from app import total\n\n\ndef test_total_adds():\n    assert total(1, 2) == 3\n"


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def app(tmp_path: Path) -> Path:
    """A committed app whose total is wrong, with its book in the same repository."""
    root = tmp_path / "app"
    (root / "tests").mkdir(parents=True)
    (root / "agents.yml").write_text("repo:\n  name: app\nbook:\n  home: repo\n", encoding="utf-8")
    (root / "app.py").write_text("def total(a, b):\n    return a\n", encoding="utf-8")
    (root / "conftest.py").write_text("", encoding="utf-8")
    (root / ".gitignore").write_text("__pycache__/\n.pytest_cache/\n", encoding="utf-8")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "dev@example.com")
    _git(root, "config", "user.name", "dev")
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "feat: add totals")
    return root


@pytest.fixture
def spec(tmp_path: Path) -> Path:
    folder = tmp_path / "spec"
    folder.mkdir()
    return folder


def _defect(app: Path, **changes: object) -> QaDefect:
    name = "test_total_adds"
    held = {
        "id": "D1", "target": "app.py", "issue": "the total leaves a part out", "breaks": "criterion", "number": 1,
        "repo": str(app), "test": f"{TEST}::{name}", "failure": "assert 1 == 3",
        "command": f"{sys.executable} -m pytest -q -p no:cacheprovider {TEST}::{name}",
    }
    return QaDefect.model_validate(held | changes)


def _result(*defects: QaDefect, remarks: list[QaRemark] | None = None) -> QaCheckResult:
    return QaCheckResult(status="judged", defects=list(defects), remarks=remarks or [])


def _open(app: Path, spec: Path, criteria: list[str] | None = None) -> CheckRecord:
    return open_check(LOG, str(spec), criteria or CRITERIA, repo_dir=str(app))


def _prove(app: Path, spec: Path, result: QaCheckResult) -> CheckProof:
    return prove_tests(LOG, str(spec), result, [], StackTarget(), story_slug="STORY-1", repo_dir=str(app))


def _proven(app: Path, spec: Path) -> CheckRecord:
    _open(app, spec)
    (app / TEST).write_text(RED, encoding="utf-8")
    proof = _prove(app, spec, _result(_defect(app)))
    assert not proof.refused, proof.refused
    return proof.record


def test_a_failing_test_proves_its_defect_and_the_run_commits_it(app: Path, spec: Path) -> None:
    record = _proven(app, spec)

    assert [d.issue for d in record.defects] == ["the total leaves a part out"]
    assert _git(app, "show", "--name-only", "--format=", "HEAD") == TEST
    assert _git(app, "status", "--porcelain") == ""
    assert record.checked == {str(app): _git(app, "rev-parse", "HEAD")}


def test_a_change_to_the_product_is_refused_and_nothing_is_committed(app: Path, spec: Path) -> None:
    before = _git(app, "rev-parse", "HEAD")
    _open(app, spec)
    (app / TEST).write_text(RED, encoding="utf-8")
    (app / "app.py").write_text("def total(a, b):\n    return a + b\n", encoding="utf-8")

    proof = _prove(app, spec, _result(_defect(app)))

    assert "app.py` is not a test" in proof.refused
    assert _git(app, "rev-parse", "HEAD") == before


def test_a_page_the_checker_wrote_in_the_book_is_refused(app: Path, spec: Path) -> None:
    _open(app, spec)
    page = "services/api/proving/test_totals.py"
    (app / page).parent.mkdir(parents=True)
    (app / page).write_text(RED, encoding="utf-8")

    proof = prove_tests(LOG, str(spec), _result(), ["api"], StackTarget(), story_slug="STORY-1", repo_dir=str(app))

    assert f"{page}` is not a test" in proof.refused


def test_a_product_change_the_checker_committed_itself_is_refused(app: Path, spec: Path) -> None:
    _open(app, spec)
    (app / "app.py").write_text("def total(a, b):\n    return a + b\n", encoding="utf-8")
    _git(app, "commit", "-qam", "fix: add the parts")

    assert "app.py` is not a test" in _prove(app, spec, _result()).refused


def test_a_test_that_passes_makes_its_defect_a_remark(app: Path, spec: Path) -> None:
    _open(app, spec)
    (app / TEST).write_text(RED.replace("== 3", "== 1"), encoding="utf-8")

    proof = _prove(app, spec, _result(_defect(app)))

    assert not proof.refused, proof.refused
    assert proof.record.defects == []
    assert [r.issue for r in proof.record.remarks] == ["the total leaves a part out"]


@pytest.mark.parametrize(
    ("written", "changes", "reason"),
    [
        (RED.replace("import total", "import gone"), {}, "never reached an assertion"),
        (RED, {"failure": "assert 9 == 3"}, "does not hold the assertion line"),
        (RED, {"command": "echo no tests ran; exit 5"}, "ran no test"),
        (RED, {"command": ""}, "it needs a `test`"),
        (RED, {"test": "tests/test_other.py::test_total_adds"}, "is not a test file you wrote"),
        (RED, {"repo": "/elsewhere"}, "none of the repositories"),
    ],
    ids=["never started", "another failure", "ran nothing", "no command", "a file it did not write", "another repository"],
)
def test_a_test_that_shows_nothing_is_refused(
    app: Path, spec: Path, written: str, changes: dict[str, object], reason: str
) -> None:
    before = _git(app, "rev-parse", "HEAD")
    _open(app, spec)
    (app / TEST).write_text(written, encoding="utf-8")

    proof = _prove(app, spec, _result(_defect(app, **changes)))

    assert reason in proof.refused
    assert _git(app, "rev-parse", "HEAD") == before


def test_the_held_tests_are_red_until_the_builder_repairs_the_app(app: Path, spec: Path) -> None:
    record = _proven(app, spec)

    red = hold_tests(LOG, record, StackTarget())
    (app / "app.py").write_text("def total(a, b):\n    return a + b\n", encoding="utf-8")
    green = hold_tests(LOG, record, StackTarget())

    assert red.changed == [] and len(red.red) == 1 and "assert 1 == 3" in red.red[0]
    assert (green.changed, green.red) == ([], [])


@pytest.mark.parametrize("deleted", [False, True])
def test_a_test_the_builder_changed_or_deleted_is_named(app: Path, spec: Path, deleted: bool) -> None:
    record = _proven(app, spec)
    if deleted:
        (app / TEST).unlink()
    else:
        (app / TEST).write_text(RED.replace("== 3", "== 1"), encoding="utf-8")
    _git(app, "commit", "-qam", "test: change the total")

    assert hold_tests(LOG, record, StackTarget()).changed == [f"{app}/{TEST}"]


@pytest.mark.parametrize(
    ("line", "becomes", "changed"),
    [("EXPECTED = 1\n", "EXPECTED = 2\n", False), ("    assert total(1, 2) == 3\n", "    return\n    assert total(1, 2) == 3\n", True)],
    ids=["the builder's own line", "a way out of the checker's test"],
)
def test_only_the_checkers_lines_are_held_in_a_file_both_wrote(app: Path, spec: Path, line: str, becomes: str, changed: bool) -> None:
    own = "from app import total\n\nEXPECTED = 1\n\n\ndef test_total_answers():\n    assert total(1, 0) == EXPECTED\n"
    (app / TEST).write_text(own, encoding="utf-8")
    _git(app, "add", ".")
    _git(app, "commit", "-qm", "test: cover the total")
    _open(app, spec)
    (app / TEST).write_text(own + "\n\ndef test_total_adds():\n    assert total(1, 2) == 3\n", encoding="utf-8")
    record = _prove(app, spec, _result(_defect(app))).record
    text = (app / TEST).read_text(encoding="utf-8")
    (app / TEST).write_text(text.replace(line, becomes) + "\n\ndef test_total_of_nothing():\n    assert total(0, 0) == 0\n", encoding="utf-8")
    _git(app, "commit", "-qam", "test: move the total")

    assert hold_tests(LOG, record, StackTarget()).changed == ([f"{app}/{TEST}"] if changed else [])


@pytest.mark.parametrize(
    ("between", "changed"),
    [
        ("\n\ndef test_total_of_nothing():\n    assert total(0, 0) == 0\n", False),
        ("\n    return\n", True),
    ],
    ids=["a test of its own", "a line inside the checker's test"],
)
def test_the_builder_may_write_between_two_tests_of_the_checker_and_not_inside_one(app: Path, spec: Path, between: str, changed: bool) -> None:
    first = "\n\ndef test_total_adds():\n    expected = 3\n"
    rest = "\n    assert total(1, 2) == expected\n"
    second = "\n\ndef test_total_adds_more():\n    assert total(2, 2) == 4\n"
    _open(app, spec)
    (app / TEST).write_text("from app import total\n" + first + rest + second, encoding="utf-8")
    record = _prove(app, spec, _result(_defect(app))).record
    assert record is not None

    kept = first + between + rest + second if changed else first + rest + between + second
    (app / TEST).write_text("from app import total\n" + kept, encoding="utf-8")

    assert bool(hold_tests(LOG, record, StackTarget()).changed) is changed


def test_a_remark_about_a_generated_file_is_dropped(app: Path) -> None:
    kept, dropped = (QaRemark(target=target, issue="odd", category="Style", cause="c") for target in ("app.py:1", "AGENTS.md:3"))
    repos = [RepoRange(path=str(app), base="a", head="b", dirty=False, generated=["AGENTS.md"])]

    assert without_generated(_result(remarks=[kept, dropped]), repos).remarks == [kept]


def test_an_open_check_keeps_the_commits_it_started_from(app: Path, spec: Path) -> None:
    first = _open(app, spec)
    _git(app, "commit", "-q", "--allow-empty", "-m", "chore: move on")

    assert _open(app, spec).built == first.built


def test_a_closed_check_opens_again_for_other_criteria(app: Path, spec: Path) -> None:
    _proven(app, spec)
    assert close_check(LOG, str(spec)).closed

    again = _open(app, spec, ["A total rounds up."])

    assert not again.closed and again.defects == []
    assert stored_check(spec) == again


def test_each_test_runs_against_the_copy_of_its_service(app: Path, spec: Path) -> None:
    _open(app, spec)
    (app / TEST).write_text(RED, encoding="utf-8")
    held = StackTarget(copies=[
        StackCopy(lease="qa-api", services=["api"], env={"COPY": "of-api"}),
        StackCopy(lease="qa-web", services=["web"], env={"COPY": "of-web"}),
    ])
    shown = _defect(app)
    told = shown.model_copy(update={"service": "web", "command": f"echo served {'$'}COPY; {shown.command}"})

    unnamed = prove_tests(LOG, str(spec), _result(shown), [], held, story_slug="STORY-1", repo_dir=str(app))
    proof = prove_tests(LOG, str(spec), _result(told), [], held, story_slug="STORY-1", repo_dir=str(app))

    assert "Name the covered service" in unnamed.refused
    assert not proof.refused, proof.refused
    assert "served of-web" in hold_tests(LOG, proof.record, held).red[0]


def test_an_accepted_test_file_is_not_flagged_again_until_it_changes_again(app: Path, spec: Path) -> None:
    record = _proven(app, spec)
    (app / TEST).write_text(RED.replace("== 3", "== 1"), encoding="utf-8")
    _git(app, "commit", "-qam", "test: adjust total test")
    changed = hold_tests(LOG, record, StackTarget()).changed
    assert changed == [f"{app}/{TEST}"]

    accepted = accept_tests(LOG, str(spec), changed)
    assert hold_tests(LOG, accepted, StackTarget()).changed == []

    (app / TEST).write_text(RED.replace("== 3", "== 2"), encoding="utf-8")
    _git(app, "commit", "-qam", "test: adjust total test again")
    assert hold_tests(LOG, accepted, StackTarget()).changed == [f"{app}/{TEST}"]


@pytest.mark.parametrize(
    "rel_test",
    [
        "app/composeApp/src/commonTest/kotlin/com/acme/data/debug/DebugBridgeReviewTest.kt",
        "app/composeApp/src/iosX64Test/kotlin/com/acme/IosSessionHelper.kt",
        "app/composeApp/src/androidUnitTest/kotlin/com/acme/RepoUnitTest.kt",
        "app/composeApp/src/desktopTest/kotlin/com/acme/DesktopSmokeTest.kt",
        "iosApp/AcmeTests/SessionTests.swift",
    ],
)
def test_prove_tests_accepts_kmp_and_swift_test_files(app: Path, spec: Path, rel_test: str) -> None:
    _open(app, spec)
    target = app / rel_test
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("// failing review test\n", encoding="utf-8")
    defect = _defect(
        app,
        test=f"{rel_test}::debugBridgeFails",
        failure="Expected <200> actual <500>",
        command="echo 'debugBridgeFails FAILED: Expected <200> actual <500>'; exit 1",
    )

    proof = _prove(app, spec, _result(defect))

    assert not proof.refused, proof.refused
    assert [d.test for d in proof.record.defects] == [f"{rel_test}::debugBridgeFails"]


def test_prove_tests_rejects_kmp_common_main_production_file(app: Path, spec: Path) -> None:
    _open(app, spec)
    prod = "app/composeApp/src/commonMain/kotlin/com/acme/Foo.kt"
    (app / prod).parent.mkdir(parents=True, exist_ok=True)
    (app / prod).write_text("package com.acme\nclass Foo\n", encoding="utf-8")

    proof = _prove(app, spec, _result())

    assert f"{prod}` is not a test" in proof.refused
