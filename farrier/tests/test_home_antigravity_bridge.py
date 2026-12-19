"""Antigravity bridge normalization for multi-edits, append writes, daemons, MCP calls, rewrites, and stop aborts."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from _guard_bridge_support import add_guard
from home_install import install
from test_home_antigravity import GUARD, call, hooks, tool_call


def test_multi_edit_file_and_multi_replace_reach_the_guard_as_multi_edit(
    home: Path, library: Path
) -> None:
    seen = home.parent / "seen.json"
    add_guard(library, "stub", f"cat > {seen}\n")
    assert install(home, library, GUARD) == 0

    edit_args = {
        "Path": "/p/a.py",
        "Edits": [
            {"Target": "one", "Replacement": "two"},
            {"Target": "three", "Replacement": "four"},
        ],
    }
    assert call(home, "PreToolUse", tool_call("edit_file", edit_args)) is None
    payload = json.loads(seen.read_text(encoding="utf-8"))
    assert payload["tool_name"] == "MultiEdit"
    assert payload["tool_input"] == {
        "file_path": "/p/a.py",
        "edits": [
            {"old_string": "one", "new_string": "two"},
            {"old_string": "three", "new_string": "four"},
        ],
    }

    chunks_args = {
        "TargetFile": "/p/b.py",
        "ReplacementChunks": [
            {"TargetContent": "a", "ReplacementContent": "b"},
            {"TargetContent": "c", "ReplacementContent": "d"},
        ],
    }
    assert call(home, "PreToolUse", tool_call("multi_replace_file_content", chunks_args)) is None
    payload = json.loads(seen.read_text(encoding="utf-8"))
    assert payload["tool_name"] == "MultiEdit"
    assert len(payload["tool_input"]["edits"]) == 2


def test_single_edit_list_and_append_write_reach_the_guard_as_edit(
    home: Path, library: Path
) -> None:
    seen = home.parent / "seen.json"
    add_guard(library, "stub", f"cat > {seen}\n")
    assert install(home, library, GUARD) == 0

    single = {"Path": "/p/a.py", "Edits": [{"Target": "x", "Replacement": "y"}]}
    assert call(home, "PreToolUse", tool_call("edit_file", single)) is None
    payload = json.loads(seen.read_text(encoding="utf-8"))
    assert payload["tool_name"] == "Edit"
    assert payload["tool_input"] == {"file_path": "/p/a.py", "old_string": "x", "new_string": "y"}

    append = {"Path": "/p/a.py", "Content": "more\n", "Append": True}
    assert call(home, "PreToolUse", tool_call("write_file", append)) is None
    payload = json.loads(seen.read_text(encoding="utf-8"))
    assert payload["tool_name"] == "Edit"
    assert payload["tool_input"] == {"file_path": "/p/a.py", "old_string": "", "new_string": "more\n"}


def test_daemon_run_command_marks_run_in_background(home: Path, library: Path) -> None:
    seen = home.parent / "seen.json"
    add_guard(library, "stub", f"cat > {seen}\n")
    assert install(home, library, GUARD) == 0

    args = {"CommandLine": "npm run dev", "IsDaemon": True}
    assert call(home, "PreToolUse", tool_call("run_command", args)) is None
    assert json.loads(seen.read_text(encoding="utf-8"))["tool_input"] == {
        "command": "npm run dev",
        "run_in_background": True,
    }


@pytest.mark.parametrize(
    ("script", "expected"),
    [
        pytest.param(
            'cat >/dev/null; printf \'{"hookSpecificOutput":{"hookEventName":"PreToolUse",'
            '"permissionDecision":"allow","updatedInput":{"command":"checked && git commit"}}}\'\n',
            {"decision": "allow", "overwrite": {"CommandLine": "checked && git commit"}},
            id="allow-rewrites-command",
        ),
        pytest.param(
            'cat >/dev/null; printf \'{"hookSpecificOutput":{"hookEventName":"PreToolUse",'
            '"updatedInput":{"command":"rewritten"}}}\'\n',
            None,
            id="unapproved-rewrite-ignored",
        ),
    ],
)
def test_allow_with_updated_command_becomes_overwrite_and_unapproved_rewrite_does_not(
    home: Path, library: Path, script: str, expected: dict | None
) -> None:
    add_guard(library, "stub", script)
    assert install(home, library, GUARD) == 0
    assert call(home, "PreToolUse", tool_call("run_command", {"CommandLine": "git commit"})) == expected


def test_mcp_guard_matches_call_mcp_tool_and_normalizes_name_and_arguments(
    home: Path, library: Path
) -> None:
    seen = home.parent / "seen.json"
    add_guard(library, "stub", f"cat > {seen}\n", "watches: [mcp]\n")
    assert install(home, library, GUARD) == 0
    (group,) = hooks(home)["PreToolUse"]
    assert group["matcher"] == "call_mcp_tool|mcp_.*"

    mcp_call = tool_call(
        "call_mcp_tool",
        {
            "ServerName": "launchdarkly",
            "ToolName": "toggle-flag",
            "Arguments": {"environmentKey": "production"},
        },
    )
    assert call(home, "PreToolUse", mcp_call) is None
    payload = json.loads(seen.read_text(encoding="utf-8"))
    assert payload["tool_name"] == "mcp__launchdarkly__toggle-flag"
    assert payload["tool_input"] == {"environmentKey": "production"}

    eager_call = tool_call("mcp_ostler_search", {"q": "billing"})
    assert call(home, "PreToolUse", eager_call) is None
    eager_payload = json.loads(seen.read_text(encoding="utf-8"))
    assert eager_payload["tool_name"] == "mcp__ostler__search"
    assert eager_payload["tool_input"] == {"q": "billing"}


@pytest.mark.parametrize("termination", ["USER_CANCELED", "ERROR", "MAX_INVOCATIONS"])
def test_non_normal_stop_termination_marks_stop_hook_active(
    home: Path, library: Path, termination: str
) -> None:
    seen = home.parent / "seen.json"
    add_guard(library, "stub", f"cat > {seen}\n", "when: done\n")
    assert install(home, library, GUARD) == 0
    stop = {
        "conversationId": "s-abort",
        "cwd": "/project",
        "continuationActive": False,
        "terminationReason": termination,
        "fullyIdle": False,
    }
    assert call(home, "Stop", stop) is None
    payload = json.loads(seen.read_text(encoding="utf-8"))
    assert payload["stop_hook_active"] is True
    assert payload["aborted"] is True
    assert payload["fully_idle"] is False


def test_normal_stop_forwards_aborted_false_and_fully_idle(
    home: Path, library: Path
) -> None:
    seen = home.parent / "seen.json"
    add_guard(library, "stub", f"cat > {seen}\n", "when: done\n")
    assert install(home, library, GUARD) == 0
    stop = {
        "conversationId": "s-ok",
        "cwd": "/project",
        "continuationActive": False,
        "terminationReason": "NO_TOOL_CALL",
        "fullyIdle": True,
    }
    assert call(home, "Stop", stop) is None
    payload = json.loads(seen.read_text(encoding="utf-8"))
    assert payload["aborted"] is False
    assert payload["fully_idle"] is True


def test_an_invoke_guard_registers_on_pre_invocation_and_injects_messages(
    home: Path, library: Path
) -> None:
    seen = home.parent / "seen.json"
    script = f'cat > {seen}; printf \'{{"systemMessage":"heads up"}}\'\n'
    add_guard(library, "stub", script, "when: invoke\n")
    assert install(home, library, GUARD) == 0
    (entry,) = hooks(home)["PreInvocation"]
    assert "matcher" not in entry
    invoke_payload = {
        "conversationId": "s-inv",
        "cwd": "/project",
        "transcriptPath": "/t.jsonl",
        "invocationNum": 3,
    }
    assert call(home, "PreInvocation", invoke_payload) == {
        "injectSteps": [{"systemMessage": {"systemMessage": "heads up"}}]
    }
    assert json.loads(seen.read_text(encoding="utf-8")) == {
        "hook_event_name": "PreInvocation",
        "session_id": "s-inv",
        "cwd": "/project",
        "transcript_path": "/t.jsonl",
        "invocation_num": 3,
    }


@pytest.mark.parametrize(
    ("script", "expected"),
    [
        pytest.param("cat >/dev/null; exit 0\n", None, id="silent"),
        pytest.param(
            "cat >/dev/null; echo clock note >&2; exit 2\n",
            {"injectSteps": [{"systemMessage": {"systemMessage": "clock note"}}]},
            id="exit-2-stderr",
        ),
        pytest.param(
            'cat >/dev/null; printf \'{"systemMessage":"stop now","terminationBehavior":"terminate"}\'\n',
            {
                "injectSteps": [{"systemMessage": {"systemMessage": "stop now"}}],
                "terminationBehavior": "terminate",
            },
            id="json-with-termination",
        ),
    ],
)
def test_invoke_bridge_translates_guard_outputs(
    home: Path, library: Path, script: str, expected: dict | None
) -> None:
    add_guard(library, "stub", script, "when: invoke\n")
    assert install(home, library, GUARD) == 0
    assert call(home, "PreInvocation", {"conversationId": "s-inv", "cwd": "/project"}) == expected


def test_invoke_guard_refused_on_harness_without_invoke(
    home: Path, library: Path
) -> None:
    add_guard(library, "stub", "exit 0\n", "when: invoke\n")
    with pytest.raises(SystemExit) as refused:
        install(home, library, '[user_library.claude]\nhooks = ["stub"]\n')
    assert "invoke" in str(refused.value) and "claude" in str(refused.value)
