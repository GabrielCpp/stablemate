"""The `pre-commit` gate that refuses a commit adding a copy of code the repo already has."""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[2]
    / "base-library/library/skills/architecture/code-structure/scripts/check_clones.py"
)
FIXTURES = Path(__file__).parent / "fixtures" / "check_clones"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_clones", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


gate = _load()

GO_BODY = (
    "package xlsx\n\nimport \"fmt\"\n\n"
    "func WriteSheet(rows []string, total int) (string, error) {\n"
    "\tout := \"\"\n"
    "\tfor index, row := range rows {\n"
    "\t\tif row == \"\" {\n"
    "\t\t\treturn \"\", fmt.Errorf(\"row %d is empty of %d\", index, total)\n"
    "\t\t}\n"
    "\t\tout += fmt.Sprintf(\"%d:%s;\", index, row)\n"
    "\t}\n"
    "\treturn out, nil\n"
    "}\n"
)


def _report() -> dict:
    return json.loads((FIXTURES / "report.json").read_text(encoding="utf-8"))


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        [
            "git", "-C", str(repo),
            "-c", "user.name=gate", "-c", "user.email=gate@example.com",
            "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
            *args,
        ],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    (tmp_path / "api-service/xlsx").mkdir(parents=True)
    (tmp_path / "reporting-service/xlsx").mkdir(parents=True)
    (tmp_path / "gen").mkdir()
    (tmp_path / "docs").mkdir()
    (tmp_path / "api-service/xlsx/sheet.go").write_text(GO_BODY, encoding="utf-8")
    (tmp_path / "reporting-service/xlsx/sheet.go").write_text(GO_BODY, encoding="utf-8")
    (tmp_path / "gen/emit.go").write_text("// This is a generated file - do not edit.\n" + GO_BODY, encoding="utf-8")
    (tmp_path / "docs/notes.md").write_text("# Notes\n\n```go\n" + GO_BODY + "```\n", encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "base")
    return tmp_path


def _stage_copy(repo: Path) -> None:
    (repo / "api-service/xlsx/extra.go").write_text(
        GO_BODY.replace("WriteSheet", "WriteExtra"), encoding="utf-8"
    )
    _git(repo, "add", "api-service/xlsx/extra.go")


def _side(path: str, start: int, end: int):
    return gate.Side(path, start, end)


def _pair(first, second, lines: int = 10, is_new: bool = True):
    return gate.CopyPair(first, second, lines, is_new)


def test_a_hunk_header_with_a_count_adds_that_many_lines():
    diff = "+++ b/a.go\n@@ -3,0 +4,3 @@\n"

    assert gate.parse_span(diff) == {"a.go": [(4, 6)]}


def test_a_hunk_header_without_a_count_adds_one_line():
    diff = "+++ b/a.go\n@@ -3 +4 @@\n"

    assert gate.parse_span(diff) == {"a.go": [(4, 4)]}


def test_a_pure_deletion_hunk_adds_no_lines():
    diff = "+++ b/a.go\n@@ -3,2 +2,0 @@\n"

    assert gate.parse_span(diff) == {"a.go": []}


def test_several_files_and_hunks_keep_their_own_ranges():
    diff = (
        "diff --git a/a.go b/a.go\n+++ b/a.go\n@@ -1 +1,2 @@\n@@ -9,0 +11 @@\n"
        "diff --git a/b/c.py b/b/c.py\n+++ b/b/c.py\n@@ -0,0 +1,5 @@\n"
    )

    assert gate.parse_span(diff) == {"a.go": [(1, 2), (11, 11)], "b/c.py": [(1, 5)]}


def test_a_new_pair_with_an_added_first_side_is_kept():
    pair = _pair(_side("a.go", 5, 14), _side("b.go", 5, 14))

    assert gate.copy_pairs([pair], {"a.go": [(1, 20)]}) == [pair]


def test_a_new_pair_with_only_the_second_side_added_is_kept_with_that_side_first():
    old, added = _side("a.go", 5, 14), _side("b.go", 5, 14)

    assert gate.copy_pairs([_pair(old, added)], {"b.go": [(5, 14)]}) == [_pair(added, old)]


def test_a_new_pair_the_commit_only_edits_inside_is_dropped():
    pair = _pair(_side("a.go", 13, 58), _side("b.go", 19, 64))

    assert gate.copy_pairs([pair], {"a.go": [(55, 58)]}) == []


