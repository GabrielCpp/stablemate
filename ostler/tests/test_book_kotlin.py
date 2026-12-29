"""Kotlin (`.kt`, `.kts`) parsing, reachability, staleness digests, and KMP test filtering."""

from __future__ import annotations

from pathlib import Path

import pytest

from book_fakes import commit_files, git
from ostler.book import sources, unitstore
from ostler.book.codereach import CodeReach
from ostler.book.mentions import TESTS, Mentions

APP = {
    "composeApp/src/commonMain/kotlin/com/acme/home/HomeScreen.kt": """@file:Suppress("UNUSED")
package com.acme.home

import com.acme.ui.CountCard
import com.acme.words.title as heading
import com.acme.state.*
import com.acme.theme.Theme.accent

@Composable
fun HomeScreen(state: HomeState, store: Store) {
    val open = state.current()
    store.save("home")
    CountCard(label = "${heading("home")} $open", color = accent())
    badge(open)
}

fun unrelated(): Int = 99
""",
    "composeApp/src/commonMain/kotlin/com/acme/home/HomeHelpers.kt": """package com.acme.home

/* outer /* nested */ comment */
internal fun badge(count: Int): String = "n=$count"

fun strayNeighbor(): Int = 1
""",
    "composeApp/src/commonMain/kotlin/com/acme/ui/CountCard.kt": """package com.acme.ui

@Composable
fun CountCard(label: String, color: Int) {
    renderText(label)
}

private fun renderText(value: String): String = value
""",
    "composeApp/src/commonMain/kotlin/com/acme/words/Words.kt": '''package com.acme.words

fun title(key: String): String = when (key) {
    "home" -> """Home's }"""
    else -> ""
}

const val UNUSED_LABEL = "unused"
''',
    "composeApp/src/commonMain/kotlin/com/acme/theme/Theme.kt": """package com.acme.theme

object Theme {
    fun accent(): Int = 0x112233
    fun muted(): Int = 0x999999
}
""",
    "composeApp/src/commonMain/kotlin/com/acme/state/HomeState.kt": """package com.acme.state

typealias ItemCount = Int

interface Store {
    fun save(id: String)
    fun load(id: String): String
    fun ping(): Boolean = true
}

class DiskStore : Store {
    override fun save(id: String) {
        writeDisk(id)
    }

    override fun load(id: String): String = readDisk(id)
}

fun writeDisk(id: String): String = id
fun readDisk(id: String): String = id

data class Snapshot(val total: ItemCount)

value class Token(val raw: String)

sealed interface UiState {
    data object Loading : UiState
    data class Ready(val total: ItemCount) : UiState
}

enum class Plan {
    FREE,
    PLUS;

    fun limit(): Int = 3
}

class HomeState {
    fun current(): ItemCount = compute()
    fun unused(): ItemCount = Plan.FREE.limit()
    private fun compute(): ItemCount = Snapshot(4).total
}
""",
    "composeApp/src/commonTest/kotlin/com/acme/state/FakeStore.kt": """package com.acme.state

class FakeStore : Store {
    override fun save(id: String) {
        recordFake(id)
    }

    override fun load(id: String): String = id
}

fun recordFake(id: String): String = id
""",
    "composeApp/src/androidUnitTest/kotlin/com/acme/home/HomeScreenTest.kt": """package com.acme.home

class HomeScreenTest {
    fun smoke() = badge(1)
}
""",
    "composeApp/src/iosTest/kotlin/com/acme/home/IosHelper.kt": """package com.acme.home

fun iosOnlyTestHelper(): Int = 1
""",
    "composeApp/build.gradle.kts": """val appVersion = "1.0.0"

plugins {
    id("org.jetbrains.kotlin.multiplatform")
}
""",
}

HOME = "composeApp/src/commonMain/kotlin/com/acme/home/HomeScreen.kt"
HELPERS = "composeApp/src/commonMain/kotlin/com/acme/home/HomeHelpers.kt"
STATE = "composeApp/src/commonMain/kotlin/com/acme/state/HomeState.kt"
WORDS = "composeApp/src/commonMain/kotlin/com/acme/words/Words.kt"
THEME = "composeApp/src/commonMain/kotlin/com/acme/theme/Theme.kt"
UI = "composeApp/src/commonMain/kotlin/com/acme/ui/CountCard.kt"


