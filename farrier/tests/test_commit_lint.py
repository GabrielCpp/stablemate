"""`commit_lint:` rule files: the listing, the scan a commit runs and the library's proof of each rule."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from farrier import cli, commit_lint, lint_rules
from farrier.install import load_sources, set_layers, skill_assets
from farrier.lint_rules import findings

RULES = """\
id: no-swallowed-failure
language: python
message: a catch that drops the failure
note: per `checked` "A catch decides"
rule:
  kind: except_clause
  has:
    kind: block
    has: { kind: pass_statement }
metadata:
  bad:
    - |
      try:
          run()
      except ValueError:
          pass
  good:
    - |
      try:
          run()
      except ValueError:
          raise
"""
SWALLOW = "try:\n    run()\nexcept ValueError:\n    pass\n"
RAISE = "try:\n    run()\nexcept ValueError:\n    raise\n"


@pytest.fixture
def library(tmp_path: Path) -> Path:
    root = tmp_path / "agents"
    skill = root / "library" / "skills" / "demo" / "checked" / "SKILL.md"
    (skill.parent / "rules").mkdir(parents=True)
    (skill.parent / "rules" / "lint.yml").write_text(RULES, encoding="utf-8")
    skill.write_text(
        "---\nname: checked\ndescription: a skill that ships lint rules\ncommit_lint: rules/lint.yml\n---\n\n# Checked\n",
        encoding="utf-8",
    )
    (root / "packs").mkdir()
    return root


pytestmark = pytest.mark.usefixtures("wired_library")


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "demo"
    repo.mkdir()
    (repo / "agents.yml").write_text("agents:\n  claude: true\nskills:\n  - demo/checked\n", encoding="utf-8")
    _git(repo, "init", "-q")
    return repo


def _stage(repo: Path, name: str, text: str) -> None:
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text(text, encoding="utf-8")
    _git(repo, "add", name)


def _lint(repo: Path, library: Path, *paths: str) -> int:
    rules = library / "library" / "skills" / "demo" / "checked" / "rules" / "lint.yml"
    return cli.main(["lint", "--repo", str(repo), "--rules", f"demo-checked={rules}", *paths])


def test_checks_list_one_lint_line_naming_each_rule_file(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = _repo(tmp_path)

    assert cli.main(["checks", "--repo", str(repo)]) == 0

    rules = library / "library" / "skills" / "demo" / "checked" / "rules" / "lint.yml"
    assert capsys.readouterr().out.splitlines()[1] == (
        f"/bin/farrier lint --repo {repo.resolve()} --rules demo-checked={rules}"
    )


def test_checks_name_the_installed_rule_file_when_there_is_one(library: Path, tmp_path: Path, capsys):
    set_layers(library)
    repo = _repo(tmp_path)
    installed = repo / ".claude" / "skills" / "demo-checked" / "rules" / "lint.yml"
    installed.parent.mkdir(parents=True)
    installed.write_text(RULES, encoding="utf-8")

    assert cli.main(["checks", "--repo", str(repo)]) == 0

    assert f"--rules demo-checked={installed}" in capsys.readouterr().out


def test_a_rule_file_ships_with_its_skill(library: Path):
    [source] = load_sources(library / "library" / "skills", "skill")

    assert [asset.rel for asset in skill_assets(source)] == ["rules/lint.yml"]


def test_lint_refuses_a_staged_file_that_matches_a_rule(library: Path, tmp_path: Path, capsys):
    repo = _repo(tmp_path)
    _stage(repo, "app/job.py", SWALLOW)

    assert _lint(repo, library) == 1

    assert (
        "  app/job.py:3: a catch that drops the failure (per `checked` \"A catch decides\") "
        "[demo-checked: no-swallowed-failure]"
    ) in capsys.readouterr().err


def test_lint_passes_a_staged_file_no_rule_matches(library: Path, tmp_path: Path, capsys):
    repo = _repo(tmp_path)
    _stage(repo, "app/job.py", RAISE)

    assert _lint(repo, library) == 0
    assert capsys.readouterr().err == ""


def test_lint_leaves_a_file_the_commit_does_not_stage(library: Path, tmp_path: Path):
    repo = _repo(tmp_path)
    _stage(repo, "app/ok.py", RAISE)
    (repo / "app" / "draft.py").write_text(SWALLOW, encoding="utf-8")

    assert _lint(repo, library) == 0


def test_lint_leaves_a_match_on_lines_the_commit_does_not_change(library: Path, tmp_path: Path):
    repo = _repo(tmp_path)
    _stage(repo, "app/job.py", SWALLOW + "\n\nLIMIT = 1\n")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "old")
    _stage(repo, "app/job.py", SWALLOW + "\n\nLIMIT = 2\n")

    assert _lint(repo, library) == 0

    _stage(repo, "app/job.py", SWALLOW.replace("ValueError", "KeyError") + "\n\nLIMIT = 2\n")

    assert _lint(repo, library) == 1


def test_lint_judges_only_the_paths_the_commit_names(library: Path, tmp_path: Path):
    repo = _repo(tmp_path)
    _stage(repo, "app/ok.py", RAISE)
    _stage(repo, "app/job.py", SWALLOW)

    assert _lint(repo, library, "app/ok.py") == 0
    assert _lint(repo, library, "app/job.py") == 1


def test_lint_passes_a_file_waived_for_that_rule_with_a_reason(library: Path, tmp_path: Path):
    repo = _repo(tmp_path)
    _stage(repo, "app/job.py", SWALLOW)
    _stage(repo, "app/other.py", SWALLOW)
    (repo / ".agent-checks.toml").write_text(
        '[commit-lint.allow.no-swallowed-failure]\n"app/job.py" = "the probe has no caller to tell"\n"app/other.py" = ""\n',
        encoding="utf-8",
    )

    assert _lint(repo, library, "app/job.py") == 0
    assert _lint(repo, library, "app/other.py") == 1


def test_lint_waiver_globs_match_nested_and_single_segment_patterns(library: Path, tmp_path: Path):
    repo = _repo(tmp_path)
    _stage(repo, "app/src/desktopTest/TopTest.py", SWALLOW)
    _stage(repo, "app/src/desktopTest/pkg/sub/DeepTest.py", SWALLOW)
    _stage(repo, "app/src/commonMain/Prod.py", SWALLOW)
    _stage(repo, "app/routes/[id]/page.py", SWALLOW)
    _stage(repo, "app/one/a.py", SWALLOW)
    _stage(repo, "app/one/nested/b.py", SWALLOW)
    _stage(repo, "app/probe1.py", SWALLOW)
    _stage(repo, "app/probe12.py", SWALLOW)
    (repo / ".agent-checks.toml").write_text(
        '[commit-lint.allow.no-swallowed-failure]\n'
        '"app/src/desktopTest/**/*.py" = "legacy compose test API on 1.8"\n'
        '"app/routes/[id]/page.py" = "exact path with brackets"\n'
        '"app/one/*.py" = "single directory wildcard"\n'
        '"app/probe?.py" = "single char wildcard"\n',
        encoding="utf-8",
    )

    assert _lint(repo, library, "app/src/desktopTest/TopTest.py") == 0
    assert _lint(repo, library, "app/src/desktopTest/pkg/sub/DeepTest.py") == 0
    assert _lint(repo, library, "app/src/commonMain/Prod.py") == 1
    assert _lint(repo, library, "app/routes/[id]/page.py") == 0
    assert _lint(repo, library, "app/one/a.py") == 0
    assert _lint(repo, library, "app/one/nested/b.py") == 1
    assert _lint(repo, library, "app/probe1.py") == 0
    assert _lint(repo, library, "app/probe12.py") == 1


def test_lint_cannot_judge_without_the_engine(library: Path, tmp_path: Path, monkeypatch, capsys):
    repo = _repo(tmp_path)
    _stage(repo, "app/job.py", RAISE)
    monkeypatch.setattr(commit_lint, "engine", lambda: None)

    assert _lint(repo, library) == 2
    assert "`ast-grep` is not installed" in capsys.readouterr().err


def test_lint_cannot_judge_with_a_rule_file_the_engine_refuses(library: Path, tmp_path: Path, capsys):
    repo = _repo(tmp_path)
    _stage(repo, "app/job.py", RAISE)
    (library / "library" / "skills" / "demo" / "checked" / "rules" / "lint.yml").write_text(
        "id: broken\nlanguage: python\nrule:\n  patern: x\n", encoding="utf-8"
    )

    assert _lint(repo, library) == 2
    assert "could not judge" in capsys.readouterr().err


def _codes(tmp_path: Path, rules: str | None, run: object = "rules/lint.yml") -> list[str]:
    if rules is not None:
        (tmp_path / "rules").mkdir(exist_ok=True)
        (tmp_path / "rules" / "lint.yml").write_text(rules, encoding="utf-8")
    return [code for _, code, _ in findings({"commit_lint": run}, tmp_path)]


def test_a_proven_rule_file_has_no_finding(tmp_path: Path):
    assert _codes(tmp_path, RULES) == []


def test_a_source_without_the_key_has_no_finding(tmp_path: Path):
    assert findings({"name": "plain"}, tmp_path) == []


@pytest.mark.parametrize(
    ("run", "code"),
    [
        (["rules/lint.yml"], "lint-not-a-path"),
        ("lint.yml", "lint-outside-rules"),
        ("scripts/lint.yml", "lint-outside-rules"),
        ("rules/../lint.yml", "lint-outside-rules"),
        ("rules/gone.yml", "lint-rules-missing"),
    ],
)
def test_a_rule_file_farrier_cannot_install_is_refused(tmp_path: Path, run: object, code: str):
    assert _codes(tmp_path, RULES, run) == [code]


def test_a_rule_file_that_is_not_yaml_or_holds_no_rule_is_refused(tmp_path: Path):
    assert _codes(tmp_path, "id: [unclosed\n") == ["lint-rules-not-yaml"]
    assert _codes(tmp_path, "\n") == ["lint-rules-empty"]


def test_a_rule_without_a_name_a_message_or_examples_is_refused(tmp_path: Path):
    rules = (
        "language: python\nrule: {pattern: x}\n---\n"
        "id: bare\nlanguage: python\nrule: {pattern: x}\n---\n"
        "id: bare\nlanguage: python\nmessage: m\nrule: {pattern: x}\nmetadata: {bad: [x], good: [y]}\n---\n"
        "id: odd\nlanguage: cobol\nmessage: m\nrule: {pattern: x}\nmetadata: {bad: [x], good: [y]}\n"
    )

    assert _codes(tmp_path, rules) == [
        "lint-rule-no-id",
        "lint-rule-no-message",
        "lint-rule-no-example",
        "lint-rule-duplicate",
        "lint-rule-no-path",
    ]


def test_a_rule_the_engine_refuses_is_refused(tmp_path: Path):
    rules = "id: broken\nlanguage: python\nmessage: m\nrule: {patern: x}\nmetadata: {bad: [x], good: [y]}\n"

    assert _codes(tmp_path, rules) == ["lint-rules-refused"]


def test_a_rule_that_misses_its_bad_example_or_matches_its_good_one_is_refused(tmp_path: Path):
    rules = (
        "id: misses\nlanguage: python\nmessage: m\nrule: {pattern: stop()}\nmetadata: {bad: ['go()'], good: ['go()']}\n---\n"
        "id: overreaches\nlanguage: python\nmessage: m\nrule: {pattern: go()}\nmetadata: {bad: ['go()'], good: ['go()']}\n"
    )

    assert _codes(tmp_path, rules) == ["lint-rule-misses", "lint-rule-overreaches"]


def test_a_rule_scoped_to_a_folder_is_proven_at_the_path_its_examples_name(tmp_path: Path):
    scoped = RULES.replace("rule:\n", "files: ['**/core/**']\nrule:\n", 1)

    assert _codes(tmp_path, scoped) == ["lint-rule-misses"]
    assert _codes(tmp_path, scoped.replace("metadata:\n", "metadata:\n  path: core/job.py\n", 1)) == []


def test_a_rule_file_goes_unproven_without_the_engine(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(lint_rules, "engine", lambda: None)

    assert _codes(tmp_path, RULES) == ["lint-unproven"]


def test_a_rule_written_for_two_languages_is_proven_and_run_in_both(tmp_path: Path):
    skill = tmp_path / "skill"
    (skill / "rules").mkdir(parents=True)
    rules = skill / "rules" / "lint.yml"
    rules.write_text(
        "id: no-debugger\nlanguage: [typescript, tsx]\nmessage: a debugger statement\n"
        "rule:\n  kind: debugger_statement\n"
        "metadata:\n  bad:\n    - |\n      debugger;\n  good:\n    - |\n      run();\n",
        encoding="utf-8",
    )
    (tmp_path / "a.ts").write_text("debugger;\n", encoding="utf-8")
    (tmp_path / "b.tsx").write_text("debugger;\n", encoding="utf-8")

    assert findings({"commit_lint": "rules/lint.yml"}, skill) == []
    matched = lint_rules.scan(str(lint_rules.engine()), rules, tmp_path, ["a.ts", "b.tsx"])
    assert sorted((match.rule, match.file) for match in matched) == [("no-debugger", "a.ts"), ("no-debugger", "b.tsx")]
