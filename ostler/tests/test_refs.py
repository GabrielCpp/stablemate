"""`ostler.refs` — the `code:` bullet's grammar, which three readers share."""

from __future__ import annotations

import pytest

from ostler import refs


def test_one_bullet_may_cite_several_targets():
    """The case that was silently owning nothing: two backticked refs in one bullet."""
    value = "`docs-app/react-router.config.ts`, `docs-app/package.json`"
    assert refs.code_refs(value) == [
        "docs-app/react-router.config.ts", "docs-app/package.json",
    ]


def test_a_bullet_wrapped_across_lines_still_cites_both():
    """Found by diffing `ostler doctor` over a real book before and after this pass."""
    value = "`report/services/render.go::buildHTML`,\n`report/services/render.go::tmpl`"
    assert refs.code_refs(value) == [
        "report/services/render.go::buildHTML", "report/services/render.go::tmpl",
    ]


def test_prose_on_a_continuation_line_still_ends_the_run():
    """The line break is whitespace, not an exemption: what follows it is judged as before."""
    value = "`api/a.py`,\n`api/b.py`\nread by the `save` handler"
    assert refs.code_refs(value) == ["api/a.py", "api/b.py"]


def test_a_trailing_gloss_is_dropped_not_glued_on():
    """Prose after a ref is prose — a single-ref case that was mangled too."""
    value = "`web/app/components/navbar/Navbar.tsx::Navbar` (inline JSX, not a named export)"
    assert refs.code_refs(value) == ["web/app/components/navbar/Navbar.tsx::Navbar"]


def test_inline_code_inside_a_gloss_is_not_a_ref():
    """A gloss backticks its own identifiers; reading those as refs invents citations."""
    value = (
        "`legacy/src/Controller/EntityEditorController.php::tableViews` — the `tableViews` "
        "const, read by the `save` handler"
    )
    assert refs.code_refs(value) == [
        "legacy/src/Controller/EntityEditorController.php::tableViews",
    ]


def test_prose_before_the_first_span_falls_back_to_the_whole_value():
    """The run must lead: opening with prose is not the grammar, so the comma fallback applies."""
    assert refs.code_refs("see `api/a.py` for the handler") == [
        "see `api/a.py` for the handler",
    ]


def test_a_plain_single_ref_is_unchanged():
    assert refs.code_refs("`api/handlers.py::serve`") == ["api/handlers.py::serve"]
    assert refs.code_refs("api/handlers.py::serve") == ["api/handlers.py::serve"]


def test_without_backticks_commas_delimit():
    """No inline code anywhere means no backtick delimiter, so fall back to commas."""
    assert refs.code_refs("api/a.py, api/b.py") == ["api/a.py", "api/b.py"]


def test_a_repeated_key_arrives_as_a_list():
    assert refs.code_refs(["`api/a.py`", "`api/b.py`, `api/c.py`"]) == [
        "api/a.py", "api/b.py", "api/c.py",
    ]


def test_duplicates_collapse_in_first_seen_order():
    assert refs.code_refs("`api/b.py`, `api/a.py`, `api/b.py`") == ["api/b.py", "api/a.py"]


def test_an_absent_or_empty_bullet_cites_nothing():
    """Never invent a ref: a caller cannot distinguish "cited nothing" from "unreadable"."""
    assert refs.code_refs(None) == []
    assert refs.code_refs("") == []
    assert refs.code_refs([]) == []
    assert refs.code_refs("``") == []
    assert refs.code_refs("  ,  ") == []


def test_ref_path_splits_the_symbol_off():
    assert refs.ref_path("api/handlers.py::serve") == "api/handlers.py"
    assert refs.ref_path("api/handlers.py") == "api/handlers.py"


def test_normalize_ref_strips_a_single_targets_decoration():
    assert refs.normalize_ref(" `api/a.py`, ") == "api/a.py"


