"""The complete read: every record the register holds."""
from __future__ import annotations

import logging

from ostler import register
from workhorse_workflows.kit.paths import ostler_for
from workhorse_workflows.review_debt.nodes._blueprint import blueprint
from workhorse_workflows.review_debt.schemas import CompleteRead


CLOSED_MILESTONES = frozenset({"delivered", "superseded"})


def _three_records(*_args: object, **_kwargs: object) -> CompleteRead:
    """`read_register` under `--dry-run`: a register big enough to walk every state, down to a filed decision."""
    ids = ["dry-run-1", "dry-run-2", "dry-run-3"]
    return CompleteRead(ids=ids, listing=ids, shelf="dry-run")


@blueprint.node(stub=_three_records)
def read_register(logger: logging.Logger, repo_dir: str = "") -> CompleteRead:
    """Read every parseable record of every status in every repository, name the files that did not parse, and list the product's open milestones."""
    okf = ostler_for(repo_dir)
    found = okf.records()
    for path in found.unreadable:
        logger.warning("record file unreadable, not reviewed: %s", path)
    return CompleteRead(
        ids=[r.id for r in found.records],
        listing=register.listing(found.records),
        shelf=str(okf.register_root()),
        unreadable=[str(p) for p in found.unreadable],
        milestones=[
            f"{m.name}\t{m.status}\t{m.title}\t{m.path}"
            for m in okf.graph.milestones
            if m.status not in CLOSED_MILESTONES
        ],
    )
