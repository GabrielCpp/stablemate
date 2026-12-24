"""The desktop surface of the book runtime, played against a fake accessibility helper."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import pytest

from ostler.book import BookError, Desktop, DesktopSurface, Environment, Screen, T
from ostler.book.desktophelper.helper import answered
from ostler.book.desktopsession import linux as linux_module
from ostler.book.desktopsession.linux import LinuxSession
from ostler.book.errors import Unhealthy
from ostler.book.desktop import Accessible, Gone, accessible
from ostler.book.outcome import CannotReach
from ostler.book.phases import EXPANDED, Aspect, Condition, Is, Phase
from ostler.book.screen import Button, Field, Select, Text


def raw(path: list[int], role: str, box: tuple[int, int, int, int], *, id: str = "", name: str = "", text: str = "",
        states: tuple[str, ...] = ("enabled", "sensitive", "showing"), actions: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"path": path, "id": id, "name": name, "role": role, "description": "", "box": box, "text": text, "value": None,
            "states": list(states), "actions": list(actions)}


class SignIn(Screen):
    root = Text("sign-in-form")
    site = Field("sign-in-site", T(en="Jira site"))
    token = Field("sign-in-token", T(en="API token"))
    submit = Button("sign-in-submit", T(en="Sign in"))
    help = Button(None, T(en="Help"))


class Helper:
    """Answers the driver's requests the way the resident helper does, from a tree the test holds."""

    def __init__(self) -> None:
        self.tree = [
            raw([0], "form", (0, 0, 800, 600), id="sign-in-form", name="Sign in to Jira"),
            raw([0, 0], "entry", (100, 100, 500, 130), id="sign-in-site", name="Jira site", text="http://old"),
            raw([0, 1], "password text", (100, 150, 500, 180), id="sign-in-token", name="API token"),
            raw([0, 2], "push button", (100, 200, 200, 230), id="sign-in-submit", name="Sign in", actions=("click",)),
            raw([0, 3], "push button", (300, 200, 400, 230), name="Help"),
        ]
        self.sent: list[tuple[str, dict[str, Any]]] = []

    def ask(self, op: str, **fields: Any) -> dict[str, Any]:
        self.sent.append((op, fields))
        if op == "tree":
            return {"ok": True, "nodes": self.tree}
        if op == "act":
            return {"ok": True, "acted": True}
        if op == "focus":
            for node in self.tree:
                node["states"] = [s for s in node["states"] if s != "focused"] + (["focused"] if node["path"] == fields["path"] else [])
            return {"ok": True, "focused": True}
        if op == "type":
            focused = next(node for node in self.tree if "focused" in node["states"])
            if focused["role"] != "password text":
                focused["text"] = fields["text"]
        return {"ok": True}


@pytest.fixture
def helper(monkeypatch: pytest.MonkeyPatch) -> Helper:
    helper = Helper()
    monkeypatch.setattr(Desktop, "ask", lambda self, op, **fields: helper.ask(op, **fields))
    return helper


def window() -> Desktop:
    return Desktop(("/bin/true",), lang="en", timeout=0.0)


def test_a_node_carries_its_accessible_id_names_role_and_states() -> None:
    node = accessible(raw([0, 2], "push button", (1, 2, 3, 4), id="go", name="Go", states=("showing",), actions=("click",)))

    assert isinstance(node, Accessible)
    assert (node.id, node.names, node.kind, node.box, node.path, node.actions) == ("go", ("Go",), "push button", (1, 2, 3, 4), (0, 2), ("click",))
    assert node.enabled is False
    assert accessible(raw([0], "entry", (0, 0, 1, 1), name="Site", text="http://x")).names == ("Site", "http://x")


def test_a_component_is_found_by_its_accessible_id_and_else_by_name_and_role(helper: Helper) -> None:
    desktop = window()

    assert desktop.locate(SignIn.submit).box == (100, 200, 200, 230)
    assert desktop.locate(SignIn.help).box == (300, 200, 400, 230)
    assert desktop.find(Text("sign-in-renamed")) is None


def test_a_component_whose_id_is_gone_fails_naming_it(helper: Helper) -> None:
    helper.tree[3]["id"] = "sign-in-go"

    with pytest.raises(BookError, match="sign-in-submit"):
        window().press(SignIn.submit)