def test_parse_legacy_ref_has_no_repository_and_normalizes_its_path():
    assert refs.parse_code_ref(r"api\handlers.py::serve") == refs.CodeRef(
        repository="",
        path="api/handlers.py",
        symbol="serve",
    )


def test_parse_qualified_ref_preserves_its_symbol():
    assert refs.parse_code_ref(
        r'repo://acme/api\handlers.py::describe("a::b") > serves',
    ) == refs.CodeRef(
        repository="acme",
        path="api/handlers.py",
        symbol='describe("a::b") > serves',
    )


def test_qualified_refs_keep_the_same_path_distinct_between_repositories():
    value = "`repo://acme/src/main.py::run`, `repo://globex/src/main.py::run`"
    assert refs.code_refs(value) == [
        "repo://acme/src/main.py::run",
        "repo://globex/src/main.py::run",
    ]


def test_qualified_duplicates_collapse_in_first_seen_order():
    value = (
        "`repo://globex/src/b.py`, `repo://acme/src/a.py`, "
        "`repo://globex/src/b.py`"
    )
    assert refs.code_refs(value) == [
        "repo://globex/src/b.py",
        "repo://acme/src/a.py",
    ]


@pytest.mark.parametrize(
    "value",
    [
        "repo:///src/main.py::run",
        "repo://acme/::run",
        "repo://acme",
    ],
)
def test_explicit_parse_rejects_malformed_qualified_refs(value: str):
    with pytest.raises(ValueError, match="repository-qualified code ref"):
        refs.parse_code_ref(value)


def test_tolerant_bullet_extraction_keeps_malformed_qualified_refs():
    value = "`repo://acme/::run`, `repo://acme/src/main.py::run`"
    assert refs.code_refs(value) == [
        "repo://acme/::run",
        "repo://acme/src/main.py::run",
    ]


@pytest.mark.parametrize(
    "value",
    [
        "api/handlers.py",
        "api/handlers.py::serve",
        "repo://acme/api/handlers.py",
        'repo://acme/api/handlers.py::describe("a::b") > serves',
    ],
)
def test_render_roundtrips_parsed_refs(value: str):
    assert refs.render_code_ref(refs.parse_code_ref(value)) == value


def test_ref_path_returns_only_the_qualified_path_portion():
    assert refs.ref_path("repo://acme/api/handlers.py::serve") == "api/handlers.py"


def test_parse_strips_a_trailing_stamped_digest():
    assert refs.parse_code_ref("api/handlers.py::serve@3f9a1c07b2e4") == refs.CodeRef(
        repository="", path="api/handlers.py", symbol="serve", digest="3f9a1c07b2e4",
    )


def test_parse_qualified_ref_with_a_digest():
    assert refs.parse_code_ref("repo://acme/src/main.py::run@abcdef012345") == refs.CodeRef(
        repository="acme", path="src/main.py", symbol="run", digest="abcdef012345",
    )


def test_a_digest_shorter_or_longer_than_twelve_hex_chars_is_not_one():
    """The suffix pattern is exact-width — anything else is data the ref happens to end with."""
    assert refs.parse_code_ref("api/a.py::x@abc").digest is None
    assert refs.parse_code_ref("api/a.py::x@" + "a" * 13).digest is None


@pytest.mark.parametrize(
    "value",
    [
        "api/handlers.py@3f9a1c07b2e4",
        "api/handlers.py::serve@3f9a1c07b2e4",
        "repo://acme/api/handlers.py::serve@3f9a1c07b2e4",
    ],
)
def test_render_roundtrips_a_stamped_ref(value: str):
    assert refs.render_code_ref(refs.parse_code_ref(value)) == value


def test_a_stamped_multi_target_bullet_still_cites_both():
    """The parsing regression this grammar risked: a digest sits outside the backtick span as plain text, which — read verbatim — is prose and would end the leading run right after the first target, silently dropping every citation after it."""
    value = "`api/a.py` @3f9a1c07b2e4, `api/b.py` @abcdef012345"
    assert refs.code_refs(value) == [
        "api/a.py@3f9a1c07b2e4", "api/b.py@abcdef012345",
    ]