def test_a_new_pair_counts_once_the_added_lines_reach_the_minimum():
    pair = _pair(_side("a.go", 13, 58), _side("b.go", 19, 64))

    assert gate.copy_pairs([pair], {"a.go": [(10, 14), (56, 60)]}) == [pair]


def test_an_old_pair_is_dropped_even_when_the_commit_touches_it():
    pair = _pair(_side("a.go", 5, 14), _side("b.go", 5, 14), is_new=False)

    assert gate.copy_pairs([pair], {"a.go": [(1, 20)]}) == []


def test_a_new_pair_outside_the_added_lines_is_dropped():
    """A third copy re-pairs the old two as new; only a pair that overlaps the change is the commit's."""
    pair = _pair(_side("a.go", 5, 14), _side("b.go", 5, 14))

    assert gate.copy_pairs([pair], {"a.go": [(20, 30)], "b.go": []}) == []


def test_a_third_copy_is_kept_when_the_new_flag_lands_on_its_older_sibling():
    original = _side("a.go", 5, 14)
    added, older = _side("b.go", 1, 10), _side("c.go", 1, 10)
    pairs = [_pair(original, added, is_new=False), _pair(original, older)]

    assert gate.copy_pairs(pairs, {"b.go": [(1, 10)]}) == [_pair(added, original, is_new=False)]


def test_a_moved_copy_stays_dropped_when_its_clone_gained_no_copy():
    original, moved = _side("a.go", 5, 14), _side("b.go", 1, 10)

    assert gate.copy_pairs([_pair(original, moved, is_new=False)], {"b.go": [(1, 10)]}) == []


@pytest.mark.parametrize(
    "path",
    ["tests/test_a.py", "pkg/tests/helpers.py", "web/a.test.tsx", "web/a.spec.ts", "api/a_test.go", "web/__tests__/a.ts"],
)
def test_a_copy_inside_one_test_file_is_dropped(path: str):
    pair = _pair(_side(path, 5, 14), _side(path, 25, 34))

    assert gate.copy_pairs([pair], {path: [(25, 34)]}) == []


def test_a_copy_inside_one_production_file_is_kept():
    added, old = _side("a.go", 25, 34), _side("a.go", 5, 14)

    assert gate.copy_pairs([_pair(added, old)], {"a.go": [(25, 34)]}) == [_pair(added, old)]


def test_a_copy_across_two_test_files_is_kept():
    added, old = _side("tests/test_a.py", 5, 14), _side("tests/test_b.py", 5, 14)

    assert gate.copy_pairs([_pair(added, old)], {"tests/test_a.py": [(5, 14)]}) == [_pair(added, old)]


def test_a_test_file_copying_production_code_is_kept():
    added, old = _side("tests/test_a.py", 5, 14), _side("pkg/a.py", 5, 14)

    assert gate.copy_pairs([_pair(added, old)], {"tests/test_a.py": [(5, 14)]}) == [_pair(added, old)]


def test_a_same_file_copy_still_refuses_through_its_pair_in_another_test_file():
    added = _side("tests/test_a.py", 25, 34)
    here, there = _side("tests/test_a.py", 5, 14), _side("tests/test_b.py", 5, 14)
    pairs = [_pair(added, here), _pair(added, there)]

    assert gate.copy_pairs(pairs, {"tests/test_a.py": [(25, 34)]}) == [_pair(added, there)]


def test_the_default_scan_covers_tests_and_leaves_mocks_and_fixtures_out(tmp_path: Path):
    globs = gate.threshold(tmp_path).ignore_globs

    assert "**/tests/**" not in globs
    assert "**/*.test.tsx" not in globs
    assert "**/mocks/**" in globs
    assert "**/fixtures/**" in globs


def test_the_recorded_report_yields_the_new_copy_and_nothing_else(repo: Path):
    _stage_copy(repo)
    limits = gate.threshold(repo)

    pairs = gate.pairs_from_report(_report(), repo, limits)
    kept = gate.copy_pairs(pairs, {"api-service/xlsx/extra.go": [(1, 17)]})

    assert [(p.first.path, p.second.path) for p in kept] == [
        ("api-service/xlsx/extra.go", "api-service/xlsx/sheet.go")
    ]


