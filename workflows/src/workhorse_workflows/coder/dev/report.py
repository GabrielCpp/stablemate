"""What the dev owner's next turn reads: its plan and each gate's failure."""
from __future__ import annotations

from typing import Any

from workhorse_workflows.coder.dev.value import FailureReport, PlanFields


def plan_arg(result: PlanFields) -> dict[str, Any]:
    """The structural half of the dev owner's reply, as `record_plan` takes it."""
    return result.model_dump(
        include={
            "services",
            "implementation_order",
            "shared_packages",
            "verification_setup",
            "fixtures",
        }
    )


def report_text(report: FailureReport) -> str:
    """A gate's failure as the markdown the dev owner's next turn reads."""
    lines = [f"Gate: {report.source}"]
    if report.command:
        lines.append(f"Command: `{report.command}`")
    if report.cwd:
        lines.append(f"Directory: `{report.cwd}`")
    lines += [
        f"- `{f.target or '(no target)'}`: {f.issue}" + (f" Repair: {f.repair}" if f.repair else "")
        for f in report.findings
    ]
    if report.output.strip():
        lines += ["", "```", report.output.strip(), "```"]
    return "\n".join(lines)


def unbooked_message(names: list[str], service_books: str) -> str:
    """The refusal for a story that names a service with no executable book."""
    named = ", ".join(f"`{name}`" for name in names)
    return (
        f"{named} has no book: no `{service_books}/<name>/service.py` and no "
        f"`{service_books}/<name>/*/service.py`. For an app that already has code, write it with "
        "`workhorse-okf-book run python_book`. For an app with no behaviour yet, open the book with a "
        "`service.py` that holds one docstring line, and this story writes its first claims. "
        "Then run the story again."
    )


__all__ = ["plan_arg", "report_text", "unbooked_message"]
