"""Swift (`.swift`) parsing, reachability, staleness digests, and SwiftPM/Xcode test filtering."""

from __future__ import annotations

from pathlib import Path

import pytest

from book_fakes import commit_files, git
from ostler.book import sources, unitstore
from ostler.book.codereach import CodeReach
from ostler.book.mentions import TESTS, Mentions

APP = {
    "Sources/AcmeApp/Views/HomeView.swift": """import SwiftUI
import AcmeUI

struct HomeView: View {
    let state: HomeState
    let store: Store

    var body: some View {
        let open = state.current()
        store.save(id: "home")
        return CountCard(label: "\\(title("home")) \\(open)")
    }

    func unusedViewHelper() -> Int {
        return 42
    }
}
""",
    "Sources/AcmeApp/State/HomeState.swift": """/* outer /* nested */ comment */
typealias ItemCount = Int

protocol Store {
    func save(id: String)
    func load(id: String) -> String
}

class DiskStore: Store {
    func save(id: String) {
        writeDisk(id)
    }

    func load(id: String) -> String {
        return readDisk(id)
    }
}

func writeDisk(_ id: String) -> String {
    return id
}

func readDisk(_ id: String) -> String {
    return id
}

actor CounterActor {
    var total: ItemCount = 4
    func value() -> ItemCount {
        return total
    }
}

enum Plan {
    case free
    case plus
}

class HomeState {
    init() {
        warmCache()
    }

    func current() -> ItemCount {
        return compute()
    }

    private func compute() -> ItemCount {
        return 4
    }
}

func warmCache() {}
""",
    "Sources/AcmeApp/State/HomeState+Extras.swift": """extension HomeState {
    func reset() {
        clearDisk()
    }
}

func clearDisk() {}
""",
    "Sources/AcmeUI/CountCard.swift": """import SwiftUI

public struct CountCard: View {
    public let label: String

    public var body: some View {
        return renderLabel(label)
    }
}

func renderLabel(_ text: String) -> String {
    return #"raw \\#(text) \\(ignored)"#
}
""",
    "Sources/AcmeUI/Words.swift": '''public func title(_ key: String) -> String {
    switch key {
    case "home":
        return """
        Home's }
        """
    default:
        return ""
    }
}

let unusedWord = "unused"
''',
    "Tests/AcmeTests/FakeStore.swift": """@testable import AcmeApp

final class FakeStore: Store {
    func save(id: String) {
        recordFake(id)
    }

    func load(id: String) -> String {
        return id
    }
}

func recordFake(_ id: String) {}
""",
    "Sources/AcmeApp/HomeViewTests.swift": """func testHomeView() {
    warmCache()
}
""",
}

HOME = "Sources/AcmeApp/Views/HomeView.swift"
STATE = "Sources/AcmeApp/State/HomeState.swift"
EXTRAS = "Sources/AcmeApp/State/HomeState+Extras.swift"
CARD = "Sources/AcmeUI/CountCard.swift"
WORDS = "Sources/AcmeUI/Words.swift"