def test_the_end_of_both_sides_comes_from_the_line_count(repo: Path):
    """The detector's second-side end disagrees with its line count in some pairs."""
    _stage_copy(repo)
    report = {
        "duplicates": [
            {
                "firstFile": {"name": "api-service/xlsx/extra.go", "start": 5, "end": 99},
                "secondFile": {"name": "api-service/xlsx/sheet.go", "start": 7, "end": 99},
                "lines": 4,
                "isNew": True,
            }
        ]
    }

    (pair,) = gate.pairs_from_report(report, repo, gate.threshold(repo))

    assert (pair.first.end, pair.second.end) == (8, 10)


def test_a_file_carrying_a_generated_marker_is_dropped(repo: Path):
    _stage_copy(repo)

    pairs = gate.pairs_from_report(_report(), repo, gate.threshold(repo))

    assert all(side.path != "gen/emit.go" for p in pairs for side in (p.first, p.second))


def test_a_markdown_code_block_name_is_dropped(repo: Path):
    _stage_copy(repo)

    pairs = gate.pairs_from_report(_report(), repo, gate.threshold(repo))

    assert all("notes.md" not in side.path for p in pairs for side in (p.first, p.second))


def test_a_pair_inside_a_declared_coincidence_is_dropped():
    pair = _pair(_side("api-service/errors/map.go", 1, 9), _side("reporting-service/errors/map.go", 1, 9))
    entry = gate.Coincidence(
        files=("api-service/errors/map.go", "reporting-service/errors/*.go"),
        reasons=("the public wire codes", "the internal report codes"),
    )

    assert gate.copy_pairs([pair], {"api-service/errors/map.go": [(1, 9)]}, [entry]) == []


def test_a_coincidence_does_not_cover_a_pair_with_one_file_outside_it():
    pair = _pair(_side("web-app/map.go", 1, 9), _side("api-service/errors/map.go", 1, 9))
    entry = gate.Coincidence(("api-service/errors/map.go",), ("one", "two"))

    assert gate.copy_pairs([pair], {"web-app/map.go": [(1, 9)]}, [entry]) == [pair]


def test_a_coincidence_with_one_reason_fails_even_when_no_pair_uses_it(repo: Path):
    (repo / gate.CONFIG).write_text(
        '[[check-clones.coincidence]]\nfiles = ["a.go", "b.go"]\nreasons = ["only one", "only one"]\n',
        encoding="utf-8",
    )
    _stage_copy(repo)

    problems, pairs = gate.check_clones(repo, lambda root, limits, base: {"duplicates": []})

    assert pairs == []
    assert len(problems) == 1 and "a.go" in problems[0] and "two reasons" in problems[0]


def test_the_defaults_apply_without_a_config_file(tmp_path: Path):
    limits = gate.threshold(tmp_path)

    assert (limits.min_tokens, limits.min_lines) == (50, 5)
    assert limits.ignore == gate.DEFAULT_IGNORE
    assert limits.markers == gate.GENERATED_MARKERS
    assert limits.coincidences == ()


def test_an_ignore_override_replaces_the_defaults_but_keeps_the_always_ignored(tmp_path: Path):
    (tmp_path / gate.CONFIG).write_text(
        '[check-clones]\nmin-tokens = 80\nignore = ["**/gen/**"]\n', encoding="utf-8"
    )

    limits = gate.threshold(tmp_path)

    assert limits.min_tokens == 80
    assert limits.ignore_globs == ("**/gen/**", *gate.ALWAYS_IGNORE)
    assert "**/tests/**" not in limits.ignore_globs


def test_lockfiles_stay_ignored_when_a_repo_overrides_the_ignore_list(tmp_path: Path):
    (tmp_path / gate.CONFIG).write_text('[check-clones]\nignore = ["**/gen/**"]\n', encoding="utf-8")

    globs = gate.threshold(tmp_path).ignore_globs

    for lockfile in ("**/package-lock.json", "**/pnpm-lock.yaml", "**/*.lock", "**/go.sum", "**/*.swagger.json"):
        assert lockfile in globs


def _unit(tmp_path: Path, name: str, text: str, line: int):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return gate.enclosing_unit(path, line)


def test_a_go_method_with_a_receiver_names_the_method(tmp_path: Path):
    text = "package a\n\nfunc (s *Sheet) Write(rows []string) error {\n\treturn nil\n}\n"

    assert _unit(tmp_path, "a.go", text, 4) == "Write"


