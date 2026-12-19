"""`localInstructions` aggregation: which sources go in, and which files come out."""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import pytest

from farrier._vendor.stablemate_core.harness import repo_harnesses
from farrier.install import main, render_expected, set_layers


def _library(tmp_path: Path) -> Path:
    root = tmp_path / "agents"
    skill = root / "library" / "skills" / "stablemate" / "ostler" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text(
        "---\nname: ostler\ndescription: x\n---\n\n# Ostler\n\nOstler rules.\n",
        encoding="utf-8",
    )
    prompt = root / "library" / "prompts" / "stablemate" / "commit.md"
    prompt.parent.mkdir(parents=True)
    prompt.write_text(
        "---\ndescription: Commit and push\n---\n\n# Commit\n\n$ARGUMENTS\n\n"
        "Push as you go.\n",
        encoding="utf-8",
    )
    (root / "packs").mkdir()
    return root


def _repo(
    tmp_path: Path,
    mapping: str,
    codex: bool = False,
    agents: Mapping[str, bool | Mapping[str, str]] | None = None,
) -> Path:
    repo = tmp_path / "demo"
    repo.mkdir(parents=True, exist_ok=True)
    selected: Mapping[str, bool | Mapping[str, str]] = (
        agents if agents is not None else {"claude": True, "codex": codex}
    )
    agents_lines = [
        f"  {name}: "
        + (
            "{" + ", ".join(f"{k}: {v}" for k, v in val.items()) + "}"
            if isinstance(val, Mapping)
            else str(val).lower()
        )
        for name, val in selected.items()
    ]
    (repo / "agents.yml").write_text(
        "agents:\n" + "\n".join(agents_lines) + "\n"
        "skills:\n  - stablemate/ostler\n"
        "prompts:\n  - stablemate/commit\n"
        "localInstructions:\n" + mapping,
        encoding="utf-8",
    )
    return repo


def _render(
    tmp_path: Path,
    mapping: str,
    codex: bool = False,
    agents: Mapping[str, bool | Mapping[str, str]] | None = None,
) -> tuple[Path, dict[Path, str]]:
    root = _library(tmp_path)
    set_layers(root)
    repo = _repo(tmp_path, mapping, codex, agents)
    from farrier.frontmatter import read_yaml
    from farrier.local_instructions import local_instructions

    config = read_yaml(repo / "agents.yml")

    return repo, render_expected(config, repo, local_instructions(config))


def test_prompt_body_is_aggregated_after_the_skills(tmp_path):
    repo, outputs = _render(
        tmp_path,
        "  - skills: [ostler]\n"
        "    prompts: [commit]\n"
        '    paths: ["."]\n'
        "    includeReadme: false\n",
    )
    body = outputs[repo / "AGENTS.md"]
    assert body.index("Ostler rules.") < body.index("Push as you go.")
    assert "description: Commit and push" not in body


def test_arguments_placeholder_is_dropped_when_aggregated(tmp_path):
    repo, outputs = _render(
        tmp_path,
        "  - prompts: [commit]\n"
        '    paths: ["."]\n'
        "    includeReadme: false\n",
    )
    assert "$ARGUMENTS" not in outputs[repo / "AGENTS.md"]
    assert "$ARGUMENTS" in outputs[repo / ".claude" / "commands" / "demo-commit.md"]


def test_prompt_only_mapping_needs_no_skill(tmp_path):
    repo, outputs = _render(
        tmp_path,
        '  - prompt: commit\n    paths: ["."]\n    includeReadme: false\n',
    )
    assert "Push as you go." in outputs[repo / "AGENTS.md"]


def test_mapping_with_no_source_is_rejected(tmp_path):
    with pytest.raises(SystemExit) as exc:
        _render(tmp_path, '  - paths: ["."]\n')
    assert "at least one source" in str(exc.value)


def test_claude_repo_writes_only_agents_md_by_default(tmp_path):
    repo, outputs = _render(
        tmp_path,
        '  - skill: ostler\n    paths: ["."]\n    includeReadme: false\n',
    )
    assert "Ostler rules." in outputs[repo / "AGENTS.md"]
    assert repo / "CLAUDE.md" not in outputs


def test_claude_md_flag_writes_the_agents_md_pointer(tmp_path):
    repo, outputs = _render(
        tmp_path,
        '  - skill: ostler\n    paths: ["."]\n'
        "    includeReadme: false\n    claudeMd: true\n",
    )
    assert "Ostler rules." in outputs[repo / "AGENTS.md"]
    pointer = outputs[repo / "CLAUDE.md"]
    assert "@AGENTS.md" in pointer
    assert "Ostler rules." not in pointer


def test_non_boolean_claude_md_is_rejected(tmp_path):
    with pytest.raises(SystemExit) as exc:
        _render(
            tmp_path,
            '  - skill: ostler\n    paths: ["."]\n    claudeMd: yes-please\n',
        )
    assert "claudeMd" in str(exc.value)


