"""What a sandboxed run can see of this machine."""

from dataclasses import replace
from pathlib import Path

import pytest

from paddock import sandbox
from paddock.cli import _command_after_separator, build_parser, cmd_sandbox_run
from paddock.sandbox import Sandbox, SandboxError


def _box(tmp_path: Path) -> Sandbox:
    app = tmp_path / "apps" / "tally-cli"
    runs = tmp_path / "runs"
    config = tmp_path / "config.toml"
    credentials = tmp_path / "credentials.json"
    app.mkdir(parents=True)
    runs.mkdir()
    config.write_text("config_version = 2\n")
    credentials.write_text("{}")
    return Sandbox(apps=(app,), runs_dir=runs, config=config, logins={"claude": credentials})


def test_the_run_sees_the_four_mounts_and_nothing_else(tmp_path: Path) -> None:
    box = _box(tmp_path)
    argv = box.docker_run_argv(["workhorse-okf-book", "run"], user="1000:1000")

    volumes = [arg.removeprefix("--volume=") for arg in argv if arg.startswith("--volume=")]
    assert volumes == [
        f"{box.apps[0]}:/work/tally-cli",
        f"{box.runs_dir}:{sandbox.RUNS}",
        f"{box.config}:{sandbox.CONFIG}:ro",
        f"{box.logins['claude']}:{sandbox.LOGINS['claude']}",
    ]
    assert "--workdir=/work/tally-cli" in argv
    assert "--user=1000:1000" in argv
    assert argv[-3:] == [sandbox.IMAGE, "workhorse-okf-book", "run"]


def test_the_app_keeps_its_directory_name_because_a_repo_is_named_by_it(tmp_path: Path) -> None:
    assert _box(tmp_path).app_dir() == "/work/tally-cli"


def _two_apps(tmp_path: Path, **kwargs: str) -> Sandbox:
    web = tmp_path / "workspace" / "web-app"
    api = tmp_path / "workspace" / "api-service"
    web.mkdir(parents=True)
    api.mkdir()
    return replace(_box(tmp_path), apps=(web, api), **kwargs)


def test_two_apps_are_mounted_under_their_own_names(tmp_path: Path) -> None:
    box = _two_apps(tmp_path, workdir="web-app")
    argv = box.docker_run_argv(["true"], user="1000:1000")

    volumes = [arg.removeprefix("--volume=") for arg in argv if arg.startswith("--volume=")]
    assert volumes[:2] == [f"{box.apps[0]}:/work/web-app", f"{box.apps[1]}:/work/api-service"]


def test_the_chosen_workdir_is_the_workdir_flag(tmp_path: Path) -> None:
    box = _two_apps(tmp_path, workdir="api-service")

    assert box.app_dir() == "/work/api-service"
    assert "--workdir=/work/api-service" in box.docker_run_argv(["true"], user="1000:1000")


def test_several_apps_without_a_workdir_are_refused(tmp_path: Path) -> None:
    with pytest.raises(SandboxError, match="--workdir"):
        _ = _two_apps(tmp_path).app_dir()


def test_a_workdir_that_names_no_app_is_refused(tmp_path: Path) -> None:
    with pytest.raises(SandboxError, match="mobile-app"):
        _ = _two_apps(tmp_path, workdir="mobile-app").app_dir()


def test_two_apps_with_the_same_directory_name_are_refused(tmp_path: Path) -> None:
    first = tmp_path / "one" / "web-app"
    second = tmp_path / "two" / "web-app"
    first.mkdir(parents=True)
    second.mkdir(parents=True)
    box = replace(_box(tmp_path), apps=(first, second), workdir="web-app")

    refused = box.refusals(tmp_path / "elsewhere")

    assert len(refused) == 1
    assert "two --app directories are named web-app" in refused[0]


def test_the_command_line_takes_a_repeated_app_and_a_workdir(tmp_path: Path) -> None:
    args = build_parser().parse_args(
        ["sandbox", "run", "--app", "a/web-app", "--app", "a/api-service", "--workdir", "web-app",
         "--runs-dir", "r", "--config", "c", "--", "true"]
    )

    assert args.app == [Path("a/web-app"), Path("a/api-service")]
    assert args.workdir == "web-app"


def test_a_mount_that_holds_the_checkout_is_refused(tmp_path: Path) -> None:
    box = _box(tmp_path)
    checkout = tmp_path / "apps" / "tally-cli" / "stablemate"
    checkout.mkdir()

    refused = box.refusals(checkout)

    assert len(refused) == 1
    assert "holds the stablemate checkout" in refused[0]
    assert "/work/tally-cli" in refused[0]


def test_a_mount_inside_the_checkout_shows_only_itself(tmp_path: Path) -> None:
    assert _box(tmp_path).refusals(tmp_path / "apps") == ()


def test_a_missing_login_is_refused_before_docker_starts(tmp_path: Path) -> None:
    box = _box(tmp_path)
    login = box.logins["claude"]
    login.unlink()

    refused = box.refusals(tmp_path / "elsewhere")

    assert refused == (f"{login} does not exist. Create it, or name another path for {sandbox.LOGINS['claude']}",)