def test_a_nested_python_def_names_the_innermost_one(tmp_path: Path):
    text = "def outer():\n    def inner():\n        return 1\n    return inner\n"

    assert _unit(tmp_path, "a.py", text, 3) == "inner"


def test_a_typescript_arrow_const_names_the_const(tmp_path: Path):
    text = "export const writeSheet = async (rows: string[]) => {\n  return rows;\n};\n"

    assert _unit(tmp_path, "a.ts", text, 2) == "writeSheet"


def test_a_dart_method_names_the_method_and_skips_control_flow(tmp_path: Path):
    text = "class Sheet {\n  void write(List<String> rows) {\n    if (rows.isEmpty) {\n      return;\n    }\n  }\n}\n"

    assert _unit(tmp_path, "a.dart", text, 4) == "write"


def test_a_kotlin_extension_function_names_the_function(tmp_path: Path):
    text = (
        "class Sheet {\n"
        "    override suspend fun <T> List<T>.write(rows: List<String>): Int {\n"
        "        if (rows.isEmpty()) {\n"
        "            return 0\n"
        "        }\n"
        "        return rows.size\n"
        "    }\n"
        "}\n"
    )

    assert _unit(tmp_path, "a.kt", text, 4) == "write"


def test_a_kotlin_declaration_names_the_type_past_its_modifiers(tmp_path: Path):
    text = "sealed interface State {\n    data object Loading : State\n    val busy: Boolean\n}\n"

    assert _unit(tmp_path, "a.kt", text, 1) == "State"
    assert _unit(tmp_path, "a.kt", text, 3) == "Loading"


def test_kotlin_test_source_sets_are_test_paths():
    assert gate.is_test("shared/src/commonMain/kotlin/a/NotesTest.kt")
    assert gate.is_test("shared/src/jvmTest/kotlin/a/Fakes.kt")
    assert not gate.is_test("shared/src/commonMain/kotlin/a/Notes.kt")


def test_a_range_across_two_units_is_labelled_with_both(tmp_path: Path):
    (tmp_path / "a.py").write_text("def one():\n    x = 1\n\ndef two():\n    y = 2\n", encoding="utf-8")

    text = gate.label(tmp_path, _side("a.py", 2, 5))

    assert text == "a.py:2-5 (one .. two)"


def test_an_unknown_extension_is_reported_as_a_raw_range(tmp_path: Path):
    (tmp_path / "a.rb").write_text("def one\nend\n", encoding="utf-8")

    assert gate.label(tmp_path, _side("a.rb", 1, 2)) == "a.rb:1-2"


def _tarball(binary: str, payload: bytes) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        info = tarfile.TarInfo(f"package/bin/{binary}")
        info.size = len(payload)
        archive.addfile(info, io.BytesIO(payload))
    return buffer.getvalue()


def _registry(tmp_path: Path, data: bytes) -> Path:
    registry = tmp_path / "registry"
    package = registry / "jscpd-test" / "-"
    package.mkdir(parents=True)
    (package / f"jscpd-test-{gate.JSCPD_VERSION}.tgz").write_bytes(data)
    return registry


def _platforms(data: bytes, integrity: str | None = None) -> dict:
    digest = "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode("ascii")
    return {("test", "x64", ""): gate.Platform("jscpd-test", integrity or digest)}


def test_an_unset_cache_variable_falls_back_to_the_user_cache(tmp_path: Path):
    path = gate.detector_path({"XDG_CACHE_HOME": str(tmp_path)}, binary="jscpd")

    assert path == tmp_path / "stablemate" / "tools" / "jscpd" / gate.JSCPD_VERSION / "jscpd"


def test_the_detector_is_installed_from_a_verified_tarball(tmp_path: Path):
    data = _tarball("jscpd", b"#!/bin/sh\nexit 0\n")
    registry = _registry(tmp_path, data)
    env = {gate.CACHE_ENV: str(tmp_path / "cache")}

    target = gate.ensure_detector(
        env, _platforms(data), ("test", "x64", ""), registry.as_uri(), fetch=_read_url
    )

    assert target == tmp_path / "cache/tools/jscpd" / gate.JSCPD_VERSION / "jscpd"
    assert target.read_bytes() == b"#!/bin/sh\nexit 0\n"
    assert target.stat().st_mode & 0o111
    assert [p.name for p in target.parent.iterdir()] == ["jscpd"]