@pytest.fixture
def app(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    commit_files(tmp_path, APP, "feat: kotlin app")
    return tmp_path


def reached(app: Path, path: str = HOME, name: str = "HomeScreen") -> set[str]:
    return set(CodeReach(str(app), "HEAD").reach(path, name).symbols)


def test_composable_screen_reaches_same_package_imports_wildcards_aliases_and_interface_impls(app: Path) -> None:
    got = reached(app)
    assert got == {
        f"{HOME}::HomeScreen",
        f"{HELPERS}::badge",
        f"{UI}::CountCard",
        f"{UI}::renderText",
        f"{WORDS}::title",
        f"{THEME}::Theme.accent",
        f"{THEME}::Theme",
        f"{STATE}::HomeState",
        f"{STATE}::HomeState.current",
        f"{STATE}::HomeState.compute",
        f"{STATE}::Snapshot",
        f"{STATE}::ItemCount",
        f"{STATE}::Store",
        f"{STATE}::Store.save",
        f"{STATE}::DiskStore.save",
        f"{STATE}::DiskStore",
        f"{STATE}::writeDisk",
    }
    assert not any("FakeStore" in sym or "HomeScreenTest" in sym or "IosHelper" in sym for sym in got)
    assert f"{STATE}::readDisk" not in got
    assert f"{STATE}::HomeState.unused" not in got
    assert f"{THEME}::Theme.muted" not in got


def test_companion_object_and_abstract_class_resolution(tmp_path: Path) -> None:
    files = {
        "src/commonMain/kotlin/com/acme/Runner.kt": """package com.acme

abstract class Worker {
    abstract fun run(): Int
    fun doubled(): Int = run() * 2
}

class RealWorker : Worker() {
    override fun run(): Int = computeWork()
    companion object {
        fun build(): RealWorker = RealWorker()
    }
}

fun computeWork(): Int = 7
fun entry(): Int {
    val worker: Worker = RealWorker.build()
    return worker.doubled()
}
""",
    }
    git(tmp_path, "init", "-q")
    commit_files(tmp_path, files, "feat: worker")
    got = set(CodeReach(str(tmp_path), "HEAD").reach("src/commonMain/kotlin/com/acme/Runner.kt", "entry").symbols)
    assert "src/commonMain/kotlin/com/acme/Runner.kt::RealWorker.build" in got
    assert "src/commonMain/kotlin/com/acme/Runner.kt::Worker.doubled" in got
    assert "src/commonMain/kotlin/com/acme/Runner.kt::RealWorker.run" in got
    assert "src/commonMain/kotlin/com/acme/Runner.kt::computeWork" in got


@pytest.mark.parametrize(("path", "old", "new", "moved"), [
    pytest.param(HELPERS, '"n=$count"', '"count=$count"', True, id="same-package helper"),
    pytest.param(WORDS, "Home's", "House's", True, id="aliased import string"),
    pytest.param(STATE, "writeDisk(id)", "writeDisk(id + id)", True, id="interface implementation"),
    pytest.param(STATE, "Snapshot(4)", "Snapshot(5)", True, id="implicit this sibling method"),
    pytest.param(WORDS, '"unused"', '"still unused"', False, id="unreached top-level val"),
    pytest.param(STATE, "readDisk(id)", "readDisk(id + id)", False, id="uncalled interface method"),
    pytest.param(STATE, "Plan.FREE.limit()", "Plan.PLUS.limit()", False, id="uncalled class method"),
    pytest.param(HELPERS, "/* outer /* nested */ comment */", "/* updated /* inner */ comment */", False, id="nested block comment"),
])
def test_kotlin_screen_is_stale_only_for_code_it_reaches(app: Path, path: str, old: str, new: str, moved: bool) -> None:
    before = CodeReach(str(app), "HEAD").reach(HOME, "HomeScreen").digest
    commit_files(app, {path: APP[path].replace(old, new)}, "fix: change")
    after = CodeReach(str(app), "HEAD").reach(HOME, "HomeScreen").digest
    assert (before != after) is moved


@pytest.mark.parametrize(("path", "is_test"), [
    ("composeApp/src/commonTest/kotlin/com/acme/FakeStore.kt", True),
    ("composeApp/src/androidUnitTest/kotlin/com/acme/RepoHelper.kt", True),
    ("composeApp/src/androidInstrumentedTest/kotlin/com/acme/UiFlow.kt", True),
    ("composeApp/src/iosTest/kotlin/com/acme/IosBridge.kt", True),
    ("composeApp/src/jvmTest/kotlin/com/acme/DesktopCheck.kt", True),
    ("composeApp/src/desktopTest/kotlin/com/acme/WindowCheck.kt", True),
    ("composeApp/src/commonMain/kotlin/com/acme/HomeScreenTest.kt", True),
    ("composeApp/src/commonMain/kotlin/com/acme/HomeScreenTests.kt", True),
    ("composeApp/src/commonMain/kotlin/com/acme/HomeScreen.kt", False),
    ("composeApp/src/androidMain/kotlin/com/acme/Platform.kt", False),
    ("composeApp/src/iosMain/kotlin/com/acme/Platform.kt", False),
])
def test_kmp_test_paths_are_detected(path: str, is_test: bool) -> None:
    assert bool(TESTS.search(path)) is is_test


def test_kts_and_kt_roundtrip_through_unitstore_and_sources(app: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OSTLER_INDEX_DIR", str(tmp_path / "idx"))
    kts = unitstore.unit_of("composeApp/build.gradle.kts", APP["composeApp/build.gradle.kts"])
    assert {s.name for s in kts.symbols} == {"appVersion", ""}
    assert unitstore.unit_of("composeApp/build.gradle.kts", APP["composeApp/build.gradle.kts"]) == kts

    assert sources.defined("suspend fun fetchProfile(id: String): Profile {") == "fetchProfile"
    assert sources.defined("sealed interface UiState {", types=True) == "UiState"
    assert sources.defined("data class Snapshot(val total: Int)", types=True) == "Snapshot"
    assert sources.defined("typealias ItemCount = Int", types=True) == "ItemCount"

    base = git(app, "rev-parse", "HEAD").strip()
    commit = commit_files(app, {HELPERS: APP[HELPERS].replace('"n=$count"', '"c=$count"')}, "fix: badge")
    assert sources.symbol_commits(str(app), base, f"{HELPERS}::badge") == [commit]

    mentions = Mentions(str(app), ("composeApp/src/commonMain",), ())
    closure = mentions.closure(HELPERS, "badge")
    assert any(mentions.nodes[idx].name == "HomeScreen" for idx in closure)
