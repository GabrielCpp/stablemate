"""Helper agents installed from one library record, on the model each harness's profile names."""

import tomllib
from pathlib import Path

import pytest
import yaml

from home_install import install, isolated_home

PROFILES = (
    '[profiles.claude]\ncli = "claude"\n\n'
    '[profiles.claude.delegates.lookup]\nmodel = "haiku-x"\n\n'
    '[profiles.claude.delegates.worker]\nmodel = "sonnet-x"\neffort = "medium"\n\n'
    '[profiles.codex]\ncli = "codex"\n\n'
    '[profiles.codex.delegates.lookup]\nmodel = "@luna"\neffort = "max"\n\n'
    '[profiles.codex.delegates.worker]\nmodel = "terra"\n\n'
)
BOTH = (
    '[user_library.claude]\nagents = ["lookup", "worker"]\n\n'
    '[user_library.codex]\nagents = ["lookup", "worker"]\n\n'
)


@pytest.fixture
def library(tmp_path: Path) -> Path:
    root = tmp_path / "agents"
    agents = root / "library" / "agents"
    agents.mkdir(parents=True)
    (root / "packs").mkdir()
    (agents / "lookup.md").write_text(
        '---\ndescription: "Read-only lookup: one narrow question."\nread_only: true\n---\n\n'
        "You answer one question.\n",
        encoding="utf-8",
    )
    (agents / "worker.md").write_text(
        "---\ndescription: Carries out a decided plan.\n---\n\nYou carry out a plan.\n",
        encoding="utf-8",
    )
    return root


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return isolated_home(tmp_path, monkeypatch)


