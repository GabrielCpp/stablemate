"""What the checker left: its record, the tests it wrote, and the proof that each one fails on the builder's code."""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from ostler.refs import is_test_source

from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.apps import book_dir, service_app
from workhorse_workflows.coder.qa.value import CheckProof, CheckRecord, QaCheckResult, QaDefect, QaRemark, RecordProof, StackTarget
from workhorse_workflows.coder.review.value import RepoRange
from workhorse_workflows.coder.run_branch import commit as commits
from workhorse_workflows.coder.run_branch.leftover import is_product, not_product_roots, untouched_since
from workhorse_workflows.coder.work_item import Item, Work, case, story_folder
from workhorse_workflows.kit import commit_paths, find_book_package, find_book_root, open_repo, resolve_workspace
from workhorse_workflows.kit.agent_files import changed_paths, is_generated_target
from workhorse_workflows.kit.book_files import is_compiled
from workhorse_workflows.kit.git import head_sha
from workhorse_workflows.kit.tools import run_tool

CHECK_FILE = "check.json"
OUTPUT_TAIL = 4000
NOTHING_RAN = ("no tests to run", "no tests ran", "No test files found", "No tests found", "collected 0 items")
NEVER_STARTED = (
    "[build failed]", "[setup failed]", "SyntaxError", "ImportError", "ModuleNotFoundError", "error TS",
    "Cannot find module", "Failed to load url", "command not found",
)


def stored_check(spec_dir: str | Path) -> CheckRecord | None:
    """The check a story's spec dir holds, or None when nobody checked it."""
    path = Path(spec_dir) / CHECK_FILE
    return CheckRecord.model_validate_json(path.read_text(encoding="utf-8")) if path.is_file() else None


