"""What a play found, and how it is told."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

BUG = "Bug"
KINDS = ("scenarios", "journeys", "boxes", "promises", "rules", "limits", "screens", "dependencies")


@dataclass
class Finding:
    kind: str
    element: str
    where: str
    book: str
    service: str
    source: str = ""

    def text(self) -> str:
        lines = [f"{self.kind:<8} {self.element}{', ' if self.where else ''}{self.where}", f"  {'manual  ' if self.kind == BUG else 'book    '} {self.book}"]
        if self.service:
            lines.append(f"  {'app     ' if self.kind == BUG else 'service '} {self.service}")
        if self.source:
            lines.append(f"  source   {self.source}")
        return "\n".join(lines)


@dataclass
class Report:
    module: str
    place: str
    say: Callable[[str], None]
    findings: list[Finding] = field(default_factory=list)
    counts: dict[str, list[int]] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    due: list[tuple[str, str]] = field(default_factory=list)
    passed: list[str] = field(default_factory=list)
    unseen: int = 0

    def played(self, kind: str, what: str, *, ok: bool = True) -> None:
        count = self.counts.setdefault(kind, [0, 0])
        count[0] += ok
        count[1] += 1
        self.say(f"  {'ok' if ok else 'NO'}  {what}")

    def waits(self, what: str, milestone: str) -> None:
        """A scenario that holds up to a step a milestone still has to deliver."""
        self.due.append((what, milestone))
        self.say(f"  due {what}")

    def found(self, finding: Finding) -> None:
        if not any((each.element, each.book, each.service) == (finding.element, finding.book, finding.service)
                   for each in self.findings):
            self.findings.append(finding)

    def text(self) -> str:
        total = len(self.findings)
        counts = [f"{kind} {self.counts[kind][0]} of {self.counts[kind][1]}" for kind in KINDS if kind in self.counts]
        lines = [f"{self.module} on {self.place}: {total} finding{'' if total == 1 else 's'}"]
        lines.append(f"  {', '.join([*counts, f'unseen {self.unseen}'])}")
        if bugs := sum(each.kind == BUG for each in self.findings):
            lines.append(f"  app bugs: {bugs} of {total} findings")
        if self.due:
            lines.append(f"  due later: {len(self.due)} scenario{'' if len(self.due) == 1 else 's'}")
            lines += [f"    {what} waits on {milestone}" for what, milestone in self.due]
        lines += [f"  {note}" for note in self.notes]
        for finding in self.findings:
            lines += ["", finding.text()]
        return "\n".join(lines)
