"""Auto-plays directly testable layered cases, Validate single-field bounds, and by= refusals."""

from __future__ import annotations

from typing import Any

from ostler.servicebook import asking, proving, words
from ostler.servicebook.cases import tested
from ostler.servicebook.conditions import validators_of
from ostler.servicebook.routes import Routes
from ostler.servicebook.states import Carries, Condition
from ostler.servicebook.values import sample


def play_layered_operations(probes: Any) -> None:
    """Auto-play playable cases, Validate single-field bounds, and role refusals for format >= 1 operations."""
    if probes.book.service.format < 1:
        return
    reader = probes.player.judge.outcomes.reader
    routes = Routes(reader, probes.library.siblings(probes.book.repository))
    layered_ops = [
        op for op in probes.book.of(words.Operation)
        if asking.layered(op) and not issubclass(op, (words.Heard, words.Tick))
        and (not probes.only or op.__name__ in probes.only)
    ]
    for op in layered_ops:
        _play_operation_cases(probes, op, reader, routes)
        _play_validation_bounds(probes, op, reader)
        _play_role_refusals(probes, op)


def _play_operation_cases(probes: Any, op: type[words.Operation], reader: Any, routes: Routes) -> None:
    cases = reader.cases(op)
    untested = routes.untested(op)
    account = probes._account(op)
    for row, is_playable in tested(cases, untested, probes.book.unseen):
        if not is_playable:
            continue
        row_account = account
        sends: dict[str, Any] = {}
        for (_, group), vals in zip(cases.varied.items(), row.values, strict=True):
            chosen = next(iter(vals))
            if isinstance(group, Condition):
                proof = group.bindings.get(chosen)
                if isinstance(proof, words.Actor):
                    row_account = probes.player.account(proof)
                elif isinstance(proof, proving.Fixture):
                    probes.player.make(proof())
                elif isinstance(proof, proving.FixtureCall):
                    probes.player.make(proof)
                elif isinstance(proof, Carries):
                    sends.update(proof.sends)
        label = ", ".join(f"{k[1]}={next(iter(v))}" for k, v in zip(cases.varied, row.values, strict=True)) or "default"
        probes.tried("boxes", op, label, lambda op=op, a=row_account, s=sends: probes.player.ask(op, None, s, account=a))


def _play_validation_bounds(probes: Any, op: type[words.Operation], reader: Any) -> None:
    account = probes._account(op)
    valid_defaults = _valid_defaults(op, reader)
    for target in reader.chain(op):
        for validator in validators_of(target).values():
            for violation in validator.violations():
                field = validator.fields[violation.field_name]
                bad_value = _violating_value(field, violation.kind, violation.label)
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


def _violating_value(field: words.Field, kind: str, label: str) -> Any:
    if kind == "missing":
        return None
    if kind == "type":
        return "not-a-number"
    if kind == "one_of":
        return "__invalid_option__"
    if field.type is str:
        if label == "empty":
            return ""
        if field.least is not None and label.startswith("shorter"):
            return "a" * max(0, int(field.least) - 1)
        if field.most is not None:
            return "a" * (int(field.most) + 1)
        return ""
    if field.type in (int, float):
        if field.least is not None and label.startswith("below"):
            return field.least - 1
        if field.most is not None:
            return field.most + 1
    return None
