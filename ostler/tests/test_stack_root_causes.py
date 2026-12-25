"""Regression tests for QA stack spin-up root causes in ostler."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from ostler import stack as unified_stack
from ostler._vendor.stablemate_core import config as core_config
from ostler.environments import runtime
from ostler.servicebook import stack as sb_stack
from ostler.servicebook.stack import Stack
from ostler.servicebook import waiting


def _write(root: Path, files: dict[str, str]) -> Path:
    for rel, body in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    return root


def _git_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    for args in (["init", "--quiet", "-b", "main"], ["commit", "--quiet", "--allow-empty", "-m", "init"]):
        subprocess.run(
            ["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            check=True,
            capture_output=True,
        )
    return path.resolve()


def test_story_stacks_returns_empty_for_stackless_service_even_with_sibling_stack(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifacts = _git_repo(tmp_path / "artifacts")
    product = _git_repo(tmp_path / "product")
    cfg = tmp_path / "empty.toml"
    cfg.write_text("", encoding="utf-8")
    monkeypatch.setenv(core_config.ARTIFACTS_DIR_ENV, str(artifacts))
    monkeypatch.setenv(core_config.CONFIG_PATH_ENV, str(cfg))
    monkeypatch.setenv(runtime.HOME_ENV, str(tmp_path / "env-home"))

    _write(artifacts, {
        "services/product/app/service.py": "NAME = 'app'\n",
        "services/product/api/service.py": "NAME = 'api'\n",
        "services/product/api/ops/stack.yml": (
            "services:\n  api:\n    about: api\n    define: services/api.yml.j2\n"
        ),
        "services/product/api/ops/services/api.yml.j2": "image: alpine:3.20\n",
        "services/product/worker/service.py": "NAME = 'worker'\n",
        "services/product/worker/ops/stack.yml": (
            "services:\n  worker:\n    about: worker\n    define: services/worker.yml.j2\n"
        ),
        "services/product/worker/ops/services/worker.yml.j2": "image: alpine:3.20\n",
        "services/product/extra/service.py": "NAME = 'extra'\n",
        "services/product/extra/ops/stack.yml": (
            "services:\n  extra:\n    about: extra\n    define: services/extra.yml.j2\n"
        ),
        "services/product/extra/ops/services/extra.yml.j2": "image: alpine:3.20\n",
    })

    assert unified_stack.story_stacks(artifacts, ["app"], "services.product", code=product) == []
    assert unified_stack.run_env(artifacts, "qa-1", code=product, targets=[]) is None
    assert unified_stack.lease_up(artifacts, lease="qa-1", code=product, targets=[]) is None
    assert unified_stack.lease_down(artifacts, lease="qa-1", code=product, targets=[]) is None
    assert unified_stack.story_stacks(artifacts, ["api"], "services.product", code=product) == ["api"]
    assert unified_stack.story_stacks(artifacts, ["api", "worker"], "services.product", code=product) == ["api", "worker"]


def test_format1_render_accepts_service_book_and_qualified_targets_and_rejects_typos_in_v1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifacts = _git_repo(tmp_path / "artifacts")
    acme = _git_repo(tmp_path / "acme")
    other = _git_repo(tmp_path / "globex")
    cfg = tmp_path / "home.toml"
    cfg.write_text(f'[workspaces]\nglobex = ["{other}"]\n', encoding="utf-8")
    monkeypatch.setenv(core_config.ARTIFACTS_DIR_ENV, str(artifacts))
    monkeypatch.setenv(core_config.CONFIG_PATH_ENV, str(cfg))
    monkeypatch.setenv(runtime.HOME_ENV, str(tmp_path / "env-home"))

    _write(artifacts, {
        "services/globex/legacy/ops/stack.yml": (
            "services:\n  legacy:\n    about: legacy\n    define: services/legacy.yml.j2\n"
        ),
        "services/globex/legacy/ops/services/legacy.yml.j2": "image: alpine:3.20\n",
        "services/acme/api/service.py": "format = 1\n",
        "services/acme/web/service.py": "format = 1\n",
        "services/acme/stack/stack.yml": (
            "generates: [TOKEN]\n"
            "services:\n"
            "  inttest-db:\n"
            "    about: integration database\n"
            "  api:\n"
            "    about: HTTP API\n"
            "    address: api\n"
            "  web:\n"
            "    about: web app\n"
            "    address: web\n"
        ),
        "services/acme/stack/services/inttest-db.yml.j2": "image: postgres:16\n",
        "services/acme/stack/services/api.yml.j2": "image: alpine:3.20\n",
        "services/acme/stack/services/web.yml.j2": "image: alpine:3.20\n",
    })

    for target in (["acme"], ["acme:api"], ["api"], ["web"], ["api:inttest-db"], ["inttest-db"]):
        outcome = unified_stack.render(artifacts, target, copy_name="t1", code=acme, cwd=acme)
        assert outcome.ok, f"target {target} failed: {outcome.message}"

    bad = unified_stack.render(artifacts, ["nonexistent"], copy_name="t1", code=acme, cwd=acme)
    assert not bad.ok
    assert "acme" in bad.message
    assert "legacy" not in bad.message


def test_standalone_checkout_and_leased_artifacts_cwd_do_not_leak_sibling_repos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifacts = _git_repo(tmp_path / "artifacts")
    repo_a = _git_repo(tmp_path / "repo-a")
    repo_b = _git_repo(tmp_path / "repo-b")
    cfg = tmp_path / "home.toml"
    cfg.write_text(f'[workspaces]\nother = ["{repo_b}"]\n', encoding="utf-8")
    monkeypatch.setenv(core_config.ARTIFACTS_DIR_ENV, str(artifacts))
    monkeypatch.setenv(core_config.CONFIG_PATH_ENV, str(cfg))
    monkeypatch.setenv(runtime.HOME_ENV, str(tmp_path / "env-home"))

    _write(artifacts, {
        "services/repo-a/api/ops/stack.yml": (
            "services:\n  api:\n    about: a\n    address: api\n    port: 8000\n    define: services/api.yml.j2\n"
        ),
        "services/repo-a/api/ops/services/api.yml.j2": "image: alpine:3.20\n",
        "services/repo-b/app/ops/stack.yml": (
            "services:\n  api:\n    about: b\n    address: api\n    port: 8000\n    define: services/api.yml.j2\n"
        ),
        "services/repo-b/app/ops/services/api.yml.j2": "image: alpine:3.20\n",
    })

    checked = unified_stack.check(artifacts, code=repo_a)
    assert checked.ok, checked.message
    assert checked.data["books"] == ["api"]
    assert unified_stack.books_near(artifacts, None, code=repo_a) == ["api"]

    copy_dir = tmp_path / "env-home" / "repo-a-qa-1"
    copy_dir.mkdir(parents=True)
    (copy_dir / "copy.json").write_text(json.dumps({"worktree": str(repo_a), "copy": "qa-1"}), encoding="utf-8")
    monkeypatch.setenv(runtime.COPY_DIR_ENV, str(copy_dir))

    from_artifacts = unified_stack.check(artifacts, code=artifacts)
    assert from_artifacts.ok, from_artifacts.message
    assert from_artifacts.data["books"] == ["api"]


def test_format1_copy_scoped_image_tags_dead_gate_recovery_and_wait_seconds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifacts = _git_repo(tmp_path / "artifacts")
    acme = _git_repo(tmp_path / "acme")
    monkeypatch.setenv(core_config.ARTIFACTS_DIR_ENV, str(artifacts))
    monkeypatch.setenv(runtime.HOME_ENV, str(tmp_path / "env-home"))

    _write(artifacts, {
        "services/acme/stack/stack.yml": (
            "services:\n"
            "  api:\n"
            "    about: api\n"
            "    address: api\n"
        ),
        "services/acme/stack/services/api.yml.j2": "build:\n  context: {{ repo }}/api\n",
    })

    stack_file = artifacts / "services" / "acme" / "stack" / "stack.yml"
    s1 = sb_stack.read_stack(
        stack_file, {"acme": tmp_path / "wt-1"}, tmp_path / "env-home",
        copy_dir=tmp_path / "env-home" / "acme-copy-1", project_name="acme-copy-1",
    )
    s2 = sb_stack.read_stack(
        stack_file, {"acme": tmp_path / "wt-2"}, tmp_path / "env-home",
        copy_dir=tmp_path / "env-home" / "acme-copy-2", project_name="acme-copy-2",
    )
    s1._prepare()
    s1._render()
    s2._prepare()
    s2._render()
    assert s1.definition("api")["image"] == "acme-copy-1-api:stablemate"
    assert s2.definition("api")["image"] == "acme-copy-2-api:stablemate"
    assert s1.definition("api")["image"] != s2.definition("api")["image"]

    monkeypatch.setattr(sb_stack, "run", lambda *_, **__: sb_stack.Ran(0, "", ""))
    assert s1._runs() is False
    assert unified_stack.is_up(artifacts, "copy-1", code=acme) is False

    seen_waits: list[int] = []

    def fake_up(self: Stack, *, wait_seconds: int = 120, refresh: bool = False) -> None:
        seen_waits.append(wait_seconds)
        self.copy.mkdir(parents=True, exist_ok=True)
        self.state = {"project": self.project_name or "acme-x", "secrets": {}, "ports": {"api": 18080, "gate": 19000}}
        (self.copy / "state.json").write_text(json.dumps(self.state), encoding="utf-8")

    monkeypatch.setattr(Stack, "up", fake_up)
    up_res = unified_stack.up(
        artifacts, ["acme"], copy_name="w-test", wait_seconds=600,
        runner=lambda *_a, **_k: subprocess.CompletedProcess([], 0, "", ""),
        code=acme, cwd=acme,
    )
    assert up_res.ok, up_res.message
    assert seen_waits == [600]


def test_a_part_whose_healthcheck_starts_slowly_is_waited_on_past_the_floor() -> None:
    slow = {"healthcheck": {"start_period": "5m", "interval": "10s", "retries": 6}}

    assert (waiting.patience(slow, 120), sb_stack.patience({}, 120)) == (360.0, 120.0)


def test_a_play_that_joins_a_stack_still_starting_waits_for_its_parts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _write(tmp_path / "stack", {"stack.yml": (
        "services:\n  api:\n    about: api\n    address: api\n  worker:\n    about: worker\n"
    )})
    joined = sb_stack.read_stack(root / "stack.yml", {}, tmp_path / "copies")
    joined.copy.mkdir(parents=True)
    (joined.copy / "state.json").write_text(json.dumps({"project": "shared", "ready": True, "ports": {"gate": 1, "api": 2}}), encoding="utf-8")
    waited: list[str] = []
    monkeypatch.setattr(joined, "_runs", lambda: True)
    monkeypatch.setattr(joined, "wait", lambda part, **_: waited.append(part.name))

    joined.up()

    assert (waited, joined.ours) == (["api"], False)


def test_a_play_that_joins_a_copy_started_without_its_phone_app_gives_the_app_its_port(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _write(tmp_path / "stack", {"stack.yml": (
        "services:\n  api:\n    about: api\n    address: api\n  phone:\n    about: app\n    mobile: true\n    needs: [api]\n    address: phone\n"
    )})
    joined = sb_stack.read_stack(root / "stack.yml", {}, tmp_path / "copies")
    joined.copy.mkdir(parents=True)
    (joined.copy / "state.json").write_text(json.dumps({"project": "acme-shared", "ready": True, "ports": {"gate": 1, "api": 2}}), encoding="utf-8")
    monkeypatch.setattr(joined, "_runs", lambda: True)
    monkeypatch.setattr(joined, "wait", lambda part, **_: None)

    joined.up()

    assert joined.addresses()["api"].endswith(":2")
    assert joined.addresses()["phone"].startswith("http")


def test_a_play_refuses_a_running_copy_that_lacks_a_service_of_its_book(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _write(tmp_path / "stack", {"stack.yml": (
        "services:\n  api:\n    about: api\n    address: api\n  docs:\n    about: docs\n    address: docs\n"
    )})
    joined = sb_stack.read_stack(root / "stack.yml", {}, tmp_path / "copies")
    joined.copy.mkdir(parents=True)
    (joined.copy / "state.json").write_text(json.dumps({"project": "acme-shared", "ready": True, "ports": {"gate": 1, "api": 2}}), encoding="utf-8")
    monkeypatch.setattr(joined, "_runs", lambda: True)

    with pytest.raises(sb_stack.StackError, match=r"acme-shared runs without docs.*ostler env up.*--copy"):
        joined.up()

    assert not joined.ours


@pytest.mark.parametrize(("said", "expected"), [
    pytest.param(sb_stack.Ran(0, "4f1c\n", ""), "joined", id="a busy gate still runs"),
    pytest.param(sb_stack.Ran(1, "", "Cannot connect to the Docker daemon"), "refused", id="docker is unreachable"),
])
def test_a_copy_is_kept_unless_docker_says_its_gate_is_gone(
    said: sb_stack.Ran, expected: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _write(tmp_path / "stack", {
        "stack.yml": "services:\n  api:\n    about: api\n    address: api\n    define: services/api.yml.j2\n",
        "services/api.yml.j2": "image: alpine:3.20\n",
    })
    joined = sb_stack.read_stack(root / "stack.yml", {}, tmp_path / "copies")
    joined.copy.mkdir(parents=True)
    (joined.copy / "state.json").write_text(json.dumps({"project": "shared", "ready": True, "ports": {"gate": 1, "api": 2}}), encoding="utf-8")
    thrown: list[str] = []
    monkeypatch.setattr(sb_stack, "run", lambda *_, **__: said)
    monkeypatch.setattr(joined, "down", lambda: thrown.append("down"))
    monkeypatch.setattr(joined, "wait", lambda *_, **__: None)
    monkeypatch.setattr(joined, "_compose", lambda *_, **__: "")

    if expected == "refused":
        with pytest.raises(sb_stack.StackError, match="Cannot connect"):
            joined.up()
    else:
        joined.up()

    assert not thrown


def test_a_running_copy_brought_up_again_is_rebuilt_and_keeps_its_ports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _write(tmp_path / "stack", {
        "stack.yml": (
            "services:\n  api:\n    about: api\n    address: api\n    define: services/api.yml.j2\n"
            "  seed:\n    about: seed\n    once: true\n    define: services/seed.yml.j2\n"
            "  docs:\n    about: docs\n    address: docs\n    define: services/docs.yml.j2\n"),
        "services/api.yml.j2": "build: .\n",
        "services/seed.yml.j2": "image: alpine:3.20\n",
        "services/docs.yml.j2": "image: alpine:3.20\n",
    })
    again = sb_stack.read_stack(root / "stack.yml", {}, tmp_path / "copies")
    again.copy.mkdir(parents=True)
    (again.copy / "state.json").write_text(json.dumps({"project": "shared", "ready": True, "ports": {"gate": 1, "api": 2}}), encoding="utf-8")
    composed: list[tuple[str, ...]] = []
    monkeypatch.setattr(again, "_runs", lambda: True)
    monkeypatch.setattr(again, "wait", lambda *_, **__: None)
    monkeypatch.setattr(again, "_compose", lambda *words, **_: composed.append(words) or "")

    again.up(refresh=True)

    held = json.loads((again.copy / "state.json").read_text(encoding="utf-8"))
    assert [words[0] for words in composed] == ["build", "up", "run", "up"]
    assert (held["project"], held["ports"]["gate"], held["ports"]["api"]) == ("shared", 1, 2)
    assert held["ports"]["docs"] and not again.ours


def test_a_container_that_stopped_is_told_at_once_with_what_it_said(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Silent(Stack):
        def _gate(self, *words: str, wait_seconds: float = 30.0) -> dict[str, bool]:
            return {"ok": False}

    def docker(command: list[str], **_: object) -> sb_stack.Ran:
        return sb_stack.Ran(0, "exited\n" if command[1] == "inspect" else "", "" if command[1] == "inspect" else "no crate")

    (tmp_path / "compose.yml").write_text("services: {api: {image: alpine}}\n", encoding="utf-8")
    api = sb_stack.Part("api", "The api.", "services/api.yml.j2", address="api")
    stack = Silent(tmp_path / "stack.yml", {}, tmp_path, parts={"api": api}, copy_dir=tmp_path)
    stack.state = {"project": "acme", "ports": {"api": 1}}
    monkeypatch.setattr(sb_stack, "run", docker)
    monkeypatch.setattr(sb_stack, "patiently", lambda _: iter([None]))

    with pytest.raises(sb_stack.StackError, match="api stopped before it answered: no crate"):
        stack.wait(api)