def test_pressing_runs_the_nodes_action_and_clicks_a_node_without_one(helper: Helper) -> None:
    desktop = window()

    desktop.press(SignIn.submit)
    desktop.press(SignIn.help)

    acts = [(op, fields) for op, fields in helper.sent if op in ("act", "click")]
    assert acts == [("act", {"path": [0, 2], "id": "sign-in-submit"}), ("click", {"x": 350, "y": 215, "held": ()})]


def test_a_click_on_a_control_misses_the_control_drawn_in_its_middle(helper: Helper) -> None:
    helper.tree.append(raw([0, 3, 0], "push button", (330, 205, 370, 225), name="Copy", actions=("click",)))

    window().press(SignIn.help)

    assert [fields for op, fields in helper.sent if op == "click"] == [{"x": 325, "y": 215, "held": ()}]


def test_a_control_with_an_action_and_a_chip_in_its_middle_is_clicked_beside_the_chip(helper: Helper) -> None:
    helper.tree.append(raw([0, 2, 0], "push button", (130, 205, 170, 225), name="Label", actions=("click",)))

    window().press(SignIn.submit)

    assert [(op, fields) for op, fields in helper.sent if op in ("act", "click")] == [("click", {"x": 125, "y": 215, "held": ()})]


@pytest.mark.parametrize(("op", "does"), [("act", lambda desktop: desktop.press(SignIn.submit)),
                                          ("focus", lambda desktop: desktop.fill(SignIn.site, "http://acme"))])
def test_a_control_the_window_drew_elsewhere_since_the_read_is_found_again(helper: Helper, monkeypatch: pytest.MonkeyPatch, op: str,
                                                                           does: Callable[[Desktop], None]) -> None:
    told: list[list[int]] = []

    def ask(_self: Desktop, asked: str, **fields: Any) -> dict[str, Any]:
        if asked == op:
            told.append(fields["path"])
            if len(told) == 1:
                for node in helper.tree[1:]:
                    node["path"] = [0, 0, *node["path"][1:]]
                raise Gone(f"no node at {fields['path']}")
        return helper.ask(asked, **fields)

    monkeypatch.setattr(Desktop, "ask", ask)

    does(Desktop(("/bin/true",), lang="en", timeout=1.0))

    first, again = told
    assert again == [0, 0, *first[1:]]


def test_a_node_that_left_is_told_apart_from_a_request_the_window_refused() -> None:
    asked = {"op": "act", "path": [0, 8, 1]}

    assert [answered(Refusing(refusal), asked) for refusal in (LookupError("no node"), ValueError("no key"))] == [
        {"ok": False, "gone": True, "error": "no node"}, {"ok": False, "gone": False, "error": "no key"}]


class Refusing:
    refusals = ()

    def __init__(self, refusal: Exception) -> None:
        self.refusal = refusal

    def act(self, _path: list[int], _wanted: str) -> bool:
        raise self.refusal


def test_filling_a_field_focuses_it_clears_it_and_types(helper: Helper) -> None:
    desktop = window()

    desktop.fill(SignIn.site, "http://127.0.0.1:8787")

    assert desktop.value(SignIn.site) == "http://127.0.0.1:8787"
    typed = [fields for op, fields in helper.sent if op in ("keys", "type")]
    assert typed == [{"combo": "ctrl+a"}, {"combo": "BackSpace"}, {"text": "http://127.0.0.1:8787"}]


PICKER = Select("status-options", T(en="Change status"), "moves the issue", unlisted="the statuses Jira offers")


def standing_picker(helper: Helper) -> None:
    helper.tree += [
        raw([1], "list box", (600, 100, 800, 400), id="status-options", name="Change status"),
        raw([1, 1], "list item", (600, 160, 800, 190), id="status-20002", name="In Review", actions=("click",)),
        raw([1, 0], "list item", (600, 120, 800, 150), id="status-20001", name="In Progress", actions=("click",)),
    ]


def test_a_list_box_that_shows_its_entries_is_picked_in_without_a_tap(helper: Helper) -> None:
    standing_picker(helper)

    window().fill(PICKER, "In Review")

    acts = [(op, fields) for op, fields in helper.sent if op in ("act", "click", "keys")]
    assert acts == [("act", {"path": [1, 1], "id": "status-20002"})]


