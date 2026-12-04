"""Multi-entry hook.yml records: one guard folder declaring tool and done hooks together."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from home_install import configure, run


def _make_multi_library(tmp_path: Path, record: str) -> Path:
    root = tmp_path / "agents"
    (root / "packs").mkdir(parents=True)
    folder = root / "library" / "hooks" / "auto-loader"
    folder.mkdir(parents=True)
    (folder / "hook.yml").write_text(record, encoding="utf-8")
    (folder / "loader.py").write_text("print('ok')\n", encoding="utf-8")
    return root


def _make_home(tmp_path: Path) -> Path:
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".codex").mkdir()
    (home / ".claude" / "settings.json").write_text(json.dumps({"model": "opus"}), encoding="utf-8")
    return home


MULTI_RECORD = """\
- command: python3 {dir}/loader.py --mode edit
  watches: [edit]
  timeout: 5
  status: Checking edit skills
- command: python3 {dir}/loader.py --mode read
  watches: [read]
  not_on: [claude, antigravity, codex]
  timeout: 5
- command: python3 {dir}/loader.py --mode done
  when: done
  not_on: [opencode, pi]
  timeout: 10
"""


def test_list_hook_yml_installs_each_entry_into_its_event_per_harness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    library = _make_multi_library(tmp_path, MULTI_RECORD)
    home = _make_home(tmp_path)
    configure(
        tmp_path,
        monkeypatch,
        (
            '[user_library.claude]\nhooks = ["auto-loader"]\n\n'
            '[user_library.antigravity]\nhooks = ["auto-loader"]\n\n'
            '[user_library.copilot]\nhooks = ["auto-loader"]\n\n'
            '[user_library.codex]\nhooks = ["auto-loader"]\n\n'
            '[user_library.opencode]\nhooks = ["auto-loader"]\n'
        ),
    )

    assert run(home, library) == 0

    stdout = capsys.readouterr().out
    assert "Left out on opencode: guard auto-loader" not in stdout
    assert "Left out on claude: guard auto-loader" not in stdout

    claude_hooks = json.loads((home / ".claude" / "settings.json").read_text())["hooks"]
    assert [g["matcher"] for g in claude_hooks["PreToolUse"]] == ["Write|Edit|MultiEdit"]
    assert len(claude_hooks["Stop"]) == 1
    assert "--mode done" in claude_hooks["Stop"][0]["hooks"][0]["command"]

    agy_hooks = json.loads((home / ".gemini" / "config" / "hooks.json").read_text())["farrier-guards"]
    assert len(agy_hooks["PreToolUse"]) == 1
    assert len(agy_hooks["Stop"]) == 1

    copilot_hooks = json.loads((home / ".copilot" / "hooks" / "farrier-guards.json").read_text())["hooks"]
    assert [e["matcher"] for e in copilot_hooks["preToolUse"]] == [
        "edit|create|str_replace_editor|apply_patch",
        "view",
    ]
    assert len(copilot_hooks["agentStop"]) == 1

    codex_hooks = json.loads((home / ".codex" / "hooks.json").read_text())["hooks"]
    assert [g["matcher"] for g in codex_hooks["PreToolUse"]] == ["apply_patch"]
    assert len(codex_hooks["Stop"]) == 1

    opencode_bridge = (home / ".config" / "opencode" / "plugins" / "farrier-guards.ts").read_text()
    assert "--mode edit" in opencode_bridge
    assert "--mode read" in opencode_bridge
    assert "--mode done" not in opencode_bridge


def test_empty_list_hook_yml_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    library = _make_multi_library(tmp_path, "[]\n")
    home = _make_home(tmp_path)
    configure(tmp_path, monkeypatch, '[user_library.claude]\nhooks = ["auto-loader"]\n')

    with pytest.raises(SystemExit, match="YAML mapping or a non-empty list"):
        run(home, library)


def test_list_hook_yml_with_non_mapping_entry_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    library = _make_multi_library(tmp_path, "- just-a-string\n")
    home = _make_home(tmp_path)
    configure(tmp_path, monkeypatch, '[user_library.claude]\nhooks = ["auto-loader"]\n')

    with pytest.raises(SystemExit, match="entry must be a YAML mapping"):
        run(home, library)


def test_list_hook_yml_still_reports_left_out_when_all_entries_skip_harness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    record = (
        "- command: python3 {dir}/loader.py --mode edit\n"
        "  watches: [edit]\n"
        "  not_on: [codex]\n"
        "- command: python3 {dir}/loader.py --mode done\n"
        "  when: done\n"
        "  not_on: [codex]\n"
    )
    library = _make_multi_library(tmp_path, record)
    home = _make_home(tmp_path)
    configure(tmp_path, monkeypatch, '[user_library.codex]\nhooks = ["auto-loader"]\n')

    assert run(home, library) == 0
    assert "Left out on codex: guard auto-loader" in capsys.readouterr().out
