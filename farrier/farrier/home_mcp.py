"""MCP servers the library declares, and how each harness spells one in its home config."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from farrier._vendor.stablemate_core.schema import Selection
from farrier.layers import available_names, find_in_layers, searched_layers
from farrier.sources import load_pack, read_yaml

SERVER_KEYS = {
    "command",
    "args",
    "env",
    "type",
    "url",
    "eager_tools",
    "background_tools",
    "timeout_seconds",
}
OPENCODE_CONFIG = ".config/opencode/opencode.json"


@dataclass(frozen=True)
class ToolServer:
    """One MCP server as the library declares it, in no harness's spelling."""

    name: str
    command: str = ""
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    url: str = ""
    eager_tools: tuple[str, ...] = ()
    background_tools: tuple[str, ...] = ()
    timeout_seconds: int | None = None


def claude_server(server: ToolServer) -> dict[str, Any]:
    if server.url:
        return {"type": "http", "url": server.url}
    return {
        "type": "stdio",
        "command": server.command,
        "args": server.args,
        "env": server.env,
    }


def codex_server(server: ToolServer) -> dict[str, Any]:
    if server.url:
        return {"url": server.url}
    spelled: dict[str, Any] = {"command": server.command, "args": server.args}
    if server.env:
        spelled["env"] = server.env
    return spelled


def antigravity_server(server: ToolServer) -> dict[str, Any]:
    if server.url:
        spelled: dict[str, Any] = {"serverUrl": server.url}
    else:
        spelled = {"command": server.command, "args": server.args}
        if server.env:
            spelled["env"] = server.env
    tools_map: dict[str, dict[str, Any]] = {}
    for tool in server.eager_tools:
        tools_map.setdefault(tool, {})["eager"] = True
    for tool in server.background_tools:
        tools_map.setdefault(tool, {})["background"] = "always"
    if tools_map:
        spelled["tools"] = tools_map
    if server.timeout_seconds is not None:
        spelled["timeoutSeconds"] = server.timeout_seconds
    return spelled


def copilot_server(server: ToolServer) -> dict[str, Any]:
    if server.url:
        return {"type": "http", "url": server.url, "tools": ["*"]}
    spelled: dict[str, Any] = {
        "type": "local",
        "command": server.command,
        "args": server.args,
    }
    if server.env:
        spelled["env"] = server.env
    spelled["tools"] = ["*"]
    return spelled


def opencode_server(server: ToolServer) -> dict[str, Any]:
    if server.url:
        return {"type": "remote", "url": server.url}
    spelled: dict[str, Any] = {
        "type": "local",
        "command": [server.command, *server.args],
    }
    if server.env:
        spelled["environment"] = server.env
    return spelled


@dataclass(frozen=True)
class McpDialect:
    """Where one harness reads its home MCP servers, and how it spells one."""

    rel: str
    container: str
    spell: Callable[[ToolServer], dict[str, Any]]


MCP_DIALECTS = {
    "claude": McpDialect(".claude.json", "mcpServers", claude_server),
    "codex": McpDialect(".codex/config.toml", "mcp_servers", codex_server),
    "copilot": McpDialect(".copilot/mcp-config.json", "mcpServers", copilot_server),
    "opencode": McpDialect(OPENCODE_CONFIG, "mcp", opencode_server),
    "antigravity": McpDialect(
        ".gemini/config/mcp_config.json", "mcpServers", antigravity_server
    ),
    "pi": McpDialect(".pi/agent/mcp.json", "mcpServers", claude_server),
}


def _string_list(data: dict[str, Any], key: str, path: Any) -> tuple[str, ...]:
    raw = data.get(key)
    if raw is None:
        return ()
    if not isinstance(raw, list) or not all(isinstance(each, str) and each for each in raw):
        raise SystemExit(f"error: {path} `{key}` must list tool names.")
    return tuple(raw)


def load_tool_server(name: str) -> ToolServer:
    """The server record ``library/mcp/<name>.yml`` from the highest layer holding it."""
    hit = find_in_layers("library", "mcp", f"{name}.yml")
    if hit is None:
        available = (
            ", ".join(available_names("library", "mcp", suffix=".yml")) or "none"
        )
        raise SystemExit(
            f"error: unknown MCP server {name!r}. Available: {available}.\n"
            f"Searched these library layers:\n{searched_layers()}"
        )
    _layer, path = hit
    data = read_yaml(path)
    unknown = sorted(set(data) - SERVER_KEYS)
    if unknown:
        raise SystemExit(f"error: {path} has unknown keys: {', '.join(unknown)}.")
    eager_tools = _string_list(data, "eager_tools", path)
    background_tools = _string_list(data, "background_tools", path)
    raw_timeout = data.get("timeout_seconds")
    if raw_timeout is not None and (isinstance(raw_timeout, bool) or not isinstance(raw_timeout, int)):
        raise SystemExit(f"error: {path} `timeout_seconds` must be an integer.")
    command = data.get("command")
    url = data.get("url")
    if command and url:
        raise SystemExit(f"error: {path} sets both `command` and `url`.")
    if url:
        if not isinstance(url, str) or data.get("type", "http") != "http":
            raise SystemExit(f"error: {path} needs a string `url` and `type: http`.")
        if data.get("args") or data.get("env"):
            raise SystemExit(f"error: {path} sets `args` or `env` on a `url` server.")
        return ToolServer(
            name,
            url=url,
            eager_tools=eager_tools,
            background_tools=background_tools,
            timeout_seconds=raw_timeout,
        )
    if data.get("type") is not None:
        raise SystemExit(f"error: {path} sets `type` without a `url`.")
    if not isinstance(command, str) or not command:
        raise SystemExit(f"error: {path} needs a `command` or a `url`.")
    return ToolServer(
        name,
        command,
        [str(arg) for arg in data.get("args") or []],
        {str(key): str(value) for key, value in (data.get("env") or {}).items()},
        eager_tools=eager_tools,
        background_tools=background_tools,
        timeout_seconds=raw_timeout,
    )


def tool_server_names(table: Selection) -> set[str]:
    """The servers one harness table selects, directly or through its packs."""
    names = set(table.mcp)
    for pack in table.packs:
        names.update(load_pack(str(pack))["mcp"])
    return names
