"""The rule conflicts the end review reports, told to the run's operator."""
from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime

from workhorse import inbox
from workhorse.cli.inbox import INBOX_FILE
from workhorse_workflows.coder import blueprint
from workhorse_workflows.coder.qa.value import BookPlay, RuleConflict
from workhorse_workflows.coder.work_item.story_folder import launch_run_folder


@blueprint.node
def tell_conflicts(logger: logging.Logger, run_dir: str, story_slug: str, conflicts: list[RuleConflict]) -> BookPlay:
    """Leave the operator one message in the launch's inbox for each conflict, once, and hold nothing back for an answer."""
    path = launch_run_folder(run_dir) / INBOX_FILE
    told = {message.id for message in inbox.all_messages(path)}
    for conflict in conflicts:
        pair = hashlib.sha256(f"{conflict.criterion}\n{conflict.higher}\n{conflict.lower}".encode()).hexdigest()[:12]
        message_id = f"conflict-{story_slug}-{pair}"
        if message_id in told:
            continue
        body = (
            f"Two rules contradict each other in story `{story_slug}`, criterion {conflict.criterion}. The run settled neither and goes on.\n\n"
            f"- {conflict.higher}\n- {conflict.lower}\n\nWhat the app does now: {conflict.app}"
        )
        told.add(message_id)
        inbox.append(path, id=message_id, body=body, at=datetime.now(UTC).isoformat(), kind="conflict")
        logger.warning("%s: two rules contradict each other: %s / %s", story_slug, conflict.higher, conflict.lower)
    return BookPlay(exit_code=0, output=str(path))


__all__ = ["tell_conflicts"]
