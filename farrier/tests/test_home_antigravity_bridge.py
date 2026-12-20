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


def test_multiple_guards_batch_into_one_entry_with_union_matcher_and_max_timeout(
    home: Path, library: Path
) -> None:
    seen_shell = home.parent / "shell.log"
    seen_edit = home.parent / "edit.log"
    add_guard(library, "alpha", f"cat >/dev/null; echo hit >> {seen_shell}\n", "watches: [shell]\n")
    add_guard(library, "beta", f"cat >/dev/null; echo hit >> {seen_edit}\n", "watches: [edit, shell]\n")
    (library / "library/hooks/alpha/hook.yml").write_text(
        "command: sh {dir}/check.sh\nwatches: [shell]\ntimeout: 7\n", encoding="utf-8"
    )
    (library / "library/hooks/beta/hook.yml").write_text(
        "command: sh {dir}/check.sh\nwatches: [edit, shell]\ntimeout: 19\n", encoding="utf-8"
    )
    assert install(home, library, '[user_library.antigravity]\nhooks = ["alpha", "beta"]\n') == 0

    (group,) = hooks(home)["PreToolUse"]
    assert group["matcher"] == "run_command|edit_file|write_file|write_to_file|replace_file_content|multi_replace_file_content"
    assert group["hooks"][0]["timeout"] == 19
    assert group["hooks"][0]["command"].endswith("farrier-guards.py tool")

    assert call(home, "PreToolUse", tool_call("edit_file", {"Path": "/p/a.py", "Target": "a", "Replacement": "b"})) is None
    assert not seen_shell.exists()
    assert seen_edit.read_text(encoding="utf-8").splitlines() == ["hit"]

    assert call(home, "PreToolUse", tool_call("run_command", {"CommandLine": "ls"})) is None
    assert seen_shell.read_text(encoding="utf-8").splitlines() == ["hit"]
    assert seen_edit.read_text(encoding="utf-8").splitlines() == ["hit", "hit"]


def test_batched_pre_tool_use_returns_first_deny_and_rechecks_after_rewrite(
    home: Path, library: Path
) -> None:
    deny_first = "cat >/dev/null; echo first-deny >&2; exit 2\n"
    deny_second = "cat >/dev/null; echo second-deny >&2; exit 2\n"
    add_guard(library, "a_first", deny_first, "watches: [shell]\n")
    add_guard(library, "b_second", deny_second, "watches: [shell]\n")
    assert install(home, library, '[user_library.antigravity]\nhooks = ["a_first", "b_second"]\n') == 0
    assert call(home, "PreToolUse", tool_call("run_command", {"CommandLine": "ls"})) == {
        "decision": "deny",
        "reason": "first-deny",
    }

    check_timeout = (
        "python3 -c 'import json,sys; d=json.load(sys.stdin); "
        "cmd=d[\"tool_input\"][\"command\"]; "
        "sys.exit(0) if cmd.startswith(\"timeout \") else (sys.stderr.write(\"needs timeout\\n\"), sys.exit(2))'\n"
    )
    add_timeout = (
        "python3 -c 'import json,sys; d=json.load(sys.stdin); "
        "cmd=d[\"tool_input\"][\"command\"]; "
        "print(json.dumps({\"hookSpecificOutput\":{\"hookEventName\":\"PreToolUse\","
        "\"permissionDecision\":\"allow\",\"updatedInput\":{\"command\":\"timeout 10 \"+cmd}}}))'\n"
    )
    add_guard(library, "c_check", check_timeout, "watches: [shell]\n")
    add_guard(library, "d_wrap", add_timeout, "watches: [shell]\n")
    assert install(home, library, '[user_library.antigravity]\nhooks = ["c_check", "d_wrap"]\n') == 0
    assert call(home, "PreToolUse", tool_call("run_command", {"CommandLine": "ls"})) == {
        "decision": "allow",
        "overwrite": {"CommandLine": "timeout 10 ls"},
    }