def test_install_removes_a_pointer_the_flag_no_longer_asks_for(tmp_path):
    root = _library(tmp_path)
    repo = _repo(
        tmp_path,
        '  - skill: ostler\n    paths: ["."]\n    claudeMd: true\n',
    )
    assert main(["install", "--repo", str(repo), "--library", str(root)]) == 0
    assert (repo / "CLAUDE.md").is_file()

    _repo(tmp_path, '  - skill: ostler\n    paths: ["."]\n')
    check = ["install", "--repo", str(repo), "--library", str(root), "--check"]
    assert main(check) == 1
    assert main(["install", "--repo", str(repo), "--library", str(root)]) == 0
    assert not (repo / "CLAUDE.md").exists()
    assert main(check) == 0


def test_install_keeps_a_hand_written_claude_md(tmp_path):
    root = _library(tmp_path)
    repo = _repo(tmp_path, '  - skill: ostler\n    paths: ["."]\n')
    (repo / "CLAUDE.md").write_text("Mine.\n", encoding="utf-8")
    assert main(["install", "--repo", str(repo), "--library", str(root)]) == 0
    assert (repo / "CLAUDE.md").read_text(encoding="utf-8") == "Mine.\n"


def test_codex_only_repo_gets_no_claude_pointer(tmp_path):
    root = _library(tmp_path)
    set_layers(root)
    repo = tmp_path / "demo"
    repo.mkdir()
    (repo / "agents.yml").write_text(
        "agents:\n  claude: false\n  codex: true\n"
        "skills:\n  - stablemate/ostler\n"
        "localInstructions:\n"
        '  - skill: ostler\n    paths: ["."]\n    includeReadme: false\n',
        encoding="utf-8",
    )
    from farrier.frontmatter import read_yaml
    from farrier.local_instructions import local_instructions

    config = read_yaml(repo / "agents.yml")

    outputs = render_expected(config, repo, local_instructions(config))
    assert "Ostler rules." in outputs[repo / "AGENTS.md"]
    assert repo / "CLAUDE.md" not in outputs


def _with_readme(tmp_path: Path) -> None:
    repo = tmp_path / "demo"
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "README.md").write_text("Local readme.\n", encoding="utf-8")


def test_readme_is_imported_when_claude_is_the_only_adapter(tmp_path):
    _with_readme(tmp_path)
    repo, outputs = _render(
        tmp_path,
        '  - skill: ostler\n    paths: ["."]\n    includeReadme: true\n    claudeMd: true\n',
        codex=False,
    )
    assert "@README.md" in outputs[repo / "CLAUDE.md"]
    assert "Local readme." not in outputs[repo / "AGENTS.md"]


def test_readme_is_left_out_when_the_entry_does_not_ask_for_it(tmp_path):
    _with_readme(tmp_path)
    repo, outputs = _render(
        tmp_path, '  - skill: ostler\n    paths: ["."]\n    claudeMd: true\n', codex=False
    )
    assert "Local readme." not in outputs[repo / "AGENTS.md"]
    assert "@README.md" not in outputs[repo / "CLAUDE.md"]


def test_readme_is_copied_when_no_pointer_is_written(tmp_path):
    _with_readme(tmp_path)
    repo, outputs = _render(
        tmp_path, '  - skill: ostler\n    paths: ["."]\n    includeReadme: true\n', codex=False
    )
    assert "Local readme." in outputs[repo / "AGENTS.md"]


def test_readme_is_copied_when_another_adapter_reads_the_file(tmp_path):
    _with_readme(tmp_path)
    repo, outputs = _render(
        tmp_path,
        '  - skill: ostler\n    paths: ["."]\n    includeReadme: true\n    claudeMd: true\n',
        codex=True,
    )
    assert "Local readme." in outputs[repo / "AGENTS.md"]
    assert "@README.md" not in outputs[repo / "CLAUDE.md"]


def test_legacy_include_readme_spellings_still_map_onto_the_boolean(tmp_path):
    _with_readme(tmp_path)
    repo, outputs = _render(
        tmp_path,
        '  - skill: ostler\n    paths: ["."]\n    includeReadme: inline\n',
    )
    assert "## Local README" in outputs[repo / "AGENTS.md"]


def test_unknown_include_readme_value_is_rejected(tmp_path):
    with pytest.raises(SystemExit) as exc:
        _render(
            tmp_path,
            '  - skill: ostler\n    paths: ["."]\n    includeReadme: maybe\n',
        )
    assert "includeReadme" in str(exc.value)


@pytest.mark.parametrize("name", ["AGENTS.md", "CLAUDE.md"])
def test_source_resolves_either_generated_file_to_skill_and_prompt(
    tmp_path, capsys, name
):
    root = _library(tmp_path)
    repo = _repo(
        tmp_path,
        "  - skills: [ostler]\n"
        "    prompts: [commit]\n"
        '    paths: ["."]\n',
    )
    generated = repo / name
    generated.write_text("<!--\ngenerated by farrier\n-->\n\n# Body\n", encoding="utf-8")
    assert main(["source", str(generated), "--library", str(root)]) == 0
    assert capsys.readouterr().out.strip().splitlines() == [
        str((root / "library/skills/stablemate/ostler/SKILL.md").resolve()),
        str((root / "library/prompts/stablemate/commit.md").resolve()),
    ]