def claude_head(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8").split("---\n")[1])


def test_one_record_lands_on_each_harness_with_its_own_model(home: Path, library: Path) -> None:
    assert install(home, library, PROFILES + BOTH) == 0
    assert claude_head(home / ".claude/agents/lookup.md")["model"] == "haiku-x"
    assert claude_head(home / ".claude/agents/worker.md")["effort"] == "medium"
    codex = tomllib.loads((home / ".codex/agents/lookup.toml").read_text(encoding="utf-8"))
    assert codex["name"] == "lookup"
    assert codex["description"] == "Read-only lookup: one narrow question."
    assert codex["model"] == "luna"
    assert codex["model_reasoning_effort"] == "high"
    assert tomllib.loads((home / ".codex/agents/worker.toml").read_text(encoding="utf-8"))["model"] == "terra"


def test_read_only_restricts_tools_on_claude_and_goes_in_the_prompt_on_codex(
    home: Path, library: Path
) -> None:
    assert install(home, library, PROFILES + BOTH) == 0
    assert claude_head(home / ".claude/agents/lookup.md")["tools"] == "Read, Grep, Glob, Bash"
    assert "Edit, Write" in claude_head(home / ".claude/agents/worker.md")["tools"]
    lookup = tomllib.loads((home / ".codex/agents/lookup.toml").read_text(encoding="utf-8"))
    worker = tomllib.loads((home / ".codex/agents/worker.toml").read_text(encoding="utf-8"))
    assert lookup["developer_instructions"].startswith("Read only.")
    assert lookup["developer_instructions"].rstrip().endswith("You answer one question.")
    assert "sandbox_mode" not in lookup
    assert worker["developer_instructions"] == "You carry out a plan.\n"


def test_a_role_with_no_model_stops_the_install_and_names_the_table(
    home: Path, library: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = '[profiles.codex]\ncli = "codex"\n\n[user_library.codex]\nagents = ["lookup"]\n'
    with pytest.raises(SystemExit, match=r"\[profiles\.codex\.delegates\.lookup\] names no model"):
        install(home, library, config)
    assert not (home / ".codex/agents").exists()


def test_an_unknown_agent_and_a_strange_record_key_stop_the_install(home: Path, library: Path) -> None:
    with pytest.raises(SystemExit, match="unknown agent 'ghost'. Available: lookup, worker"):
        install(home, library, PROFILES + '[user_library.claude]\nagents = ["ghost"]\n')
    (library / "library/agents/lookup.md").write_text(
        "---\ndescription: x\nmodel: haiku\n---\n\nprompt\n", encoding="utf-8"
    )
    with pytest.raises(SystemExit, match="unknown keys: model"):
        install(home, library, PROFILES + BOTH)


def test_a_hand_written_agent_stops_the_install_and_survives(home: Path, library: Path) -> None:
    mine = home / ".claude/agents/lookup.md"
    mine.parent.mkdir(parents=True)
    mine.write_text("---\nname: lookup\n---\n\nmine\n", encoding="utf-8")
    other = home / ".claude/agents/mine.md"
    other.write_text("---\nname: mine\n---\n\nkeep\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="will not overwrite"):
        install(home, library, PROFILES + BOTH)
    assert mine.read_text(encoding="utf-8").endswith("mine\n")
    mine.unlink()
    assert install(home, library, PROFILES + BOTH) == 0
    assert other.read_text(encoding="utf-8").endswith("keep\n")


def test_check_reports_drift_and_writes_nothing(
    home: Path, library: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert install(home, library, PROFILES + BOTH) == 0
    capsys.readouterr()
    assert install(home, library, PROFILES + BOTH, "--check") == 0
    changed = PROFILES.replace("@luna", "@sol") + BOTH
    before = (home / ".codex/agents/lookup.toml").read_text(encoding="utf-8")
    assert install(home, library, changed, "--check") == 1
    assert ".codex/agents/lookup.toml" in capsys.readouterr().out
    assert (home / ".codex/agents/lookup.toml").read_text(encoding="utf-8") == before


def test_a_dropped_agent_goes_away_and_a_pack_selects_one(home: Path, library: Path) -> None:
    assert install(home, library, PROFILES + BOTH) == 0
    (library / "packs/helpers.yml").write_text("agents: [lookup]\n", encoding="utf-8")
    config = PROFILES + '[user_library.codex]\npacks = ["helpers"]\n'
    assert install(home, library, config) == 0
    assert (home / ".codex/agents/lookup.toml").is_file()
    assert not (home / ".codex/agents/worker.toml").exists()
    assert not (home / ".claude/agents/lookup.md").exists()


def write_orchestrator(library: Path) -> None:
    (library / "library/agents/orchestrator.md").write_text(
        "---\ndescription: Plans and delegates.\nread_only: true\ndelegates: [lookup, worker]\n---\n\n"
        "You coordinate.\n",
        encoding="utf-8",
    )


def test_delegates_grant_the_agent_tool_for_only_those_agents_on_claude(
    home: Path, library: Path
) -> None:
    write_orchestrator(library)
    config = (
        PROFILES
        + '[profiles.claude.delegates.orchestrator]\nmodel = "opus-x"\n\n'
        + '[user_library.claude]\nagents = ["lookup", "worker", "orchestrator"]\n'
    )
    assert install(home, library, config) == 0
    head = claude_head(home / ".claude/agents/orchestrator.md")
    assert head["tools"] == "Read, Grep, Glob, Bash, Agent(lookup, worker)"
    assert head["model"] == "opus-x"
    assert "Agent" not in claude_head(home / ".claude/agents/worker.md")["tools"]


def test_a_delegating_agent_on_codex_stops_the_install(home: Path, library: Path) -> None:
    write_orchestrator(library)
    config = (
        PROFILES
        + '[profiles.codex.delegates.orchestrator]\nmodel = "terra"\n\n'
        + '[user_library.codex]\nagents = ["orchestrator"]\n'
    )
    with pytest.raises(SystemExit, match="delegates.*only for claude"):
        install(home, library, config)


def test_delegates_must_name_agents(home: Path, library: Path) -> None:
    (library / "library/agents/orchestrator.md").write_text(
        "---\ndescription: x\ndelegates: worker\n---\n\nprompt\n", encoding="utf-8"
    )
    config = (
        PROFILES
        + '[profiles.claude.delegates.orchestrator]\nmodel = "opus-x"\n\n'
        + '[user_library.claude]\nagents = ["orchestrator"]\n'
    )
    with pytest.raises(SystemExit, match="`delegates` must list agent names"):
        install(home, library, config)


def write_browser_agent(library: Path) -> None:
    servers = library / "library/mcp"
    servers.mkdir(parents=True)
    (servers / "playwright.yml").write_text(
        'command: npx\nargs: ["-y", "@playwright/mcp@latest"]\n', encoding="utf-8"
    )
    (library / "library/agents/browser.md").write_text(
        "---\ndescription: Drives a browser.\nread_only: true\nmcp: [playwright]\n---\n\n"
        "You drive a browser.\n",
        encoding="utf-8",
    )


BROWSER = PROFILES + '[profiles.claude.delegates.browser]\nmodel = "sonnet-x"\n\n'


def test_an_agent_server_connects_inside_that_agent_only_on_claude(home: Path, library: Path) -> None:
    write_browser_agent(library)
    config = BROWSER + '[user_library.claude]\nagents = ["browser", "worker"]\n'
    assert install(home, library, config) == 0
    head = claude_head(home / ".claude/agents/browser.md")
    assert head["mcpServers"] == [
        {"playwright": {"type": "stdio", "command": "npx", "args": ["-y", "@playwright/mcp@latest"], "env": {}}}
    ]
    assert head["tools"] == "Read, Grep, Glob, Bash, mcp__playwright__*"
    assert "mcpServers" not in claude_head(home / ".claude/agents/worker.md")
    assert not (home / ".claude.json").exists()


def test_an_agent_server_on_codex_stops_the_install(home: Path, library: Path) -> None:
    write_browser_agent(library)
    config = (
        BROWSER
        + '[profiles.codex.delegates.browser]\nmodel = "terra"\n\n'
        + '[user_library.codex]\nagents = ["browser"]\n'
    )
    with pytest.raises(SystemExit, match="`mcp`.*only for claude"):
        install(home, library, config)


def test_an_unknown_agent_server_stops_the_install(home: Path, library: Path) -> None:
    write_browser_agent(library)
    (library / "library/agents/browser.md").write_text(
        "---\ndescription: x\nmcp: [ghost]\n---\n\nprompt\n", encoding="utf-8"
    )
    config = BROWSER + '[user_library.claude]\nagents = ["browser"]\n'
    with pytest.raises(SystemExit, match="unknown MCP server 'ghost'"):
        install(home, library, config)


def write_session_tools(library: Path) -> None:
    (library / "library/agents/lookup.md").write_text(
        '---\ndescription: "Read-only lookup."\nread_only: true\nsession_mcp: [groom]\n---\n\n'
        "You answer one question.\n",
        encoding="utf-8",
    )


def test_session_mcp_grants_a_session_server_tools_without_owning_the_server(
    home: Path, library: Path
) -> None:
    write_session_tools(library)
    assert install(home, library, PROFILES + BOTH) == 0
    head = claude_head(home / ".claude/agents/lookup.md")
    assert head["tools"] == "Read, Grep, Glob, Bash, mcp__groom__*"
    assert "mcpServers" not in head
    assert not (home / ".claude.json").exists()


def test_session_mcp_leaves_codex_agents_as_they_were(home: Path, library: Path) -> None:
    write_session_tools(library)
    assert install(home, library, PROFILES + BOTH) == 0
    codex = tomllib.loads((home / ".codex/agents/lookup.toml").read_text(encoding="utf-8"))
    assert "groom" not in str(codex)


def test_session_mcp_must_name_servers(home: Path, library: Path) -> None:
    (library / "library/agents/lookup.md").write_text(
        "---\ndescription: x\nsession_mcp: groom\n---\n\nprompt\n", encoding="utf-8"
    )
    with pytest.raises(SystemExit, match="`session_mcp` must list MCP server names"):
        install(home, library, PROFILES + BOTH)


def write_orchestrator_tools(library: Path) -> None:
    (library / "library/agents/lookup.md").write_text(
        '---\ndescription: "Read-only lookup."\nread_only: true\nsession_mcp: [groom]\n'
        "session_tools: [SendMessage, ListAgents]\n---\n\nYou answer one question.\n",
        encoding="utf-8",
    )


def test_session_tools_grant_built_in_tools_on_claude(home: Path, library: Path) -> None:
    write_orchestrator_tools(library)
    assert install(home, library, PROFILES + BOTH) == 0
    head = claude_head(home / ".claude/agents/lookup.md")
    assert head["tools"] == "Read, Grep, Glob, Bash, mcp__groom__*, SendMessage, ListAgents"


def test_session_tools_leave_codex_agents_as_they_were(home: Path, library: Path) -> None:
    write_orchestrator_tools(library)
    assert install(home, library, PROFILES + BOTH) == 0
    codex = tomllib.loads((home / ".codex/agents/lookup.toml").read_text(encoding="utf-8"))
    assert "SendMessage" not in str(codex)


def test_session_tools_must_name_tools(home: Path, library: Path) -> None:
    (library / "library/agents/lookup.md").write_text(
        "---\ndescription: x\nsession_tools: SendMessage\n---\n\nprompt\n", encoding="utf-8"
    )
    with pytest.raises(SystemExit, match="`session_tools` must list tool names"):
        install(home, library, PROFILES + BOTH)


def write_session_only(library: Path, extra: str = "session_tools: [mcp__groom__search]\n") -> None:
    (library / "library/agents/lookup.md").write_text(
        f"---\ndescription: x\nread_only: true\nsession_only: true\n{extra}---\n\nYou search.\n",
        encoding="utf-8",
    )


def test_session_only_leaves_a_claude_agent_only_its_session_tools(home: Path, library: Path) -> None:
    write_session_only(library)
    assert install(home, library, PROFILES + '[user_library.claude]\nagents = ["lookup"]\n') == 0
    assert claude_head(home / ".claude/agents/lookup.md")["tools"] == "mcp__groom__search"


def test_session_only_leaves_a_copilot_agent_only_its_session_server(home: Path, library: Path) -> None:
    write_session_only(library, "session_mcp: [groom]\n")
    config = (
        '[profiles.copilot]\ncli = "copilot"\n\n'
        '[profiles.copilot.delegates.lookup]\nmodel = "claude-haiku-5.5"\n\n'
        '[user_library.copilot]\nagents = ["lookup"]\n'
    )
    assert install(home, library, config) == 0
    assert claude_head(home / ".copilot/agents/lookup.agent.md")["tools"] == ["groom/*"]


def test_session_only_leaves_an_antigravity_agent_no_file_tool(home: Path, library: Path) -> None:
    write_session_only(library, "session_mcp: [groom]\n")
    config = (
        '[profiles.antigravity]\ncli = "antigravity"\n\n'
        '[profiles.antigravity.delegates.lookup]\nmodel = "flash"\n\n'
        '[user_library.antigravity]\nagents = ["lookup"]\n'
    )
    assert install(home, library, config) == 0
    head = claude_head(home / ".gemini/config/agents/lookup.md")
    assert head["tools"] == ["send_message", "call_mcp_tool"]
    assert head["excludeDefaultComponents"] is True
    assert head["inheritCustomizations"] is False
    assert head["inheritMcp"] is True


def test_session_only_stops_a_codex_install(home: Path, library: Path) -> None:
    write_session_only(library)
    with pytest.raises(SystemExit, match="`session_only`.*not codex"):
        install(home, library, PROFILES + BOTH)


def test_session_only_needs_a_tool(home: Path, library: Path) -> None:
    write_session_only(library, "")
    with pytest.raises(SystemExit, match="`session_only` and names no tool"):
        install(home, library, PROFILES + BOTH)


def test_session_only_must_be_a_boolean(home: Path, library: Path) -> None:
    (library / "library/agents/lookup.md").write_text(
        "---\ndescription: x\nsession_only: yes please\nsession_tools: [x]\n---\n\nprompt\n", encoding="utf-8"
    )
    with pytest.raises(SystemExit, match="`session_only` must be true or false"):
        install(home, library, PROFILES + BOTH)