def test_an_opencode_login_is_mounted_where_opencode_reads_it(tmp_path: Path) -> None:
    auth = tmp_path / "auth.json"
    auth.write_text("{}")
    box = replace(_box(tmp_path), logins={"opencode": auth})

    argv = box.docker_run_argv(["opencode"], user="1000:1000")

    assert f"--volume={auth}:{sandbox.HOME}/.local/share/opencode/auth.json" in argv
    assert not [arg for arg in argv if ".claude" in arg]


def test_the_config_names_the_clis_whose_logins_the_run_needs(tmp_path: Path) -> None:
    config = tmp_path / "config.toml"
    config.write_text('default_cli = "opencode"\n[profiles.fast]\ncli = "claude"\n[profiles.opencode]\ncli = "opencode"\n')

    assert sandbox.config_clis(config) == frozenset({"claude", "opencode"})


def test_a_missing_config_names_the_flag_that_fixes_it(tmp_path: Path) -> None:
    with pytest.raises(SandboxError, match="--config"):
        _ = sandbox.config_clis(tmp_path / "absent.toml")


def test_a_profile_whose_cli_is_not_a_string_names_the_fix(tmp_path: Path) -> None:
    config = tmp_path / "config.toml"
    config.write_text("[profiles.fast]\ncli = 3\n")

    with pytest.raises(SandboxError, match="each profile's cli as a string"):
        _ = sandbox.config_clis(config)


def test_a_config_running_a_cli_with_no_login_is_refused(tmp_path: Path) -> None:
    box = _box(tmp_path)
    box.config.write_text('default_cli = "codex"\n')
    args = build_parser().parse_args(
        ["sandbox", "run", "--app", str(box.apps[0]), "--runs-dir", str(box.runs_dir), "--config", str(box.config), "--", "true"]
    )

    with pytest.raises(SandboxError, match="runs codex, which the sandbox has no login for"):
        _ = cmd_sandbox_run(args)


def test_the_command_is_what_follows_the_separator() -> None:
    assert _command_after_separator(["--", "workhorse-okf-book", "run"]) == ["workhorse-okf-book", "run"]


def test_no_command_names_where_to_put_one() -> None:
    with pytest.raises(SandboxError, match="after `--`"):
        _ = _command_after_separator(["--"])


def test_the_image_is_built_from_the_tracked_dockerfile() -> None:
    root = Path(__file__).resolve().parents[2]
    assert (root / sandbox.DOCKERFILE).is_file()


@pytest.mark.parametrize("wheel", ["workhorse_workflows", "workhorse_agent", "ostler", "farrier"])
def test_the_image_installs_the_checkouts_wheel_and_not_an_index_copy_of_the_same_version(wheel: str) -> None:
    root = Path(__file__).resolve().parents[2]
    assert f"/tmp/wheels/{wheel}-*.whl" in (root / sandbox.DOCKERFILE).read_text()


def test_a_named_base_library_is_mounted_read_only_and_farrier_is_pointed_at_it(tmp_path: Path) -> None:
    library = tmp_path / "base-library"
    library.mkdir()
    box = replace(_box(tmp_path), base_library=library)

    argv = box.docker_run_argv(["farrier", "--repo", "."], user="1000:1000")

    assert f"--volume={library}:{sandbox.BASE_LIBRARY}:ro" in argv
    assert f"--env=STABLEMATE_BASE_DIR={sandbox.BASE_LIBRARY}" in argv


def test_with_no_base_library_farrier_fetches_the_published_one(tmp_path: Path) -> None:
    argv = _box(tmp_path).docker_run_argv(["farrier"], user="1000:1000")

    assert not [arg for arg in argv if "STABLEMATE_BASE_DIR" in arg or sandbox.BASE_LIBRARY in arg]


def test_the_checkouts_own_base_library_shows_the_run_only_the_library(tmp_path: Path) -> None:
    checkout = tmp_path / "stablemate"
    library = checkout / "base-library"
    library.mkdir(parents=True)

    assert replace(_box(tmp_path), base_library=library).refusals(checkout) == ()


def test_the_home_skill_folders_are_mounted_read_only_under_the_container_home(tmp_path: Path) -> None:
    home = tmp_path / "home"
    claude = home / ".claude" / "skills"
    agents = home / ".agents" / "skills"
    claude.mkdir(parents=True)
    agents.mkdir(parents=True)
    box = replace(_box(tmp_path), home_skills=sandbox.home_skills(home))

    argv = box.docker_run_argv(["claude"], user="1000:1000")

    assert f"--volume={claude}:{sandbox.HOME}/.claude/skills:ro" in argv
    assert f"--volume={agents}:{sandbox.HOME}/.agents/skills:ro" in argv


def test_a_home_skill_folder_that_does_not_exist_is_left_out_rather_than_refused(tmp_path: Path) -> None:
    home = tmp_path / "home"
    (home / ".claude" / "skills").mkdir(parents=True)
    box = replace(_box(tmp_path), home_skills=sandbox.home_skills(home))

    assert box.home_skills == {".claude/skills": home / ".claude" / "skills"}
    assert box.refusals(tmp_path / "elsewhere") == ()


def test_a_host_with_no_user_ids_names_no_container_user(tmp_path: Path) -> None:
    argv = _box(tmp_path).docker_run_argv(["farrier"])
    assert not [flag for flag in argv if flag.startswith("--user")]
