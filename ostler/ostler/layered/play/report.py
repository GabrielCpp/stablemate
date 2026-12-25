"""What a play found, as the text a person reads."""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from ostler.layered.play.session import Finding, Played
from ostler.layered.play.unrun import listing


FILES = 20


def text(module: str, place: str, played: Played) -> str:
    return "\n".join([_verdict(module, place, played), *_tried(played), *_found(played.findings)])


def _gap(finding: Finding) -> bool:
    return all(one.gap for one in finding.differences)


def _verdict(module: str, place: str, played: Played) -> str:
    gaps = sum(_gap(one) for one in played.findings)
    told = "green" if played.green else "not green"
    untried = f", {len(played.never)} never tried" if played.never else ""
    untried += f", {len(played.unsaid)} not judged" if played.unsaid else ""
    return f"{module} on {place}: {told}, {len(played.findings) - gaps} wrong, {gaps} gaps{untried}"


def _tried(played: Played) -> Iterator[str]:
    steps = [f"{count} on {surface}" for surface, count in played.steps.items()]
    yield f"  steps        {', '.join(steps) or 'none'}"
    yield from (f"  never tried  {each}" for each in played.never)
    yield from (f"  not judged   {each}" for each in played.unsaid)
    yield from (f"  no play      {each}: {why}" for each, why in played.left.items())
    unrun = list((played.unrun or {}).items())
    yield from (f"  not run      {file}: {lines}" for file, lines in unrun[:FILES])
    if unrun[FILES:]:
        yield f"  not run      and {len(unrun) - FILES} more files, listed with --out"


def _found(findings: list[Finding]) -> Iterator[str]:
    for each in sorted(findings, key=_gap):
        yield ""
        yield f"{'Gap' if _gap(each) else 'Wrong'}  {each.entry}"
        yield f"  step  {each.step}" + (f", and {each.times - 1} more like it" if each.times > 1 else "")
        yield from (f"  {one.text}" for one in each.differences)


def write(module: str, played: Played, folder: Path) -> Path:
    """The report as a page in a folder, with the entries that passed and those that failed under their own headings."""
    failed = list(dict.fromkeys(one.entry for one in played.findings if not _gap(one)))
    passed = sorted({name for name, _ in played.reached} - set(failed))
    lines = [f"# {module}", "", text(module, "local", played), "", "## Passed", "", *(f"- {name}" for name in passed)]
    if failed:
        lines += ["", "## Failures", *(line for one in played.findings if not _gap(one) for line in _found([one]))]
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{module.rsplit('.', 1)[-1]}.md"
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if played.unrun is not None:
        (folder / f"{target.stem}-not-run.txt").write_text(listing(played.unrun), encoding="utf-8")
    return target
