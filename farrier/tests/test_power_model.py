"""A skill names a power, and each home install writes the model that harness runs it on."""

from pathlib import Path

import pytest

from farrier.install import main
from home_install import agent_library, install, isolated_home

CONFIG = """config_version = 2

[user_library.claude]
skills = ["general/ask"]

[user_library.codex]
skills = ["general/ask"]

[user_library.copilot]
skills = ["general/ask"]

[profiles.claude]
cli = "claude"
powers.low = { model = "small-c", effort = "medium" }

[profiles.codex]
cli = "codex"
powers.low = { model = "small-x" }

[profiles.copilot]
cli = "copilot"
powers.low = { model = "small-p" }
"""


def library_asking_for(tmp_path: Path, power: str) -> Path:
    library = agent_library(tmp_path)
    skills = library / "library" / "skills" / "general"
    skills.mkdir(parents=True)
    (skills / "ask.md").write_text(
        f"---\nname: ask\ndescription: Ask.\n---\n\nUse {{{{ power_model('{power}') }}}}.\n",
        encoding="utf-8",
    )
    return library


def test_each_home_folder_names_the_models_of_its_own_harnesses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = isolated_home(tmp_path, monkeypatch)
    assert install(home, library_asking_for(tmp_path, "low"), CONFIG) == 0

    claude = (home / ".claude/skills/ask/SKILL.md").read_text(encoding="utf-8")
    shared = (home / ".agents/skills/ask/SKILL.md").read_text(encoding="utf-8")
    assert "Use `small-c` at `medium` effort." in claude
    assert "Use `small-x` in Codex, `small-p` in GitHub Copilot." in shared


def test_a_power_no_profile_maps_is_described_in_plain_words(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = isolated_home(tmp_path, monkeypatch)
    assert install(home, library_asking_for(tmp_path, "high"), CONFIG) == 0

    claude = (home / ".claude/skills/ask/SKILL.md").read_text(encoding="utf-8")
    assert "Use the strongest model available." in claude


def test_a_repo_install_writes_no_model_of_this_machine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = isolated_home(tmp_path, monkeypatch)
    library = library_asking_for(tmp_path, "low")
    (tmp_path / "config.toml").write_text(CONFIG, encoding="utf-8")
    repo = tmp_path / "acme"
    repo.mkdir()
    (repo / "agents.yml").write_text(
        "agents:\n  claude: true\nskills:\n  - general/ask\n", encoding="utf-8"
    )
    assert main(["install", "--repo", str(repo), "--home", str(home), "--library", str(library)]) == 0

    text = (repo / ".claude/skills/acme-ask/SKILL.md").read_text(encoding="utf-8")
    assert "Use the smallest model available." in text


def test_a_misspelled_power_stops_the_install(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = isolated_home(tmp_path, monkeypatch)
    with pytest.raises(SystemExit, match="hgih"):
        install(home, library_asking_for(tmp_path, "hgih"), CONFIG)
