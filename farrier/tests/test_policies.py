"""Policies: library text that only ever lands in a generated AGENTS.md."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from farrier._vendor.stablemate_core import discovery
from farrier.frontmatter import read_yaml
from farrier.local_instructions import local_instructions, mapping_policy_names
from farrier._vendor.stablemate_core.schema import HomeConfig
from farrier.install import main, render_expected, set_layers
from farrier.outputs import check_sources, commit_checks

POLICY = (
    "---\nname: house-rules\ndescription: This repo's standing rules.\n---\n\n"
    "# House rules\n\nCommit as you go.\n"
)


def _library(tmp_path: Path, policies: dict[str, str] | None = None) -> Path:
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
    for rel, text in (policies or {"stablemate/house-rules": POLICY}).items():
        path = root / "library" / "policies" / f"{rel}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    (root / "packs").mkdir()
    return root


def _repo(tmp_path: Path, mapping: str) -> Path:
    repo = tmp_path / "demo"
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "agents.yml").write_text(
        "agents:\n  claude: true\n  codex: false\n"
        "skills:\n  - stablemate/ostler\n"
        "prompts:\n  - stablemate/commit\n"
        "localInstructions:\n" + mapping,
        encoding="utf-8",
    )
    return repo


def _render(
    tmp_path: Path, mapping: str, policies: dict[str, str] | None = None
) -> tuple[Path, dict[Path, str]]:
    root = _library(tmp_path, policies)
    set_layers(root)
    repo = _repo(tmp_path, mapping)
    config = read_yaml(repo / "agents.yml")
    return repo, render_expected(config, repo, local_instructions(config))


FULL_MAPPING = (
    "  - policies: [house-rules]\n"
    "    skills: [ostler]\n"
    "    prompts: [commit]\n"
    '    paths: ["."]\n'
    "    includeReadme: false\n"
)


def test_policy_body_is_aggregated_before_skills_and_prompts(tmp_path):
    repo, outputs = _render(tmp_path, FULL_MAPPING)
    body = outputs[repo / "AGENTS.md"]
    assert body.index("Commit as you go.") < body.index("Ostler rules.")
    assert body.index("Ostler rules.") < body.index("Push as you go.")


def test_policy_front_matter_never_reaches_the_generated_file(tmp_path):
    repo, outputs = _render(tmp_path, FULL_MAPPING)
    assert "This repo's standing rules." not in outputs[repo / "AGENTS.md"]


def test_a_policy_is_installed_nowhere(tmp_path):
    """The invariant."""
    repo, outputs = _render(tmp_path, FULL_MAPPING)
    generated = {path for path in outputs if path.name not in ("AGENTS.md", "CLAUDE.md")}
    assert not [path for path in generated if "house-rules" in path.as_posix()]
    assert not [
        path for path in generated if "Commit as you go." in str(outputs[path])
    ]


def test_a_policy_is_named_by_bare_basename_with_no_prefix(tmp_path):
    with pytest.raises(SystemExit) as exc:
        _render(
            tmp_path,
            '  - policies: [demo-house-rules]\n    paths: ["."]\n'
            "    includeReadme: false\n",
        )
    assert "Unknown policy reference: demo-house-rules" in str(exc.value)


def test_the_namespaced_id_also_resolves(tmp_path):
    repo, outputs = _render(
        tmp_path,
        '  - policies: [stablemate/house-rules]\n    paths: ["."]\n'
        "    includeReadme: false\n",
    )
    assert "Commit as you go." in outputs[repo / "AGENTS.md"]


def test_unknown_policy_names_the_ones_that_exist(tmp_path):
    with pytest.raises(SystemExit) as exc:
        _render(
            tmp_path,
            '  - policies: [house-roles]\n    paths: ["."]\n    includeReadme: false\n',
        )
    message = str(exc.value)
    assert "Unknown policy reference: house-roles" in message
    assert "house-rules" in message


def test_one_basename_in_two_folders_is_a_duplicate(tmp_path):
    with pytest.raises(SystemExit) as exc:
        _render(
            tmp_path,
            '  - policies: [house-rules]\n    paths: ["."]\n    includeReadme: false\n',
            policies={"stablemate/house-rules": POLICY, "acme/house-rules": POLICY},
        )
    message = str(exc.value)
    assert "share the name 'house-rules'" in message
    assert "acme/house-rules.md" in message
    assert "stablemate/house-rules.md" in message


def test_singular_policy_key_works_like_the_plural(tmp_path):
    repo, outputs = _render(
        tmp_path,
        '  - policy: house-rules\n    paths: ["."]\n    includeReadme: false\n',
    )
    assert "Commit as you go." in outputs[repo / "AGENTS.md"]


def test_policy_only_mapping_is_a_complete_mapping(tmp_path):
    repo, outputs = _render(
        tmp_path,
        '  - policies: [house-rules]\n    paths: ["."]\n    includeReadme: false\n',
    )
    assert "Commit as you go." in outputs[repo / "AGENTS.md"]
    assert "Ostler rules." not in outputs[repo / "AGENTS.md"]


def test_a_mapping_selecting_nothing_still_names_policies(tmp_path):
    with pytest.raises(SystemExit) as exc:
        _render(tmp_path, '  - paths: ["."]\n')
    assert "`policy`/`policies`" in str(exc.value)


def test_policy_bodies_render_templates(tmp_path):
    repo, outputs = _render(
        tmp_path,
        '  - policies: [house-rules]\n    paths: ["."]\n    includeReadme: false\n',
        policies={
            "stablemate/house-rules": "---\nname: house-rules\ndescription: x\n---\n\n"
            "Rules for {{ repo.name }}.\n"
        },
    )
    assert "Rules for demo." in outputs[repo / "AGENTS.md"]


def test_an_overlay_policy_shadows_the_base_one(tmp_path, monkeypatch):
    base = _library(tmp_path / "base")
    overlay = tmp_path / "overlay"
    shadow = overlay / "library" / "policies" / "stablemate" / "house-rules.md"
    shadow.parent.mkdir(parents=True)
    shadow.write_text(
        "---\nname: house-rules\ndescription: x\n---\n\nOverlay rules.\n",
        encoding="utf-8",
    )
    monkeypatch.setenv(discovery.BASE_DIR_ENV, str(base))
    set_layers(overlay)
    repo = _repo(
        tmp_path,
        '  - policies: [house-rules]\n    paths: ["."]\n    includeReadme: false\n',
    )
    config = read_yaml(repo / "agents.yml")
    outputs = render_expected(config, repo, local_instructions(config))
    assert "Overlay rules." in outputs[repo / "AGENTS.md"]
    assert "Commit as you go." not in outputs[repo / "AGENTS.md"]


@pytest.mark.parametrize("name", ["AGENTS.md", "CLAUDE.md"])
def test_source_resolves_a_generated_file_back_to_its_policy(tmp_path, capsys, name):
    root = _library(tmp_path)
    repo = _repo(
        tmp_path,
        "  - policies: [house-rules]\n"
        "    skills: [ostler]\n"
        '    paths: ["."]\n',
    )
    generated = repo / name
    generated.write_text("<!--\ngenerated by farrier\n-->\n\n# Body\n", encoding="utf-8")
    assert main(["source", str(generated), "--library", str(root)]) == 0
    assert capsys.readouterr().out.strip().splitlines() == [
        str((root / "library/policies/stablemate/house-rules.md").resolve()),
        str((root / "library/skills/stablemate/ostler/SKILL.md").resolve()),
    ]


def test_mapping_policy_names_reads_both_spellings():
    assert mapping_policy_names({"policies": ["a", "b"]}) == ["a", "b"]
    assert mapping_policy_names({"policy": "a"}) == ["a"]
    assert mapping_policy_names({"skills": ["a"]}) == []


CHECKED_POLICY = (
    "---\nname: guarded\ndescription: A policy with a commit check.\n"
    "commit_checks:\n  - run: scripts/check.py\n    budget: 2\n---\n\n"
    "# Guarded\n\nRun the check.\n"
)


def _folder_policy(tmp_path: Path) -> Path:
    root = _library(tmp_path)
    folder = root / "library" / "policies" / "git" / "guarded"
    (folder / "scripts").mkdir(parents=True)
    (folder / "POLICY.md").write_text(CHECKED_POLICY, encoding="utf-8")
    (folder / "scripts" / "check.py").write_text("print('ok')\n", encoding="utf-8")
    return root


GUARDED_MAPPING = '  - policies: [guarded]\n    paths: ["."]\n    includeReadme: false\n'


def test_a_folder_policy_lands_without_its_front_matter_and_installs_its_scripts(tmp_path):
    set_layers(_folder_policy(tmp_path))
    repo = _repo(tmp_path, GUARDED_MAPPING)
    config = read_yaml(repo / "agents.yml")

    outputs = render_expected(config, repo, local_instructions(config))

    body = outputs[repo / "AGENTS.md"]
    assert "Run the check." in body
    assert "commit_checks" not in body
    assert not [path for path in outputs if ".agents/policies" in path.as_posix()]


def test_a_policy_commit_check_runs_from_its_library_folder(tmp_path):
    root = _folder_policy(tmp_path)
    repo = _repo(tmp_path, GUARDED_MAPPING)
    assert main(["--repo", str(repo), "--library", str(root)]) == 0
    set_layers(root)
    config = read_yaml(repo / "agents.yml")

    listed = commit_checks(check_sources(repo, config, HomeConfig(), tmp_path / "home", ""))

    source = root / "library/policies/git/guarded/scripts/check.py"
    assert [(c.owner, c.command, c.budget) for c in listed] == [
        ("guarded", f"python3 {source}", 2.0)
    ]
    assert not (repo / ".agents/policies").exists()


def test_a_policy_message_hook_lands_in_the_commit_msg_runner(tmp_path):
    root = _library(tmp_path)
    folder = root / "library" / "policies" / "git" / "worded"
    (folder / "scripts").mkdir(parents=True)
    (folder / "POLICY.md").write_text(
        "---\nname: worded\ndescription: x\n"
        "hooks:\n  - stage: commit-msg\n    run: scripts/msg.py\n---\n\nWord it.\n",
        encoding="utf-8",
    )
    (folder / "scripts" / "msg.py").write_text("print('ok')\n", encoding="utf-8")
    set_layers(root)
    repo = _repo(tmp_path, '  - policies: [worded]\n    paths: ["."]\n    includeReadme: false\n')
    with (repo / "agents.yml").open("a", encoding="utf-8") as handle:
        handle.write("hooks:\n  manager: githooks\n")
    config = read_yaml(repo / "agents.yml")

    outputs = render_expected(config, repo, local_instructions(config))

    message = str(outputs[repo / ".agents/hooks/commit-msg"])
    assert "farrier policies path worded" in message
    assert 'gate="$dir/scripts/msg.py"' in message
    assert ".agents/policies" not in message
    assert "worded" not in str(outputs[repo / ".agents/hooks/pre-commit"])


def _farrier_shim(tmp_path: Path) -> Path:
    import sys

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    shim = bin_dir / "farrier"
    shim.write_text(
        "#!/bin/sh\n"
        f'exec {sys.executable} -c "import sys; from farrier.cli import main; '
        'sys.exit(main(sys.argv[1:]))" "$@"\n',
        encoding="utf-8",
    )
    shim.chmod(0o755)
    return bin_dir


def _worded_library(tmp_path: Path, exit_code: int) -> Path:
    root = _library(tmp_path)
    folder = root / "library" / "policies" / "git" / "worded"
    (folder / "scripts").mkdir(parents=True)
    (folder / "POLICY.md").write_text(
        "---\nname: worded\ndescription: x\n"
        "hooks:\n  - stage: commit-msg\n    run: scripts/msg.py\n---\n\nWord it.\n",
        encoding="utf-8",
    )
    (folder / "scripts" / "msg.py").write_text(
        f"import sys\nprint('ran', sys.argv[1])\nsys.exit({exit_code})\n",
        encoding="utf-8",
    )
    return root


@pytest.mark.parametrize("exit_code", [0, 3])
def test_the_runner_runs_a_policy_hook_from_the_library_through_farrier(
    tmp_path, monkeypatch, exit_code
):
    import subprocess

    root = _worded_library(tmp_path, exit_code)
    repo = _repo(tmp_path, '  - policies: [worded]\n    paths: ["."]\n    includeReadme: false\n')
    with (repo / "agents.yml").open("a", encoding="utf-8") as handle:
        handle.write("hooks:\n  manager: githooks\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    assert main(["--repo", str(repo), "--library", str(root)]) == 0
    monkeypatch.setenv("PATH", f"{_farrier_shim(tmp_path)}:{os.environ['PATH']}")
    monkeypatch.setenv("FARRIER_LIBRARY_DIR", str(root))

    done = subprocess.run(
        [str(repo / ".agents/hooks/commit-msg"), "MSGFILE"],
        cwd=repo,
        capture_output=True,
        text=True,
    )

    assert "ran MSGFILE" in done.stdout
    assert done.returncode == exit_code
    assert not (repo / ".agents/policies").exists()


def test_the_runner_skips_a_policy_hook_when_farrier_is_not_on_path(tmp_path, monkeypatch):
    import subprocess

    root = _worded_library(tmp_path, 3)
    repo = _repo(tmp_path, '  - policies: [worded]\n    paths: ["."]\n    includeReadme: false\n')
    with (repo / "agents.yml").open("a", encoding="utf-8") as handle:
        handle.write("hooks:\n  manager: githooks\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    assert main(["--repo", str(repo), "--library", str(root)]) == 0
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", f"{empty}:/usr/bin:/bin")

    done = subprocess.run(
        [str(repo / ".agents/hooks/commit-msg"), "MSGFILE"], cwd=repo, capture_output=True, text=True
    )

    assert done.returncode == 0
    assert "ran" not in done.stdout


def test_policies_path_prints_the_library_folder_and_nothing_for_an_unknown_name(
    tmp_path, monkeypatch, capsys
):
    root = _worded_library(tmp_path, 0)
    monkeypatch.setenv("FARRIER_LIBRARY_DIR", str(root))

    assert main(["policies", "path", "worded"]) == 0
    assert capsys.readouterr().out.strip() == str(root / "library/policies/git/worded")

    assert main(["policies", "path", "nope"]) == 0
    assert capsys.readouterr().out == ""