def test_a_list_box_without_the_entry_is_unreachable_and_stays_open(helper: Helper) -> None:
    standing_picker(helper)

    with pytest.raises(CannotReach, match=r"offers only \['In Progress', 'In Review'\]"):
        window().fill(PICKER, "To Do")

    assert not [op for op, _ in helper.sent if op in ("act", "click", "keys")]


def test_a_secret_field_reads_back_what_was_typed(helper: Helper) -> None:
    desktop = window()

    desktop.fill(SignIn.token, "fake-jira-token")

    assert desktop.value(SignIn.token) == "fake-jira-token"
    assert ("type", {"text": "fake-jira-token"}) in helper.sent


def test_a_machine_without_the_session_tools_is_refused_naming_each(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(linux_module.shutil, "which", lambda tool: None if tool in ("Xvfb", "gnome-keyring-daemon") else f"/usr/bin/{tool}")
    monkeypatch.setattr(linux_module.os, "access", lambda path, mode: path != linux_module.at_spi()[0])

    missing = LinuxSession(tmp_path, log=lambda name: (tmp_path / name).open("ab"), until=lambda holds, failed: holds(), keyring=True).missing()

    assert missing[:3] == ["Xvfb (xvfb)", f"{linux_module.at_spi()[0]} (at-spi2-core)", "gnome-keyring-daemon (gnome-keyring)"]
    with pytest.raises(Unhealthy, match="lacks Xvfb"):
        window().start()


def test_the_surface_places_each_host_in_the_command_and_env() -> None:
    class App(DesktopSurface):
        command = ("{home}/bin/app", "--site", "{api}")
        env = {"APP_SITE": "{api}", "APP_CONFIG": "{home}/config"}
        keyring = True

    desktop = App(Environment(name="local", hosts={"api": "http://127.0.0.1:8787"}), (SignIn,), "en").browser

    assert isinstance(desktop, Desktop)
    assert desktop.command == ("{home}/bin/app", "--site", "http://127.0.0.1:8787")
    assert desktop.env == {"APP_SITE": "http://127.0.0.1:8787", "APP_CONFIG": "{home}/config"}
    assert desktop.keyring is True


SPRINT = Button("sprint-filter", T(en="Sprint"))
SPRINT_OPEN = Phase("sprint open", when=Condition("the sprint filter is open"), states=(Is(SPRINT, EXPANDED, "true"),))


def phased(helper: Helper, *states: str) -> DesktopSurface:
    class App(DesktopSurface):
        timeout = 0.0

    helper.tree.append(raw([0, 4], "push button", (500, 20, 600, 50), id="sprint-filter", name="Sprint",
                           states=("enabled", "sensitive", "showing", *states)))
    return App(Environment(name="local", hosts={}), (SignIn,), "en")


@pytest.mark.parametrize(("states", "faults"), [(("expanded",), []), ((), ["sprint-filter is expanded 'false', wanted 'true'"])])
def test_a_phase_that_claims_a_filter_is_expanded_reads_the_nodes_expanded_state(helper: Helper, states: tuple[str, ...],
                                                                                 faults: list[str]) -> None:
    surface = phased(helper, *states)

    assert surface.phase_faults(SignIn, SPRINT_OPEN, ((SPRINT_OPEN.states[0], "true"),)) == faults


def test_a_claim_that_a_text_input_is_disabled_fails_naming_the_at_spi_gap(helper: Helper) -> None:
    surface = phased(helper)

    faults = surface.phase_faults(SignIn, Phase("locked", disabled=(SignIn.site, SPRINT)), ())

    assert faults == ["sprint-filter is enabled", "sign-in-site disabled: a desktop text input reports itself editable over AT-SPI "
                      "whether or not it takes keys, so the run cannot read it disabled"]


def test_a_state_at_spi_carries_no_word_for_fails_naming_it(helper: Helper) -> None:
    surface = phased(helper)
    sorted_by = Is(SPRINT, Aspect("sorted", "aria-sort"), "ascending")

    assert surface.phase_faults(SignIn, SPRINT_OPEN, ((sorted_by, "ascending"),)) == ["sprint-filter sorted: AT-SPI carries no state for aria-sort"]
