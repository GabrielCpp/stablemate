"""A frame or a screen built on another keeps its parts, and knows who is signed in however its bar is drawn."""

from __future__ import annotations

from pathlib import Path

import pytest
from servicebook_frames import LEAVE, PICKED, SKIP, judged, lay_shell

from ostler.servicebook import words
from ostler.servicebook.loading import Library
from ostler.servicebook.values import Mismatch

BILLS = '''
from ostler.servicebook import Frame, From, Part, Screen, Shows
from services.acme.shared.actors import member
from services.acme.web.home import LoadPlan, Ready, Shell, Waiting

def slim_bar(shell: Frame) -> Shows:
    return Shows(shell.skip) if shell.actor is None else Shows(shell.skip, shell.leave)

class SlimShell(Shell):
    """The bar above the pages of a plan, as a shared helper draws it."""
    def result(self) -> Shows:
        return slim_bar(self)

class PlainShell(Shell):
    """The bar above the pages of a plan, as its own method draws it."""
    def result(self) -> Shows:
        return self.bar()

    def bar(self) -> Shows:
        return Shows(self.skip) if self.actor is None else Shows(self.skip, self.leave)

class SameShell(Shell):
    """The bar above every page, over the pages of a plan."""
    def result(self) -> Shows:
        return super().result()

class WideShell(Shell):
    """The bar above the pages of a plan, with the way to its bills."""
    bills = Part("link", "Bills")
    help = Part("link", "Help")

    def result(self) -> Shows:
        return Shows(self.skip) if self.actor is None else Shows(self.skip, self.leave, self.bills, self.help)

class Bills(Screen):
    """Shows the bills under the wide bar."""
    path = "/bills"
    frame = WideShell
    plan = Part("heading", "Your plan")
    pick = Part("heading", "Pick a plan")
    loaded: Ready | Waiting = From(LoadPlan)
    source = "web/home.tsx::Bills"

    def result(self) -> Shows:
        return Shows(self.plan) if isinstance(self.loaded, Ready) else Shows(self.pick)

class SlimBills(Bills):
    """Shows the bills under the bar a helper draws."""
    path = "/bills/slim"
    frame = SlimShell

class PlainBills(Bills):
    """Shows the bills under the bar a method draws."""
    path = "/bills/plain"
    frame = PlainShell

class SameBills(Bills):
    """Shows the bills under the bar of every page."""
    path = "/bills/same"
    frame = SameShell

class OfMembers:
    """What the pages of a member share, with who opens them."""
    by = member

class MemberBills(OfMembers, Bills):
    """Shows the bills to a member the shared part names."""
    path = "/bills/member"

class OldMemberBills(MemberBills):
    """Shows the bills of last year to the same member."""
    path = "/bills/member/old"

class LateBills(Bills):
    """Shows the bills of last year, and never asks for a plan."""
    path = "/bills/late"

    def result(self) -> Shows:
        return Shows(self.plan)
'''
WIDE = SKIP + LEAVE + '- link "Bills"\n- link "Help"\n'
PLAN = '- heading "Your plan"\n'


@pytest.fixture
def library(tmp_path: Path) -> Library:
    lay_shell(tmp_path)
    (tmp_path / "services/acme/web/bills.py").write_text(BILLS, encoding="utf-8")
    return Library(tmp_path)


def test_a_frame_built_on_another_is_held_to_the_parts_of_both(library: Library) -> None:
    assert judged(library, PICKED, WIDE + PLAN, at="Bills").picked is True
    with pytest.raises(Mismatch) as refused:
        judged(library, PICKED, WIDE.replace(LEAVE, "") + PLAN, at="Bills")
    assert 'shows button "Log out - ann@example.com"' in str(refused.value)


@pytest.mark.parametrize("screen", ["SlimBills", "PlainBills", "SameBills"])
def test_a_frame_whose_bar_is_drawn_elsewhere_still_knows_who_is_signed_in(library: Library, screen: str) -> None:
    assert judged(library, PICKED, SKIP + LEAVE + PLAN, at=screen).picked is True


def test_a_screen_built_on_another_leaves_out_what_the_other_shows(library: Library) -> None:
    with pytest.raises(Mismatch) as refused:
        judged(library, PICKED, f'{WIDE}{PLAN}- heading "Pick a plan"\n', at="LateBills")
    assert 'leaves out heading "Pick a plan" here' in str(refused.value)


@pytest.mark.parametrize("screen", ["MemberBills", "OldMemberBills"])
def test_a_screen_whose_actor_comes_from_a_shared_part_is_still_asked_for(library: Library, screen: str) -> None:
    bills = next(each for each in library.book("services.acme.web").of(words.Screen) if each.__name__ == screen)
    asked = bills.by("anyone")

    assert (asked.of, asked.actor, bills.role.role) == (bills, "anyone", "member")