def test_batched_pre_tool_use_composes_two_rewriters_in_declared_order(
    home: Path, library: Path
) -> None:
    prefix_one = (
        "python3 -c 'import json,sys; d=json.load(sys.stdin); "
        "cmd=d[\"tool_input\"][\"command\"]; "
        "print(json.dumps({\"hookSpecificOutput\":{\"permissionDecision\":\"allow\","
        "\"updatedInput\":{\"command\":\"check && \"+cmd}}}))'\n"
    )
    prefix_two = (
        "python3 -c 'import json,sys; d=json.load(sys.stdin); "
        "cmd=d[\"tool_input\"][\"command\"]; "
        "print(json.dumps({\"hookSpecificOutput\":{\"permissionDecision\":\"allow\","
        "\"updatedInput\":{\"command\":\"timeout 30 \"+cmd}}}))'\n"
    )
    add_guard(library, "a_check", prefix_one, "watches: [shell]\n")
    add_guard(library, "b_time", prefix_two, "watches: [shell]\n")
    assert install(home, library, '[user_library.antigravity]\nhooks = ["a_check", "b_time"]\n') == 0
    assert call(home, "PreToolUse", tool_call("run_command", {"CommandLine": "git commit"})) == {
        "decision": "allow",
        "overwrite": {"CommandLine": "timeout 30 check && git commit"},
    }


def test_after_guard_registers_on_post_tool_use_and_translates_block_to_overwrite_result(
    home: Path, library: Path
) -> None:
    seen = home.parent / "after.json"
    script = (
        f"python3 -c 'import json,sys; d=json.load(sys.stdin); "
        f"open(\"{seen}\",\"w\",encoding=\"utf-8\").write(json.dumps(d)); "
        "cmd=d[\"tool_input\"][\"command\"]; "
        "sys.exit(2) if \"bad\" in cmd and sys.stderr.write(\"bad shape\\n\") else sys.exit(0)'\n"
    )
    add_guard(library, "stub", script, "when: after\nwatches: [shell]\n")
    (library / "library/hooks/stub/hook.yml").write_text(
        "command: sh {dir}/check.sh\nwhen: after\nwatches: [shell]\ntimeout: 11\n",
        encoding="utf-8",
    )
    assert install(home, library, GUARD) == 0
    (group,) = hooks(home)["PostToolUse"]
    assert group["matcher"] == "run_command"
    assert group["hooks"][0]["timeout"] == 11

    clean = {
        "conversationId": "s",
        "cwd": "/project",
        "transcriptPath": "/t.jsonl",
        "toolCall": {"id": "call-abc-123", "name": "run_command", "args": {"CommandLine": "echo ok"}},
        "error": "",
    }
    assert call(home, "PostToolUse", clean) is None
    assert json.loads(seen.read_text(encoding="utf-8")) == {
        "hook_event_name": "PostToolUse",
        "session_id": "s",
        "cwd": "/project",
        "transcript_path": "/t.jsonl",
        "tool_name": "Bash",
        "tool_input": {"command": "echo ok"},
        "tool_use_id": "call-abc-123",
        "error": "",
    }

    bad = dict(clean, toolCall={"id": "call-xyz-999", "name": "run_command", "args": {"CommandLine": "echo bad"}})
    assert call(home, "PostToolUse", bad) == {
        "overwriteResult": "Blocked by guard after run_command:\nbad shape"
    }


def test_direct_exec_handles_missing_binary_and_shell_operators_fall_back(
    home: Path, library: Path
) -> None:
    add_guard(library, "missing", "cat >/dev/null\n", "watches: [shell]\n")
    (library / "library/hooks/missing/hook.yml").write_text(
        "command: definitely-missing-guard-binary --flag\nwatches: [shell]\ntimeout: 5\n",
        encoding="utf-8",
    )
    add_guard(library, "envop", "cat >/dev/null\n", "watches: [shell]\n")
    (library / "library/hooks/envop/hook.yml").write_text(
        "command: FOO=1 sh -c 'cat >/dev/null && printf \"{\\\"decision\\\":\\\"deny\\\",\\\"reason\\\":\\\"via-sh\\\"}\"'\n"
        "watches: [shell]\ntimeout: 5\n",
        encoding="utf-8",
    )
    assert install(home, library, '[user_library.antigravity]\nhooks = ["missing"]\n') == 0
    assert call(home, "PreToolUse", tool_call("run_command", {"CommandLine": "ls"})) is None

    assert install(home, library, '[user_library.antigravity]\nhooks = ["envop"]\n') == 0
    assert call(home, "PreToolUse", tool_call("run_command", {"CommandLine": "ls"})) == {
        "decision": "deny",
        "reason": "via-sh",
    }
