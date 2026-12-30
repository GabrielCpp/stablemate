"""Playing one journey, and playing it again when the machine's network took a file from its page."""

from __future__ import annotations

from dataclasses import dataclass, field

from ostler.servicebook import bugs, proving, words
from ostler.servicebook.calls import NotThere
from ostler.servicebook.judging import Failed
from ostler.servicebook.play import Player
from ostler.servicebook.report import Finding
from ostler.servicebook.values import short

REPLAYS = 2


@dataclass
class Attempt:
    """What one play of a journey found, and the milestone it waits on."""

    findings: list[Finding] = field(default_factory=list)
    due: str | None = None


def journey(player: Player, of: type[words.Journey | words.Promise], kind: str) -> None:
    """Plays a journey and reports it. A failed play whose page lost a file to the network says nothing of the app, so it is played again."""
    report, title = player.report, f"{of.__name__}  {of.sentence()}"
    recorder = getattr(player, "recorder", None)
    scenario_id = recorder.start_journey(of.__name__, pages=player.pages) if recorder is not None else ""
    before = len(player.losses)
    tried, replays = attempt(player, of), REPLAYS
    while replays and tried.findings and len(player.losses) > before:
        report.notes.append(f"{of.__name__} was played again: the machine's network changed and its page lost {player.losses[before]}")
        before = len(player.losses)
        tried, replays = attempt(player, of), replays - 1
    for each in tried.findings:
        report.found(each)
    if recorder is not None:
        first_msg = tried.findings[0].service if tried.findings else ""
        recorder.finish_journey(
            scenario_id,
            title,
            ok=not tried.findings,
            message=first_msg,
            due=tried.due,
            pages=player.pages,
        )
    if tried.due is not None:
        report.waits(f"{of.__name__}, step {len(player.quoted)}", tried.due)
    else:
        report.passed += [] if tried.findings else [of.__name__]
        report.played("scenarios" if getattr(of, "manual", "") else kind, title, ok=not tried.findings)


def attempt(player: Player, of: type[words.Journey | words.Promise]) -> Attempt:
    player.entries.begin(empty=getattr(of, "starts_empty", False))
    at, tried = [0], Attempt()
    manual = getattr(of, "manual", "")
    differed: list[Failed] = []
    player.quoted = []

    def told(error: Exception) -> Finding:
        return bugs.failure(f'{of.__name__} "{short(of.sentence(), 60)}", step {at[0]}', error)

    def aside(error: Failed) -> None:
        if not manual and not _right_page(error):
            raise error
        differed.append(error)
        tried.findings.append(told(error))

    player.aside, player.scenario = aside, bool(manual)
    try:
        player.drive(player.within(of.__module__, of().steps()), lambda count: at.__setitem__(0, count))
        with player.setting_up():
            player.arrive()
    except proving.Due as due:
        tried.due = str(due)
    except Exception as error:
        bug = bugs.found(of.__name__, manual, player.quoted, error, differed) if manual else None
        tried.findings.append(bug or told(error))
    player.aside = None
    player.entries.start_all()
    while player.lent:
        flag, account, before = player.lent.pop()
        player.turn(flag, account, on=before)
    return tried


def _right_page(error: Failed) -> bool:
    """Whether the app went where the book says and only what it shows there differs, so the next step can still be taken."""
    return error.view is not None and error.view.seen is not None and not isinstance(error.mismatch, NotThere)