def test_a_string_paths_is_rejected_rather_than_read_one_character_at_a_time(tmp_path):
    with pytest.raises(SystemExit) as exc:
        _render(tmp_path, "  - skill: ostler\n    paths: docs\n")
    assert "localInstructions.0.paths" in str(exc.value)


def test_an_entry_that_is_no_mapping_is_rejected(tmp_path):
    with pytest.raises(SystemExit) as exc:
        _render(tmp_path, "  - ostler\n")
    assert "localInstructions.0" in str(exc.value)


def test_text_is_written_after_the_library_sources_and_before_the_readme(tmp_path):
    root = _library(tmp_path)
    set_layers(root)
    repo = _repo(
        tmp_path,
        "  - skill: ostler\n"
        '    paths: ["."]\n'
        "    includeReadme: true\n"
        "    text: |\n"
        "      ## Map\n\n"
        "      - `api/`: the HTTP surface.\n",
    )
    (repo / "README.md").write_text("# Demo\n\nThe readme.\n", encoding="utf-8")
    from farrier.frontmatter import read_yaml
    from farrier.local_instructions import local_instructions

    config = read_yaml(repo / "agents.yml")
    body = render_expected(config, repo, local_instructions(config))[repo / "AGENTS.md"]
    assert body.index("Ostler rules.") < body.index("## Map") < body.index("The readme.")
    assert "- `api/`: the HTTP surface." in body


def test_text_only_mapping_needs_no_library_source(tmp_path):
    repo, outputs = _render(
        tmp_path,
        '  - paths: ["."]\n    includeReadme: false\n    text: "## Map\\n"\n',
    )
    assert outputs[repo / "AGENTS.md"].strip() == "## Map"


def test_non_string_text_is_rejected(tmp_path):
    with pytest.raises(SystemExit) as exc:
        _render(tmp_path, '  - skill: ostler\n    paths: ["."]\n    text: [a]\n')
    assert "localInstructions.0.text" in str(exc.value)


def test_drift_in_the_text_is_attributed_to_agents_yml(tmp_path):
    from farrier.drift import attribute

    repo, outputs = _render(
        tmp_path,
        "  - skill: ostler\n"
        '    paths: ["."]\n'
        "    includeReadme: false\n"
        '    text: "- `api/`: the HTTP surface.\\n"\n',
    )
    expected = outputs[repo / "AGENTS.md"]
    edited = expected.replace("the HTTP surface", "the HTTP and gRPC surface")
    assert attribute(expected, edited) == {"agents.yml"}


def test_source_resolves_the_text_to_the_repo_config(tmp_path, capsys):
    root = _library(tmp_path)
    repo = _repo(
        tmp_path,
        "  - skill: ostler\n"
        '    paths: ["."]\n'
        '    text: "## Map\\n"\n',
    )
    generated = repo / "AGENTS.md"
    generated.write_text("# Body\n", encoding="utf-8")
    assert main(["source", str(generated), "--library", str(root)]) == 0
    assert capsys.readouterr().out.strip().splitlines() == [
        str((root / "library/skills/stablemate/ostler/SKILL.md").resolve()),
        str(repo / "agents.yml"),
    ]


_REPO_HARNESS_NAMES = tuple(spec.name for spec in repo_harnesses())
_REPO_HARNESS_CASES: list[tuple[str, Mapping[str, bool | Mapping[str, str]]]] = [
    *((name, {name: True}) for name in _REPO_HARNESS_NAMES),
    ("all", dict.fromkeys(_REPO_HARNESS_NAMES, True)),
    ("claude-skills-from-codex", {"claude": {"skills_from": "codex"}, "codex": True}),
]


@pytest.mark.parametrize(
    "agents",
    [case[1] for case in _REPO_HARNESS_CASES],
    ids=[case[0] for case in _REPO_HARNESS_CASES],
)
def test_every_repo_harness_writes_only_agents_md_by_default(tmp_path, agents):
    repo, outputs = _render(
        tmp_path,
        '  - skill: ostler\n    paths: ["."]\n    includeReadme: false\n',
        agents=agents,
    )
    assert "Ostler rules." in outputs[repo / "AGENTS.md"]
    assert repo / "CLAUDE.md" not in outputs


@pytest.mark.parametrize("harness", _REPO_HARNESS_NAMES)
def test_every_repo_harness_copies_readme_into_agents_md_by_default(tmp_path, harness):
    _with_readme(tmp_path)
    repo, outputs = _render(
        tmp_path,
        '  - skill: ostler\n    paths: ["."]\n    includeReadme: true\n',
        agents={harness: True},
    )
    assert "Local readme." in outputs[repo / "AGENTS.md"]
    assert repo / "CLAUDE.md" not in outputs