def test_a_stamped_bullet_wrapped_across_lines_still_cites_both():
    value = "`api/a.py` @3f9a1c07b2e4,\n`api/b.py` @abcdef012345"
    assert refs.code_refs(value) == [
        "api/a.py@3f9a1c07b2e4", "api/b.py@abcdef012345",
    ]


def test_a_trailing_gloss_after_a_stamped_ref_is_still_dropped():
    value = "`web/app/Navbar.tsx::Navbar` @3f9a1c07b2e4 (inline JSX, not a named export)"
    assert refs.code_refs(value) == ["web/app/Navbar.tsx::Navbar@3f9a1c07b2e4"]


@pytest.mark.parametrize(
    "path",
    [
        # KMP / Gradle source sets & Kotlin/Java test filenames
        "app/composeApp/src/commonTest/kotlin/com/acme/data/debug/DebugBridgeReviewTest.kt",
        "app/composeApp/src/commonTest/kotlin/com/acme/FakeTransport.kt",
        "app/composeApp/src/androidUnitTest/kotlin/com/acme/SessionHelper.kt",
        "app/composeApp/src/androidInstrumentedTest/kotlin/com/acme/UiFlowTest.kt",
        "app/composeApp/src/desktopTest/kotlin/com/acme/WindowFixture.kt",
        "app/composeApp/src/jvmTest/kotlin/com/acme/JvmBridgeSpec.kt",
        "app/composeApp/src/iosTest/kotlin/com/acme/KeychainFixture.kt",
        "app/composeApp/src/iosX64Test/kotlin/com/acme/IosX64Fixture.kt",
        "app/composeApp/src/iosArm64Test/kotlin/com/acme/IosArm64Fixture.kt",
        "app/composeApp/src/iosSimulatorArm64Test/kotlin/com/acme/IosSimFixture.kt",
        "app/composeApp/src/nativeTest/kotlin/com/acme/NativeFixture.kt",
        "app/composeApp/src/appleTest/kotlin/com/acme/AppleFixture.kt",
        "app/composeApp/src/wasmJsTest/kotlin/com/acme/WasmFixture.kt",
        "composeApp/FooTests.kt",
        "composeApp/FooSpec.kt",
        "server/src/main/java/com/acme/OrderTest.java",
        "server/src/main/java/com/acme/OrderTests.java",
        # Swift / iOS XCTest
        "iosApp/AcmeTests/SessionTests.swift",
        "iosApp/AcmeUITests/LaunchHelper.swift",
        "Sources/Acme/TokenTest.swift",
        # Existing Python / TS / JS / Go / Dart / PHP patterns
        "tests/test_app.py",
        "pkg/foo_test.py",
        "conftest.py",
        "api/handler_test.go",
        "web/app.test.ts",
        "web/app.spec.tsx",
        "web/app.test.js",
        "web/app.spec.jsx",
        "mobile/widget_test.dart",
        "legacy/OrderTest.php",
    ],
)
def test_is_test_source_recognizes_kmp_swift_and_existing_test_paths(path: str):
    assert refs.is_test_source(path) is True


@pytest.mark.parametrize(
    "path",
    [
        "app/composeApp/src/commonMain/kotlin/com/acme/Foo.kt",
        "app/composeApp/src/commonMain/kotlin/com/acme/data/debug/DebugBridge.kt",
        "app/composeApp/src/commonMain/kotlin/com/acme/abTest/Experiment.kt",
        "app/composeApp/src/androidMain/kotlin/com/acme/Latest.kt",
        "app/composeApp/src/iosMain/kotlin/com/acme/Platform.kt",
        "iosApp/Acme/ContentView.swift",
        "src/main/java/com/acme/ContestService.java",
        "api/app.py",
        "web/src/components/Button.tsx",
    ],
)
def test_is_test_source_rejects_production_files(path: str):
    assert refs.is_test_source(path) is False

