"""The file of review comments a person reads: every round, every comment, and what came of each."""
from __future__ import annotations

import logging
from pathlib import Path

from workhorse_workflows.coder.review.comments import COMMENTS_FILE, record_comments, record_repair
from workhorse_workflows.coder.qa.value import CheckProof, CheckRecord, QaCheckResult, QaDefect, QaRemark, RecordProof

LOG = logging.getLogger("test")
DEFECT = QaDefect(
    target="app.py:2", issue="the total leaves\na part out", breaks="criterion", number=1, repo="/app",
    test="tests/test_total.py::test_adds", command="pytest", failure="assert 1 == 3",
)
SECOND = DEFECT.model_copy(update={"issue": "a refund adds", "test": "tests/test_total.py::test_refund"})
REMARK = QaRemark(target="app.py:9", issue="the name says less than it does", category="Style", cause="No test reads a name.")
RESULT = QaCheckResult(status="judged", defects=[DEFECT, SECOND], remarks=[REMARK])
RECORD = CheckRecord(defects=[DEFECT, SECOND], remarks=[REMARK])


def _text(spec: Path) -> str:
    return (spec / COMMENTS_FILE).read_text(encoding="utf-8")


def test_a_round_lists_each_defect_with_its_test_and_each_remark(tmp_path: Path) -> None:
    record_comments(LOG, str(tmp_path), RESULT, CheckProof(record=RECORD))

    sent, _, noted = _text(tmp_path).partition("### Remarks")
    assert "## Round 1" in sent and "2 defect(s) and 1 remark(s)." in sent
    assert "1. **the total leaves a part out**" in sent and "`tests/test_total.py::test_adds`" in sent
    assert "`assert 1 == 3`" in sent and "2. **a refund adds**" in sent
    assert "the name says less than it does" in noted and "No test reads a name." in noted


def test_a_comment_whose_test_passes_is_listed_as_a_remark_only(tmp_path: Path) -> None:
    demoted = REMARK.model_copy(update={"issue": DEFECT.issue, "cause": "Its test passes."})

    record_comments(LOG, str(tmp_path), RESULT, CheckProof(record=CheckRecord(defects=[SECOND], remarks=[demoted])))

    sent, _, noted = _text(tmp_path).partition("### Remarks")
    assert "the total leaves a part out" not in sent and "the total leaves a part out" in noted


def test_a_refused_round_keeps_its_comments_and_the_next_round_follows_it(tmp_path: Path) -> None:
    record_comments(LOG, str(tmp_path), RESULT, CheckProof(refused="- `app.py` is not a test"))
    record_comments(LOG, str(tmp_path), RESULT, CheckProof(record=RECORD))

    first, _, second = _text(tmp_path).partition("## Round 2")
    assert "refused by the run" in first and "a refund adds" in first and "`app.py` is not a test" in first
    assert "Sent to the builder" in second and "refused" not in second


def test_a_round_recorded_again_after_a_resume_is_written_once(tmp_path: Path) -> None:
    record_comments(LOG, str(tmp_path), RESULT, CheckProof(record=RECORD))
    record_comments(LOG, str(tmp_path), RESULT, CheckProof(record=RECORD))

    assert _text(tmp_path).count("## Round ") == 1


def test_a_round_with_no_comment_says_so(tmp_path: Path) -> None:
    record_comments(LOG, str(tmp_path), QaCheckResult(status="judged"), CheckProof())

    assert "The checker raised no comment." in _text(tmp_path)


def test_a_repair_says_which_defects_are_still_red_once(tmp_path: Path) -> None:
    record_comments(LOG, str(tmp_path), RESULT, CheckProof(record=RECORD))
    held = RecordProof(red=["`tests/test_total.py::test_refund`, run by `pytest` in `/app`:\n\nassert 0"])

    record_repair(LOG, str(tmp_path), RECORD, held)
    record_repair(LOG, str(tmp_path), RECORD, held)

    after = _text(tmp_path).partition("### After a repair")[2]
    assert "- Repaired: the total leaves a part out" in after and "- Still red: a refund adds" in after
    assert "### After a repair" not in after
