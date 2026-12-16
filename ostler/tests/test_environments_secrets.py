"""`ostler env` reads where a stack's secrets come from, feeds them to compose and checks the names each template needs."""

from __future__ import annotations

import argparse
import json
import stat
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest
import yaml

from ostler.environments import checkout, cli, commands, keys, leases, runtime, secrets, spec
from test_environments import (
    SERVICES,
    FakeDocker,
    _book_stack,
    _file,
    _needs_token,
    _repo,
    _root_stack,
    _up_calls,
    _worktree,
)

def test_secrets_in_a_book_file_is_refused_and_a_saddlebag_name_names_the_new_shape(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path)
    _book_stack(root, "web", {"secrets": "web-local"})
    errors = spec.load(root).errors
    assert any(
        error.startswith("services/web/stack/stack.yml: `secrets:` belongs in the stack root, "
                         "services/stack/stack.yml: one repo has one secret source")
        and "`saddlebag: \"<key>=<value>\"`" in error for error in errors)


def test_the_stack_root_refuses_a_saddlebag_name_and_two_sources(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    _root_stack(root, "web-local")
    assert any("`secrets: web-local` names a saddlebag environment" in error
               and "`secrets: {saddlebag: \"<key>=<value>\"}`" in error
               for error in spec.load(root).errors)
    _root_stack(root, {"file": ".env", "decrypt": "true"})
    assert any("takes exactly one of `file:`, `decrypt:` or `saddlebag:`" in error
               for error in spec.load(root).errors)
    _root_stack(root, {"file": ".env"})
    assert spec.load(root).secrets == spec.SecretSpec(file=".env")


def _beside_repo(tmp_path: Path) -> Path:
    root = tmp_path / "acme"
    (root / ".git").mkdir(parents=True)
    _file(root, "services/billing/stack/services/ledger.yml.j2", "image: ledger\n")
    _file(root, "services/billing/stack/stack.yml", yaml.safe_dump({"services": {
        "ledger": {"about": "the ledger", "define": "services/ledger.yml.j2"}}}))
    return root


def test_a_stack_file_beside_the_service_book_is_loaded(tmp_path: Path) -> None:
    root = _beside_repo(tmp_path)
    catalog = spec.load(root)
    assert catalog.errors == []
    book = catalog.books["billing"]
    assert book.directory == root / "services" / "billing"
    assert book.ops_dir == root / "services" / "billing" / "stack"
    assert catalog.services["billing:ledger"].define == book.ops_dir / "services" / "ledger.yml.j2"


def test_the_stack_root_beside_the_service_books_holds_secrets(tmp_path: Path) -> None:
    root = _beside_repo(tmp_path)
    _file(root, "services/stack/services/cache.yml.j2", "image: redis:7\n")
    _file(root, "services/stack/stack.yml", yaml.safe_dump({
        "secrets": {"file": ".env"},
        "services": {"cache": {"about": "the cache", "define": "services/cache.yml.j2"}}}))
    catalog = spec.load(root)
    assert catalog.errors == []
    assert catalog.secrets == spec.SecretSpec(file=".env")
    assert catalog.books["acme"].directory == root / "services"
    assert "acme:cache" in catalog.services


def test_the_book_near_a_file_beside_the_service_book_is_the_one_brought_up(
    tmp_path: Path,
) -> None:
    root = _beside_repo(tmp_path)
    near = root / "services" / "billing" / "some" / "file"
    assert leases.books_near(root, near=near) == ["billing"]


def test_the_reference_tables_the_root_level_for_secrets() -> None:
    assert ("secrets", "root") in {(key.name, key.level) for key in keys.KEYS}
    assert "stack root" in spec.schema()["properties"]["secrets"]["description"]


def test_a_dotenv_file_feeds_compose_in_place_and_names_are_read_without_values(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path)
    _needs_token(root)
    _root_stack(root, {"file": ".env"})
    _file(root, ".env", "# note\nexport TOKEN=abc\n\nOTHER = 2\n")
    docker = FakeDocker()
    outcome = commands.cmd_up(root, ["web"], copy_name="story-1", runner=docker)
    assert outcome.ok, outcome.message
    up = _up_calls(docker)[0]
    assert up[up.index("--env-file") + 1] == str(root / ".env")
    assert runtime.read_manifest(Path(outcome.data["directory"]))["env_files"] == [
        str(root / ".env")]
    compose = commands.compose_argv(root, ["logs"], copy_name="story-1")
    assert isinstance(compose, list) and str(root / ".env") in compose


def test_a_missing_dotenv_file_fails_up_naming_its_path(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    _root_stack(root, {"file": ".env"})
    docker = FakeDocker()
    outcome = commands.cmd_up(root, ["web"], copy_name="story-1", runner=docker)
    assert not outcome.ok
    assert str(root / ".env") in outcome.message
    assert _up_calls(docker) == []


def test_a_worktree_reads_the_dotenv_file_of_the_main_checkout(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    _root_stack(root, {"file": ".env"})
    _file(root, ".env", "TOKEN=abc\n")
    tree = _worktree(root)
    assert checkout.main_checkout(tree) == root
    docker = FakeDocker()
    assert commands.cmd_up(tree, ["api"], copy_name="story-1", runner=docker).ok
    up = _up_calls(docker)[0]
    assert up[up.index("--env-file") + 1] == str(root / ".env")


class FakeDecrypt(FakeDocker):
    def __init__(self, status: int = 0) -> None:
        super().__init__()
        self.status = status

    def __call__(self, argv: Sequence[str], *, capture: bool | str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
        if argv[0] == "sh":
            self.calls.append(list(argv))
            return subprocess.CompletedProcess(
                list(argv), self.status, "TOKEN=s3cret-value\n" if not self.status else "",
                "\n".join(f"line {n}" for n in range(8)) if self.status else "")
        return super().__call__(argv, capture=capture, stdin=stdin)


def test_a_decrypt_command_writes_a_private_file_and_no_output_holds_its_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    root = _repo(tmp_path)
    _needs_token(root)
    _root_stack(root, {"decrypt": "vault read"})
    docker = FakeDecrypt()
    outcome = commands.cmd_up(root, ["web"], copy_name="story-1", runner=docker)
    assert outcome.ok, outcome.message
    env = Path(outcome.data["directory"]) / runtime.SECRETS_DIR / "stack.env"
    assert env.read_text(encoding="utf-8") == "TOKEN=s3cret-value\n"
    assert stat.S_IMODE(env.stat().st_mode) == 0o600
    assert [call for call in docker.calls if call[0] == "sh"] == [
        ["sh", "-c", f"cd {root} && vault read"]]
    checked = commands.cmd_check(root, runner=docker)
    assert checked.ok, checked.message
    parser = argparse.ArgumentParser()
    cli.add_parser(parser.add_subparsers(dest="command"))
    assert cli.run(parser.parse_args(["env", "check", "--json"]), root) in (0, 1)
    seen = capsys.readouterr()
    for text in (outcome.message, json.dumps(outcome.data), checked.message,
                 json.dumps(checked.data), seen.out, seen.err):
        assert "s3cret-value" not in text
    commands.cmd_down(root, copy_name="story-1", runner=docker)
    assert not env.exists()


def test_a_failing_decrypt_command_reports_its_exit_code_and_last_five_stderr_lines(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path)
    _root_stack(root, {"decrypt": "vault read"})
    docker = FakeDecrypt(status=3)
    outcome = commands.cmd_up(root, ["web"], copy_name="story-1", runner=docker)
    assert not outcome.ok
    assert "exited 3" in outcome.message
    assert outcome.message.endswith("line 3\nline 4\nline 5\nline 6\nline 7")
    assert "line 2" not in outcome.message
    assert _up_calls(docker) == []


def test_a_name_no_source_defines_fails_up_before_docker_and_check_by_name(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    _needs_token(root)
    _root_stack(root, {"file": ".env"})
    _file(root, ".env", "OTHER=1\n")
    docker = FakeDocker()
    outcome = commands.cmd_up(root, ["web"], copy_name="story-1", runner=docker)
    assert not outcome.ok
    assert "`TOKEN` is required by web:web" in outcome.message
    assert "NOT_A_NAME" not in outcome.message and "OPT" not in outcome.message
    assert docker.calls == []
    checked = commands.cmd_check(root)
    assert not checked.ok
    assert "`TOKEN` is required by web:web" in checked.message
    _file(root, ".env", "TOKEN=1\n")
    assert commands.cmd_check(root).ok


def test_a_service_building_from_a_dockerfile_the_code_checkout_lacks_fails_check_by_name(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    _file(root, f"{SERVICES}/web/stack/services/web.yml.j2",
          'build:\n  context: "{{ repo }}"\n  dockerfile: report/Dockerfile\n')
    checked = commands.cmd_check(root)
    assert not checked.ok
    assert checked.data["build_problems"] == [
        f"`web:web` builds from `{root / 'report' / 'Dockerfile'}`, which the code checkout lacks"]
    _file(root, "report/Dockerfile", "FROM scratch\n")
    assert commands.cmd_check(root).ok


def test_a_service_building_from_a_context_directory_the_code_checkout_lacks_fails_check(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    _file(root, f"{SERVICES}/web/stack/services/web.yml.j2", "build: {{ repo }}/gone\n")
    checked = commands.cmd_check(root)
    assert checked.data["build_problems"] == [f"`web:web` builds from `{root / 'gone'}`, which the code checkout lacks"]


def test_a_build_problem_leaves_the_secret_name_problem_in_the_same_check(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    _needs_token(root)
    _file(root, f"{SERVICES}/web/stack/services/web.yml.j2",
          "build: {{ repo }}/gone\nenvironment:\n  TOKEN: ${TOKEN}\n")
    checked = commands.cmd_check(root)
    assert "`TOKEN` is required by web:web" in checked.message
    assert len(checked.data["build_problems"]) == 1


def test_a_template_name_with_no_secret_source_at_all_is_missing(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    _needs_token(root)
    assert "`TOKEN` is required by web:web" in commands.cmd_check(root).message


def test_an_unbraced_name_is_required_an_escaped_one_is_not() -> None:
    assert secrets.required_names("echo $TOKEN") == {"TOKEN"}
    assert secrets.required_names("echo $$TOKEN") == frozenset()
    assert secrets.required_names("echo ${TOKEN:+x} ${TOKEN+x}") == frozenset()


def test_required_names_skip_defaults_and_escapes() -> None:
    text = "${A} ${B:?need} ${C?need} ${D:-x} ${E-x} ${F:+y} $${G} $$H $I x$J_K"
    assert secrets.required_names(text) == {"A", "B", "C", "I", "J_K"}
    assert secrets.parse_names("# X=1\nexport A=1\n B=2\nnot a line\n") == {"A", "B"}