def _read_url(url: str) -> bytes:
    return Path(url.removeprefix("file://")).read_bytes()


def test_a_wrong_integrity_installs_nothing(tmp_path: Path):
    data = _tarball("jscpd", b"payload")
    registry = _registry(tmp_path, data)
    env = {gate.CACHE_ENV: str(tmp_path / "cache")}
    platforms = _platforms(data, integrity="sha512-AAAA")

    with pytest.raises(gate.DetectorMissing, match="integrity"):
        gate.ensure_detector(env, platforms, ("test", "x64", ""), registry.as_uri(), fetch=_read_url)

    assert not (tmp_path / "cache").exists()


def test_an_installed_detector_is_not_downloaded_again(tmp_path: Path):
    env = {gate.CACHE_ENV: str(tmp_path)}
    target = gate.detector_path(env, "jscpd")
    target.parent.mkdir(parents=True)
    target.write_bytes(b"present")

    def refuse(url: str) -> bytes:
        raise AssertionError(f"downloaded {url}")

    found = gate.ensure_detector(
        env, {("test", "x64", ""): gate.Platform("jscpd-test", "sha512-x")}, ("test", "x64", ""), fetch=refuse
    )

    assert found == target and target.read_bytes() == b"present"


def test_an_unsupported_platform_is_a_missing_detector(tmp_path: Path):
    with pytest.raises(gate.DetectorMissing, match="plan9"):
        gate.ensure_detector({gate.CACHE_ENV: str(tmp_path)}, {}, ("plan9", "x64", ""))


def test_main_fails_naming_both_locations_when_the_commit_adds_a_copy(repo: Path, capsys):
    _stage_copy(repo)

    code = gate.main(["--root", str(repo)], lambda root, limits, base: _report())

    err = capsys.readouterr().err
    assert code == 1
    assert "api-service/xlsx/extra.go:5-17 (WriteExtra)" in err
    assert "repeats api-service/xlsx/sheet.go:5-17 (WriteSheet), 13 lines" in err
    assert "coincidence" in err
    assert "2.13" not in err


def _cross_build_report() -> dict:
    side = {"name": "api-service/xlsx/extra.go", "start": 5, "end": 17}
    other = {"name": "reporting-service/xlsx/sheet.go", "start": 5, "end": 17}
    return {"duplicates": [{"firstFile": side, "secondFile": other, "lines": 13, "isNew": True}]}


def _two_builds(repo: Path) -> None:
    (repo / "api-service/go.mod").write_text("module example.com/api\n", encoding="utf-8")
    (repo / "reporting-service/go.mod").write_text("module example.com/report\n", encoding="utf-8")


def test_main_names_both_builds_and_rule_2_13_when_the_copies_sit_in_two_builds(repo: Path, capsys):
    _two_builds(repo)
    _stage_copy(repo)

    code = gate.main(["--root", str(repo)], lambda root, limits, base: _cross_build_report())

    err = capsys.readouterr().err
    assert code == 1
    assert "across two builds, api-service and reporting-service: rule 2.13 applies" in err
    assert "share it as a library" in err


def _test_copy_report() -> dict:
    side = {"name": "api-service/tests/test_extra.py", "start": 1, "end": 13}
    other = {"name": "api-service/tests/test_sheet.py", "start": 1, "end": 13}
    return {"duplicates": [{"firstFile": side, "secondFile": other, "lines": 13, "isNew": True}]}


def _stage_test_copy(repo: Path) -> None:
    tests = repo / "api-service/tests"
    tests.mkdir()
    (tests / "test_sheet.py").write_text("x = 1\n" * 13, encoding="utf-8")
    _git(repo, "add", "api-service/tests/test_sheet.py")
    _git(repo, "commit", "-qm", "sheet tests")
    (tests / "test_extra.py").write_text("x = 1\n" * 13, encoding="utf-8")
    _git(repo, "add", "api-service/tests/test_extra.py")


def test_main_points_a_copy_between_test_files_at_the_shared_helper_rule(repo: Path, capsys):
    _stage_test_copy(repo)

    code = gate.main(["--root", str(repo)], lambda root, limits, base: _test_copy_report())

    err = capsys.readouterr().err
    assert code == 1
    assert "rule 14 of the testing-design skill" in err


