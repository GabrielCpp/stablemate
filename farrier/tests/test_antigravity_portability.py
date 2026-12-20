"""Portability contracts for Antigravity, Claude and Copilot: isolated MCP agents, HTTP servers, background tools and clone rendering."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from home_install import install, isolated_home


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return isolated_home(tmp_path, monkeypatch)


def _frontmatter(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    _, raw, body = text.split("---\n", 2)
    return yaml.safe_load(raw), body


def test_session_only_with_private_mcp_works_on_claude_copilot_and_antigravity(home: Path, tmp_path: Path) -> None:
    library = tmp_path / "lib"
    (library / "library/mcp").mkdir(parents=True)
    (library / "library/agents").mkdir(parents=True)
    (library / "packs").mkdir()
    (library / "library/mcp/ostler.yml").write_text(
        "command: ostler\nargs: [mcp]\neager_tools: [search]\n", encoding="utf-8"
    )
    (library / "library/agents/product-grill.md").write_text(
        "---\ndescription: Business grill.\nsession_only: true\nmcp: [ostler]\n---\n\nSearch only.\n",
        encoding="utf-8",
    )
    config = (
        '[profiles.claude]\ncli = "claude"\n'
        '[profiles.claude.delegates.product-grill]\nmodel = "sonnet"\n'
        '[profiles.copilot]\ncli = "copilot"\n'
        '[profiles.copilot.delegates.product-grill]\nmodel = "sonnet"\n'
        '[profiles.antigravity]\ncli = "antigravity"\n'
        '[profiles.antigravity.delegates.product-grill]\nmodel = "pro"\n'
        '[user_library.claude]\nagents = ["product-grill"]\n'
        '[user_library.copilot]\nagents = ["product-grill"]\n'
        '[user_library.antigravity]\nagents = ["product-grill"]\n'
    )
    assert install(home, library, config) == 0

    claude_head, _ = _frontmatter(home / ".claude/agents/product-grill.md")
    assert claude_head["tools"] == "mcp__ostler__*"
    assert claude_head["mcpServers"] == [{"ostler": {"type": "stdio", "command": "ostler", "args": ["mcp"], "env": {}}}]

    copilot_head, _ = _frontmatter(home / ".copilot/agents/product-grill.agent.md")
    assert copilot_head["tools"] == ["ostler/*"]
    assert copilot_head["mcp-servers"] == {"ostler": {"type": "local", "command": "ostler", "args": ["mcp"], "tools": ["*"]}}

    agy_head, _ = _frontmatter(home / ".gemini/config/agents/product-grill.md")
    assert agy_head["tools"] == ["send_message"]
    assert agy_head["excludeDefaultComponents"] is True
    assert agy_head["inheritCustomizations"] is False
    assert agy_head["inheritMcp"] is False
    assert agy_head["mcpServers"] == [
        {"name": "ostler", "command": "ostler", "args": ["mcp"], "tools": {"search": {"eager": True}}}
    ]


def test_antigravity_mcp_hints_http_server_flash_lite_and_clone_agent(home: Path, tmp_path: Path) -> None:
    library = tmp_path / "lib"
    (library / "library/mcp").mkdir(parents=True)
    (library / "library/agents").mkdir(parents=True)
    (library / "packs").mkdir()
    (library / "library/mcp/groom.yml").write_text(
        "command: groom\nargs: [channel]\neager_tools: [watch, await_update, reply]\n"
        "background_tools: [await_update]\ntimeout_seconds: -1\n",
        encoding="utf-8",
    )
    (library / "library/mcp/ld.yml").write_text(
        "type: http\nurl: https://mcp.launchdarkly.com/mcp\n", encoding="utf-8"
    )
    (library / "library/agents/lookup.md").write_text(
        "---\ndescription: Fast lookup.\nread_only: true\n---\n\nAnswer fast.\n", encoding="utf-8"
    )
    (library / "library/agents/e2e-ld.md").write_text(
        "---\ndescription: Flags.\nread_only: true\nmcp: [ld]\n---\n\nCheck flags.\n", encoding="utf-8"
    )
    (library / "library/agents/orchestrator.md").write_text(
        "---\ndescription: Coord.\nread_only: true\ndelegates: [lookup]\n---\n\nUse `{{ clone_agent }}`.\n",
        encoding="utf-8",
    )
    config = (
        '[profiles.claude]\ncli = "claude"\n'
        '[profiles.claude.delegates.orchestrator]\nmodel = "opus"\n'
        '[profiles.antigravity]\ncli = "antigravity"\n'
        '[profiles.antigravity.delegates.lookup]\nmodel = "flash_lite"\n'
        '[profiles.antigravity.delegates.e2e-ld]\nmodel = "flash"\n'
        '[profiles.antigravity.delegates.orchestrator]\nmodel = "inherit"\n'
        '[user_library.claude]\nagents = ["orchestrator"]\n'
        '[user_library.antigravity]\nmcp = ["groom"]\nagents = ["lookup", "e2e-ld", "orchestrator"]\n'
    )
    assert install(home, library, config) == 0

    mcp_cfg = json.loads((home / ".gemini/config/mcp_config.json").read_text(encoding="utf-8"))
    assert mcp_cfg["mcpServers"]["groom"] == {
        "command": "groom",
        "args": ["channel"],
        "tools": {
            "watch": {"eager": True},
            "await_update": {"eager": True, "background": "always"},
            "reply": {"eager": True},
        },
        "timeoutSeconds": -1,
    }

    lookup_head, _ = _frontmatter(home / ".gemini/config/agents/lookup.md")
    assert lookup_head["model"] == "flash_lite"

    ld_head, _ = _frontmatter(home / ".gemini/config/agents/e2e-ld.md")
    assert ld_head["mcpServers"] == [{"name": "ld", "serverUrl": "https://mcp.launchdarkly.com/mcp"}]
    assert "call_mcp_tool" not in ld_head["tools"]

    agy_orch_head, agy_orch_body = _frontmatter(home / ".gemini/config/agents/orchestrator.md")
    assert "manage_subagents" in agy_orch_head["tools"]
    assert "send_message" in agy_orch_head["tools"]
    assert agy_orch_head["tools"][-1] == "invoke_subagent"
    assert "`self`" in agy_orch_body

    _, claude_orch_body = _frontmatter(home / ".claude/agents/orchestrator.md")
    assert "`general-purpose`" in claude_orch_body


def test_declarative_capabilities_map_to_claude_tools_without_leaking_onto_other_harnesses(
    home: Path, tmp_path: Path,
) -> None:
    library = tmp_path / "lib"
    (library / "library/agents").mkdir(parents=True)
    (library / "packs").mkdir()
    (library / "library/agents/orchestrator.md").write_text(
        "---\ndescription: Coord.\nread_only: true\ndelegates: [worker]\ncapabilities: [skills, agent_controls]\n---\n\nLead.\n",
        encoding="utf-8",
    )
    config = (
        '[profiles.claude]\ncli = "claude"\n'
        '[profiles.claude.delegates.orchestrator]\nmodel = "opus"\n'
        '[profiles.antigravity]\ncli = "antigravity"\n'
        '[profiles.antigravity.delegates.orchestrator]\nmodel = "inherit"\n'
        '[user_library.claude]\nagents = ["orchestrator"]\n'
        '[user_library.antigravity]\nagents = ["orchestrator"]\n'
    )
    assert install(home, library, config) == 0
    claude_head, _ = _frontmatter(home / ".claude/agents/orchestrator.md")
    assert claude_head["tools"] == "Read, Grep, Glob, Bash, Agent(worker), Skill, SendMessage, ListAgents, TaskStop, ToolSearch"
    agy_head, _ = _frontmatter(home / ".gemini/config/agents/orchestrator.md")
    assert "Skill" not in agy_head["tools"]
    assert "invoke_subagent" in agy_head["tools"]
    assert "inheritCustomizations" not in agy_head


def test_antigravity_inherit_customizations_only_omitted_for_skills_or_delegates(
    home: Path, tmp_path: Path,
) -> None:
    library = tmp_path / "lib"
    (library / "library/agents").mkdir(parents=True)
    (library / "packs").mkdir()
    (library / "library/agents/plain.md").write_text(
        "---\ndescription: Plain.\nread_only: true\n---\n\nPlain.\n", encoding="utf-8"
    )
    (library / "library/agents/skilled.md").write_text(
        "---\ndescription: Skilled.\nread_only: true\ncapabilities: [skills]\n---\n\nSkilled.\n", encoding="utf-8"
    )
    (library / "library/agents/lead.md").write_text(
        "---\ndescription: Lead.\nread_only: true\ndelegates: [plain]\n---\n\nLead.\n", encoding="utf-8"
    )
    config = (
        '[profiles.antigravity]\ncli = "antigravity"\n'
        '[profiles.antigravity.delegates.plain]\nmodel = "flash"\n'
        '[profiles.antigravity.delegates.skilled]\nmodel = "pro"\n'
        '[profiles.antigravity.delegates.lead]\nmodel = "inherit"\n'
        '[user_library.antigravity]\nagents = ["plain", "skilled", "lead"]\n'
    )
    assert install(home, library, config) == 0
    plain_head, _ = _frontmatter(home / ".gemini/config/agents/plain.md")
    skilled_head, _ = _frontmatter(home / ".gemini/config/agents/skilled.md")
    lead_head, _ = _frontmatter(home / ".gemini/config/agents/lead.md")
    assert plain_head["inheritCustomizations"] is False
    assert "excludeDefaultComponents" not in plain_head
    assert "inheritCustomizations" not in skilled_head
    assert "inheritCustomizations" not in lead_head
