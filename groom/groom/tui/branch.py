from __future__ import annotations

from groom.tui.clean import clean
from groom.tui.link import Frame

OLD_SIDECAR_TEXT = "This view needs a newer sidecar. Uncommitted still works."
DEFAULT_BRANCH_TEXT = "This checkout is on {branch}, its default branch, so it has no branch of its own to compare."
NOT_FOUND_TEXT = "Where this branch started could not be found. "
NO_SHARED_TEXT = NOT_FOUND_TEXT + "This branch shares no history with {branch}. Uncommitted still works."
NO_DEFAULT_TEXT = NOT_FOUND_TEXT + "The checkout has no default branch to compare with. Uncommitted still works."
UNCHANGED_TEXT = "This branch has no change since it started at {sha} on {branch}."


def start_problem(body: Frame) -> str:
    if not body.get("based"):
        return OLD_SIDECAR_TEXT
    reason = body.get("base_reason")
    branch = clean(body.get("base_branch"))
    if reason == "default-branch":
        return DEFAULT_BRANCH_TEXT.format(branch=branch)
    if reason:
        return NO_SHARED_TEXT.format(branch=branch) if branch else NO_DEFAULT_TEXT
    return ""


def unchanged(body: Frame) -> str:
    return UNCHANGED_TEXT.format(sha=clean(body.get("base"))[:7], branch=clean(body.get("base_branch")))