def _save(spec_dir: str, record: CheckRecord) -> CheckRecord:
    (Path(spec_dir) / CHECK_FILE).write_text(record.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return record


@blueprint.node
def read_check(logger: logging.Logger, spec_dir: str, criteria: list[str]) -> CheckRecord:
    """The finished check of the story as its criteria stand today, or a blank record when it has none."""
    held = stored_check(spec_dir)
    if held is None or not held.closed or held.criteria != criteria:
        return CheckRecord()
    logger.info("a checker already judged this story and left %d defect(s)", len(held.defects))
    return held


def _carried(held: CheckRecord | None, criteria: list[str]) -> list[QaDefect]:
    """The defects of the last check, each criterion numbered as it stands now. A defect of a criterion the story dropped goes with it."""
    if held is None:
        return []
    kept: list[QaDefect] = []
    for defect in held.defects:
        if defect.breaks != "criterion":
            kept.append(defect)
        elif 0 < defect.number <= len(held.criteria) and held.criteria[defect.number - 1] in criteria:
            kept.append(defect.model_copy(update={"number": criteria.index(held.criteria[defect.number - 1]) + 1}))
    return kept


@blueprint.node
def open_check(
    logger: logging.Logger, spec_dir: str, criteria: list[str], run: str = "", repo_dir: str = "", workspace: str = ""
) -> CheckRecord:
    """Record the commit every repository of the workspace stood at before the checker's first turn, with the defects the last check proved. The open check of this run keeps its commits."""
    held = stored_check(spec_dir)
    if held is not None and not held.closed and held.criteria == criteria and held.run == run:
        return held
    members = [entry["path"] for entry in resolve_workspace(workspace, repo_dir).values()]
    roots = dict.fromkeys(str(Path(root).resolve()) for root in [*members, find_book_root(repo_dir)])
    logger.info("opening the check of %d repositories", len(roots))
    built = {root: sha for root in roots if (sha := head_sha(root))}
    Path(spec_dir).mkdir(parents=True, exist_ok=True)
    return _save(spec_dir, CheckRecord(run=run, criteria=criteria, built=built, defects=_carried(held, criteria)))


def _sorted_changes(
    built: dict[str, str], services: list[str], preexisting: list[str], repo_dir: str, workspace: str
) -> tuple[dict[str, list[str]], list[str]]:
    """What changed since the builder's commits: the tests of each repository, and every other path."""
    book = str(find_book_root(repo_dir).resolve())
    held = {name: service_app(repo_dir, workspace, name) for name in services}
    books = tuple(f"{book_dir(sa.package if sa else find_book_package(repo_dir), name)}/" for name, sa in held.items())
    excluded = not_product_roots(repo_dir)
    tests: dict[str, list[str]] = {}
    others: list[str] = []
    for root, commit in built.items():
        excused = untouched_since(Path(root), tuple(preexisting))
        for rel in changed_paths(root, commit):
            if rel in excused or story_folder.is_gate_context(rel) or story_folder.is_tool_output(rel) or is_compiled(rel):
                continue
            in_book = root == book and rel.startswith(books)
            if not in_book and not is_product(Path(root), rel, excluded):
                continue
            if not in_book and is_test_source(rel):
                tests.setdefault(root, []).append(rel)
            else:
                others.append(f"{root}/{rel}")
    return tests, others


def _ran(defect: QaDefect, root: str, stack: StackTarget) -> tuple[int, str]:
    """What the defect's test does, run against the copy of its service."""
    done = run_tool(["bash", "-c", defect.command], cwd=Path(root), env=stack.copy_of(defect.service).env)
    return done.returncode, f"{done.stdout}{done.stderr}"


def _flat(text: str) -> str:
    return " ".join(text.split())


def _unshown(defect: QaDefect, output: str) -> str:
    """Why a red command does not show its defect, or empty when an assertion of its test failed."""
    name = defect.test.partition("::")[2]
    if marker := next((mark for mark in NEVER_STARTED if mark in output), ""):
        return f"the test never reached an assertion (`{marker}`)"
    if name not in output:
        return f"the output does not name the test `{name}`"
    if _flat(defect.failure) not in _flat(output):
        return "the output does not hold the assertion line `failure` quotes"
    return ""


def _root_of(repo: str, built: dict[str, str]) -> str:
    return next((root for root in built if repo in (root, Path(root).name) or str(Path(repo).resolve()) == root), "")


def _still_red(defect: QaDefect, built: dict[str, str], stack: StackTarget) -> bool:
    """Whether the test of a defect an earlier check proved fails today."""
    if defect.repo not in built:
        return False
    code, output = _ran(defect, defect.repo, stack)
    return code != 0 and defect.test.partition("::")[2] in output and not any(mark in output for mark in NOTHING_RAN)


def _held_before(tests: dict[str, list[str]], preexisting: list[str], repo_dir: str) -> list[str]:
    """The tests that changed during the check and already held changes no commit carries when it started."""
    book = str(find_book_root(repo_dir).resolve())
    dirty = {(owner or book, rel) for rel, _, owner in (f"{entry}\0\0".split("\0")[:3] for entry in preexisting)}
    return [f"{root}/{rel}" for root, rels in tests.items() for rel in rels if (root, rel) in dirty]


def _judged(defect: QaDefect, built: dict[str, str], tests: dict[str, list[str]], stack: StackTarget) -> tuple[QaDefect, str, bool]:
    """The defect with its repository settled, why its test is refused, and whether the test passes."""
    root = _root_of(defect.repo, built)
    path, _, name = defect.test.partition("::")
    if not root:
        return defect, f"`{defect.repo}` is none of the repositories of this check", False
    if not (name and defect.command.strip() and defect.failure.strip()):
        return defect, "it needs a `test` as `path::name`, a `command` and the `failure` line it printed", False
    if path not in tests.get(root, []):
        return defect, f"`{path}` is not a test file you wrote or changed in `{root}`", False
    if len(stack.copies) > 1 and not stack.copy_of(defect.service).lease:
        return defect, f"`service` is `{defect.service}`, and no stack copy of this check runs it. Name the covered service the test runs against", False
    defect = defect.model_copy(update={"repo": root})
    code, output = _ran(defect, root, stack)
    if any(mark in output for mark in NOTHING_RAN):
        return defect, "the command ran no test", False
    if code == 0:
        return defect, "", True
    refused = _unshown(defect, output)
    return defect, f"{refused}. It printed:\n\n{output[-OUTPUT_TAIL:]}" if refused else "", False


def _remark_of(defect: QaDefect) -> QaRemark:
    return QaRemark(target=defect.target, category="Bug", issue=defect.issue, cause=f"The checker's test `{defect.test}` passes on the code it blames.")


@blueprint.node
def prove_tests(
    logger: logging.Logger,
    spec_dir: str,
    result: QaCheckResult,
    services: list[str],
    stack: StackTarget,
    story_slug: str = "",
    story_id: str = "",
    preexisting: list[str] | None = None,
    repo_dir: str = "",
    workspace: str = "",
) -> CheckProof:
    """Run each defect's test on the builder's code, and keep a defect of an earlier check while its test fails. A test that passes makes its defect a remark. A path that is no test, or a test that shows nothing, is refused and nothing is committed."""
    record = stored_check(spec_dir)
    if record is None:
        raise RuntimeError(f"no check is open in {spec_dir}")
    tests, others = _sorted_changes(record.built, services, preexisting or [], repo_dir, workspace)
    refused = [
        f"`{path}` is not a test, and the checker changes only tests. Restore it if you changed it. If you did not, report `blocked` and name it."
        for path in others
    ]
    refused += [
        f"`{path}` held changes no commit carries before this check started. Undo what you changed in it, and put your test in another file."
        for path in _held_before(tests, preexisting or [], repo_dir)
    ]
    defects: list[QaDefect] = []
    remarks = list(result.remarks)
    for defect in result.defects:
        settled, reason, passes = _judged(defect, record.built, tests, stack)
        if reason:
            refused.append(f"The defect `{defect.issue}`: {reason}")
        elif passes:
            logger.info("the test %s passes, so its defect is a remark", defect.test)
            remarks.append(_remark_of(settled))
        else:
            defects.append(settled)
    listed = {(defect.repo, defect.test) for defect in defects}
    defects += [
        defect for defect in record.defects if (defect.repo, defect.test) not in listed and _still_red(defect, record.built, stack)
    ]
    if refused:
        return CheckProof(refused="\n\n".join(f"- {line}" for line in refused), changed=others)
    for root, rels in tests.items():
        message = commits.message("test", commits.scope_of(Path(root)), f"show what the check of {story_slug or 'the branch'} found", story=story_id)
        commit_paths(root, message, *rels, verify=False)
    logger.info("the check found %d defect(s) and %d remark(s)", len(defects), len(remarks))
    return CheckProof(
        record=_save(
            spec_dir,
            record.model_copy(
                update={"checked": {root: head_sha(root) for root in tests}, "tests": tests, "defects": defects, "remarks": remarks}
            ),
        )
    )


@blueprint.node
def close_check(logger: logging.Logger, spec_dir: str) -> CheckRecord:
    """Mark the story checked, so no later pass checks it again."""
    record = stored_check(spec_dir)
    if record is None:
        raise RuntimeError(f"no check is open in {spec_dir}")
    logger.info("the story is checked")
    return _save(spec_dir, record.model_copy(update={"closed": True}))


def _parts(run: list[str]) -> list[list[str]]:
    """The run cut at each blank line that a line of its shallowest indent follows, so a test keeps the blank lines of its own body."""
    depths = [len(line) - len(line.lstrip()) if line.strip() else None for line in run]
    shallowest = min((depth for depth in depths if depth is not None), default=0)
    parts: list[list[str]] = [[]]
    for at, line in enumerate(run):
        if at and depths[at] == shallowest and depths[at - 1] is None:
            parts.append([])
        parts[-1].append(line)
    return [part for part in ("\n".join(part).strip("\n").split("\n") for part in parts) if any(part)]


def _still_written(root: Path, rel: str, built: str, checked: str) -> bool:
    """Whether each test the checker wrote into *rel* still stands there, unbroken. The builder may write before, between and after them."""
    written = open_repo(root).git.diff("--unified=0", "--no-renames", "--no-color", "--no-ext-diff", built, checked, "--", rel)
    _, *hunks = written.split("\n@@ ")
    runs = [[line[1:] for line in hunk.split("\n")[1:] if line.startswith("+")] for hunk in hunks]
    path = root / rel
    now = "\n" + path.read_text(encoding="utf-8", errors="replace") + "\n" if path.is_file() else ""
    return all("\n" + "\n".join(part) + "\n" in now for run in runs for part in _parts(run))


def _red_head(defect: QaDefect) -> str:
    return f"`{defect.test}`, run by `{defect.command}` in `{defect.repo}`:"


def red_test(defect: QaDefect, held: RecordProof) -> bool:
    """Whether the defect's test is one of those `hold_tests` saw fail."""
    return any(red.startswith(_red_head(defect)) for red in held.red)


def _file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


@blueprint.node
def accept_tests(logger: logging.Logger, spec_dir: str, paths: list[str]) -> CheckRecord:
    """Persist the SHA-256 hash of each accepted test file on the story's check record."""
    record = stored_check(spec_dir)
    if record is None:
        raise RuntimeError(f"no check is open in {spec_dir}")
    hashes = dict(record.accepted_hashes)
    for path in paths:
        hashes[path] = _file_hash(Path(path))
    logger.info("accepted %d checker test file(s)", len(paths))
    return _save(spec_dir, record.model_copy(update={"accepted_hashes": hashes}))


@blueprint.node
def hold_tests(logger: logging.Logger, record: CheckRecord, stack: StackTarget) -> RecordProof:
    """Compare the checker's tests with the commit that wrote them, and run each one again."""
    changed = [
        full
        for root, rels in record.tests.items()
        for rel in rels
        if not _still_written(Path(root), rel, record.built[root], record.checked[root])
        and record.accepted_hashes.get(full := f"{root}/{rel}") != _file_hash(Path(root) / rel)
    ]
    red: list[str] = []
    for defect in record.defects:
        code, output = _ran(defect, defect.repo, stack)
        if code or any(mark in output for mark in NOTHING_RAN):
            red.append(f"{_red_head(defect)}\n\n{output[-OUTPUT_TAIL:]}")
    logger.info("%d of the checker's %d test(s) are red, %d file(s) changed", len(red), len(record.defects), len(changed))
    return RecordProof(changed=changed, red=red)


def defect_case(work: Work, defect: QaDefect) -> Item:
    """The case the builder repairs: the defect, the test that shows it and what the test printed."""
    broken = defect.rule or f"{defect.breaks} {defect.number}"
    found = case(work, defect.target, defect.issue, rule=broken)
    found.payload.update(test=f"`{defect.test}` in `{defect.repo}`, run by `{defect.command}`", failure=defect.failure)
    return found


def without_generated(result: QaCheckResult, repos: list[RepoRange]) -> QaCheckResult:
    """The result less each remark about a file farrier generated, which nobody reviews."""
    kept = [mark for mark in result.remarks if not any(is_generated_target(mark.target, r.path, r.generated) for r in repos)]
    return result.model_copy(update={"remarks": kept})


def remark_item(work: Work, remark: QaRemark) -> Item:
    """The remark as the debt register files it."""
    found = case(work, remark.target, remark.issue)
    found.payload.update(target=remark.target, category=remark.category, cause=remark.cause)
    return found


__all__ = [
    "CHECK_FILE",
    "accept_tests",
    "close_check",
    "defect_case",
    "hold_tests",
    "open_check",
    "prove_tests",
    "read_check",
    "red_test",
    "remark_item",
    "without_generated",
    "stored_check",
]