def test_main_leaves_the_shared_helper_rule_out_of_a_production_copy(repo: Path, capsys):
    _stage_copy(repo)

    gate.main(["--root", str(repo)], lambda root, limits, base: _report())

    assert "testing-design" not in capsys.readouterr().err


def test_json_marks_a_copy_between_test_files(repo: Path, capsys):
    _stage_test_copy(repo)

    gate.main(["--root", str(repo), "--json"], lambda root, limits, base: _test_copy_report())

    assert json.loads(capsys.readouterr().out)["pairs"][0]["tests"] is True


def test_json_names_the_build_of_each_side(repo: Path, capsys):
    _two_builds(repo)
    _stage_copy(repo)

    gate.main(["--root", str(repo), "--json"], lambda root, limits, base: _cross_build_report())

    pair = json.loads(capsys.readouterr().out)["pairs"][0]
    assert pair["added"]["build"] == "api-service"
    assert pair["existing"]["build"] == "reporting-service"


def test_main_passes_when_the_report_has_no_new_pair(repo: Path, capsys):
    _stage_copy(repo)

    code = gate.main(["--root", str(repo)], lambda root, limits, base: {"duplicates": []})

    assert code == 0
    assert capsys.readouterr().err == ""


def test_main_passes_without_staged_paths_and_never_runs_the_detector(repo: Path):
    def refuse(root: Path, limits, base):
        raise AssertionError("the detector ran")

    assert gate.main(["--root", str(repo)], refuse) == 0


def test_main_passes_on_an_initial_commit(tmp_path: Path):
    _git(tmp_path, "init", "-q")
    (tmp_path / "a.go").write_text(GO_BODY, encoding="utf-8")
    _git(tmp_path, "add", "a.go")

    def refuse(root: Path, limits, base):
        raise AssertionError("the detector ran")

    assert gate.main(["--root", str(tmp_path)], refuse) == 0


def test_main_reports_a_missing_detector_as_a_failure(repo: Path, capsys):
    _stage_copy(repo)

    def missing(root: Path, limits, base):
        raise gate.DetectorMissing("no detector here")

    assert gate.main(["--root", str(repo)], missing) == 2
    assert "FAIL check_clones: no detector here" in capsys.readouterr().err


def _range_repo(repo: Path) -> str:
    base = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True, text=True
    ).stdout.strip()
    _stage_copy(repo)
    _git(repo, "commit", "-qm", "copy")
    with (repo / "reporting-service/xlsx/sheet.go").open("a", encoding="utf-8") as handle:
        handle.write("// uncommitted\n")
    return base


def test_range_mode_reads_the_span_since_the_base_and_hands_the_base_to_the_runner(repo: Path):
    base = _range_repo(repo)
    seen = []

    def runner(root: Path, limits, ref: str):
        seen.append(ref)
        return _report()

    problems, pairs = gate.check_clones(repo, runner, base)

    assert seen == [base]
    assert problems == []
    assert [(p.first.path, p.second.path) for p in pairs] == [
        ("api-service/xlsx/extra.go", "api-service/xlsx/sheet.go")
    ]
    assert gate.range_span(repo, base) == {
        "api-service/xlsx/extra.go": [(1, 14)],
        "reporting-service/xlsx/sheet.go": [(15, 15)],
    }


def test_range_mode_with_paths_reads_only_their_span(repo: Path):
    base = _range_repo(repo)
    only = ["reporting-service/xlsx/sheet.go"]

    def runner(root: Path, limits, ref: str):
        return _report()

    assert gate.range_span(repo, base, only) == {"reporting-service/xlsx/sheet.go": [(15, 15)]}
    assert gate.check_clones(repo, runner, base, only) == ([], [])


def test_main_with_base_takes_paths_after_a_double_dash(repo: Path, capsys):
    base = _range_repo(repo)

    code = gate.main(
        ["--root", str(repo), "--base", base, "--json", "--", "reporting-service/xlsx/sheet.go"],
        lambda root, limits, ref: _report(),
    )

    assert code == 0
    assert json.loads(capsys.readouterr().out) == {"pairs": [], "problems": []}


def test_range_mode_with_an_empty_span_never_runs_the_detector(repo: Path):
    def refuse(root: Path, limits, base):
        raise AssertionError("the detector ran")

    assert gate.check_clones(repo, refuse, "HEAD") == ([], [])