@pytest.fixture
def app(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    commit_files(tmp_path, APP, "feat: swift app")
    return tmp_path


def reached(app: Path, path: str = HOME, name: str = "HomeView.body") -> set[str]:
    return set(CodeReach(str(app), "HEAD").reach(path, name).symbols)


def test_swift_view_reaches_same_module_subfolders_imports_swiftui_body_and_protocol_impls(app: Path) -> None:
    got = reached(app)
    assert got == {
        f"{HOME}::HomeView",
        f"{HOME}::HomeView.state",
        f"{HOME}::HomeView.store",
        f"{HOME}::HomeView.body",
        f"{CARD}::CountCard",
        f"{CARD}::CountCard.label",
        f"{CARD}::CountCard.body",
        f"{CARD}::renderLabel",
        f"{WORDS}::title",
        f"{STATE}::HomeState",
        f"{STATE}::HomeState.init",
        f"{STATE}::warmCache",
        f"{STATE}::HomeState.current",
        f"{STATE}::HomeState.compute",
        f"{STATE}::ItemCount",
        f"{STATE}::Store",
        f"{STATE}::Store.save",
        f"{STATE}::DiskStore",
        f"{STATE}::DiskStore.save",
        f"{STATE}::writeDisk",
        f"{EXTRAS}::HomeState",
    }
    assert not any("FakeStore" in sym or "HomeViewTests" in sym for sym in got)
    assert f"{STATE}::readDisk" not in got
    assert f"{EXTRAS}::clearDisk" not in got
    assert f"{HOME}::HomeView.unusedViewHelper" not in got


def test_extension_conformance_and_flat_folder_module_scope(tmp_path: Path) -> None:
    files = {
        "iosApp/Service.swift": """protocol Gateway {
    func send(_ msg: String)
}

struct LiveGateway {}

func dispatch(gw: Gateway) {
    gw.send("hi")
}
""",
        "iosApp/LiveGateway+Gateway.swift": """extension LiveGateway: Gateway {
    func send(_ msg: String) {
        deliver(msg)
    }
}

func deliver(_ msg: String) -> String {
    return msg
}
""",
    }
    git(tmp_path, "init", "-q")
    commit_files(tmp_path, files, "feat: iosApp")
    got = set(CodeReach(str(tmp_path), "HEAD").reach("iosApp/Service.swift", "dispatch").symbols)
    assert "iosApp/LiveGateway+Gateway.swift::LiveGateway.send" in got
    assert "iosApp/LiveGateway+Gateway.swift::deliver" in got


@pytest.mark.parametrize(("path", "old", "new", "moved"), [
    pytest.param(WORDS, "Home's", "House's", True, id="cross-module interpolated call"),
    pytest.param(STATE, "writeDisk(id)", "writeDisk(id + id)", True, id="protocol implementation"),
    pytest.param(STATE, "return 4", "return 5", True, id="implicit self sibling method"),
    pytest.param(CARD, "renderLabel(label)", "renderLabel(label + label)", True, id="SwiftUI child view body"),
    pytest.param(WORDS, '"unused"', '"still unused"', False, id="unreached module constant"),
    pytest.param(STATE, "readDisk(id)", "readDisk(id + id)", False, id="uncalled protocol method"),
    pytest.param(EXTRAS, "clearDisk()", "clearDisk(); clearDisk()", False, id="uncalled extension method"),
    pytest.param(STATE, "/* outer /* nested */ comment */", "/* changed /* nested */ comment */", False, id="nested block comment"),
])
def test_swift_view_is_stale_only_for_code_it_reaches(app: Path, path: str, old: str, new: str, moved: bool) -> None:
    before = CodeReach(str(app), "HEAD").reach(HOME, "HomeView.body").digest
    commit_files(app, {path: APP[path].replace(old, new)}, "fix: change")
    after = CodeReach(str(app), "HEAD").reach(HOME, "HomeView.body").digest
    assert (before != after) is moved


@pytest.mark.parametrize(("path", "is_test"), [
    ("Tests/AcmeTests/FakeStore.swift", True),
    ("iosApp/HomeViewTests.swift", True),
    ("iosApp/HomeViewTest.swift", True),
    ("Sources/AcmeApp/Views/HomeView.swift", False),
    ("iosApp/AppDelegate.swift", False),
])
def test_swift_test_paths_are_detected(path: str, is_test: bool) -> None:
    assert bool(TESTS.search(path)) is is_test


def test_swift_roundtrips_through_unitstore_and_sources(app: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OSTLER_INDEX_DIR", str(tmp_path / "idx"))
    unit = unitstore.unit_of(STATE, APP[STATE])
    assert "DiskStore.save" in {s.name for s in unit.symbols}
    assert unitstore.unit_of(STATE, APP[STATE]) == unit

    assert sources.defined("public mutating func syncNow() async {") == "syncNow"
    assert sources.defined("public struct CountCard: View {", types=True) == "CountCard"
    assert sources.defined("protocol Store {", types=True) == "Store"
    assert sources.defined("actor CounterActor {", types=True) == "CounterActor"
    assert sources.defined("extension HomeState {", types=True) == "HomeState"

    base = git(app, "rev-parse", "HEAD").strip()
    commit = commit_files(app, {WORDS: APP[WORDS].replace("Home's", "Cabin's")}, "fix: word")
    assert sources.symbol_commits(str(app), base, f"{WORDS}::title") == [commit]

    mentions = Mentions(str(app), ("Sources",), ())
    closure = mentions.closure(STATE, "writeDisk")
    assert any(mentions.nodes[idx].name == "save" for idx in closure)
