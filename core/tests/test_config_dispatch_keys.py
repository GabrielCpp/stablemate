from __future__ import annotations

import pytest

from stablemate_core import config as cfgmod


def _write_dispatch(cfg_file, body):
    cfg_file.write_text("config_version = 2\n\n[groom.dispatch.coder]\nconcurrency = 2\n" + body)


@pytest.mark.parametrize(
    "line, number, key",
    [
        ('command = "workhorse-coder"', 5, "command"),
        ("worktree = false", 5, "worktree"),
        ("[[groom.dispatch.coder.params]]", 5, "params"),
    ],
)
def test_dispatch_command_key_is_refused_naming_file_and_line(cfg_file, line, number, key):
    _write_dispatch(cfg_file, f"{line}\n")

    with pytest.raises(cfgmod.ConfigError) as refused:
        cfgmod.load_home_config()

    assert f"{cfg_file}: line {number} " in str(refused.value)
    assert f"`{key}`" in str(refused.value)
    assert "Delete that line" in str(refused.value)


def test_a_dispatch_section_with_only_concurrency_loads(cfg_file):
    _write_dispatch(cfg_file, "")

    home = cfgmod.load_home_config()

    assert home.groom is not None
    assert home.groom.dispatch["coder"].concurrency == 2


def test_command_and_worktree_keys_outside_a_dispatch_section_still_load(cfg_file):
    cfg_file.write_text(
        'config_version = 2\n\n[groom.attend]\nmode = "off"\n\n[other]\ncommand = "x"\nworktree = true\n'
    )

    cfgmod.load_home_config()


def test_groom_workflows_list_loads_and_persists(cfg_file):
    _write_dispatch(cfg_file, "")
    cfgmod.write_config_value("groom.workflows", ["/opt/bin/my-flow", "~/bin/other-flow"])

    home = cfgmod.load_home_config()

    assert home.groom is not None
    assert home.groom.workflows == ["/opt/bin/my-flow", "~/bin/other-flow"]
    assert home.groom.dispatch["coder"].concurrency == 2