def test_json_prints_the_pair_with_both_sides_units_and_lines(repo: Path, capsys):
    _stage_copy(repo)

    code = gate.main(["--root", str(repo), "--json"], lambda root, limits, base: _report())

    captured = capsys.readouterr()
    assert code == 1
    assert captured.err == ""
    assert json.loads(captured.out) == {
        "pairs": [
            {
                "added": {
                    "path": "api-service/xlsx/extra.go",
                    "start": 5,
                    "end": 17,
                    "unit": "WriteExtra",
                    "build": ".",
                },
                "existing": {
                    "path": "api-service/xlsx/sheet.go",
                    "start": 5,
                    "end": 17,
                    "unit": "WriteSheet",
                    "build": ".",
                },
                "lines": 13,
                "tests": False,
            }
        ],
        "problems": [],
    }


def test_json_with_no_pair_prints_empty_lists_and_exits_zero(repo: Path, capsys):
    _stage_copy(repo)

    code = gate.main(
        ["--root", str(repo), "--json"], lambda root, limits, base: {"duplicates": []}
    )

    captured = capsys.readouterr()
    assert code == 0
    assert json.loads(captured.out) == {"pairs": [], "problems": []}


def test_range_mode_reports_a_missing_detector_as_exit_two(repo: Path, capsys):
    base = _range_repo(repo)

    def missing(root: Path, limits, ref: str):
        raise gate.DetectorMissing("no detector here")

    assert gate.main(["--root", str(repo), "--base", base, "--json"], missing) == 2
    assert "no detector here" in capsys.readouterr().err


def test_every_pair_keeps_old_pairs_longest_first_and_drops_the_excused_ones():
    short = _pair(_side("a.go", 1, 6), _side("b.go", 1, 6), lines=6, is_new=False)
    long = _pair(_side("c.go", 1, 20), _side("d.go", 1, 20), lines=20, is_new=False)
    same_test = _pair(_side("tests/test_a.py", 5, 14), _side("tests/test_a.py", 25, 34))
    covered = _pair(_side("api-service/errors/map.go", 1, 9), _side("reporting-service/errors/map.go", 1, 9))
    entry = gate.Coincidence(("*/errors/map.go",), ("the public wire codes", "the internal report codes"))

    assert gate.every_pair([short, same_test, long, covered], [entry]) == [long, short]


def test_all_mode_lists_an_old_copy_with_nothing_staged_and_runs_without_a_base(repo: Path):
    seen = []

    def runner(root: Path, limits, base):
        seen.append(base)
        return _report()

    problems, pairs = gate.all_clones(repo, runner)

    assert seen == [None]
    assert problems == []
    assert [(p.first.path, p.second.path, p.lines) for p in pairs] == [
        ("api-service/xlsx/sheet.go", "reporting-service/xlsx/sheet.go", 17)
    ]


def test_main_in_all_mode_counts_the_pairs_and_names_both_places(repo: Path, capsys):
    code = gate.main(["--root", str(repo), "--all"], lambda root, limits, base: _report())

    err = capsys.readouterr().err
    assert code == 1
    assert "the repository holds 1 pairs of copied code" in err
    assert "api-service/xlsx/sheet.go:1-17 (WriteSheet)" in err
    assert "repeats reporting-service/xlsx/sheet.go:1-17 (WriteSheet), 17 lines" in err


def test_json_in_all_mode_names_the_sides_first_and_second(repo: Path, capsys):
    gate.main(["--root", str(repo), "--all", "--json"], lambda root, limits, base: _report())

    (pair,) = json.loads(capsys.readouterr().out)["pairs"]
    assert pair["first"]["path"] == "api-service/xlsx/sheet.go"
    assert pair["second"]["path"] == "reporting-service/xlsx/sheet.go"
    assert "added" not in pair


@pytest.mark.parametrize("extra", [["--base", "HEAD"], ["api-service"]])
def test_all_mode_refuses_a_base_or_paths(repo: Path, extra: list[str]):
    def refuse(root: Path, limits, base):
        raise AssertionError("the detector ran")

    with pytest.raises(SystemExit) as exit_info:
        gate.main(["--root", str(repo), "--all", *extra], refuse)

    assert exit_info.value.code == 2
