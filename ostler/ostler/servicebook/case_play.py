"""Auto-plays directly testable layered cases, Validate single-field bounds, and by= refusals."""

from __future__ import annotations

from typing import Any

from ostler.servicebook import asking, words
from ostler.servicebook.case_requests import CaseRequests, violating_value
from ostler.servicebook.conditions import validators_of
from ostler.servicebook.routes import Routes
from ostler.servicebook.values import sample


def play_layered_operations(probes: Any) -> None:
    """Auto-play playable cases, Validate single-field bounds, and role refusals for format >= 1 operations."""
    if probes.book.service.format < 1:
        return
    layered_ops = [
        op for op in probes.book.of(words.Operation)
        if asking.layered(op) and not issubclass(op, (words.Heard, words.Tick))
        and (not probes.only or op.__name__ in probes.only)
    ]
    if not layered_ops:
        return
    reader = probes.player.judge.outcomes.reader
    routes = Routes(reader, probes.library.siblings(probes.book.repository))
    for op in layered_ops:
        CaseRequests(probes, op, routes).play()
        _play_validation_bounds(probes, op, reader)
        _play_role_refusals(probes, op)


def _play_validation_bounds(probes: Any, op: type[words.Operation], reader: Any) -> None:
    account = probes._account(op)
    valid_defaults = _valid_defaults(op, reader)
    for target in reader.chain(op):
        for validator in validators_of(target).values():
            for violation in validator.violations():
                field = validator.fields[violation.field_name]
                bad_value = violating_value(field, violation.kind, violation.label)
                payload = {**valid_defaults, violation.field_name: bad_value}
                label = f"{violation.field_name}: {violation.label}"
                probes.tried("limits", op, label, lambda op=op, a=account, p=payload: probes.player.ask(op, None, p, account=a))


def _play_role_refusals(probes: Any, op: type[words.Operation]) -> None:
    if op.role is None:
        return
    permitted = op.role if isinstance(op.role, tuple) else (op.role,)
    if any(a.signs_in is not None for a in permitted):
        probes.tried("boxes", op, "with no account", lambda op=op: probes.player.ask(op, None, {}, account=None))
    for other in probes.book.having(words.Actor):
        if other not in permitted and other.signs_in is not None:
            probes.tried("boxes", op, f"as {other.role}", lambda op=op, o=other: probes.player.ask(op, o, {}))


def _valid_defaults(op: type[words.Operation], reader: Any) -> dict[str, Any]:
    defaults: dict[str, Any] = {}
    for target in reader.chain(op):
        for validator in validators_of(target).values():
            for fname, field in validator.fields.items():
                defaults[fname] = sample(fname, field)
    return defaults
