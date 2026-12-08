from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from ostler.environments import commands, render, runtime
from ostler.qa import addresses

DEPENDENCIES = """\
from ostler.book.dependencies import Flag

CHECKOUT = Flag("checkout", ("on", "off"), {"api": "LD_BASE_URI"})
BANNER = Flag("banner", ("a", "b", "c"), {"api": "LD_BASE_URI"})
"""

STREAM_ONLY = """\
from ostler.book.dependencies import EventStream

STREAM = EventStream("orders", "shop", {"api": "ORDERS_URI"})
"""


@pytest.fixture(autouse=True)
def _env_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(runtime.HOME_ENV, str(tmp_path / "env-home"))
    monkeypatch.delenv(addresses.LEASE_ENV, raising=False)
    monkeypatch.delenv(runtime.HOLDER_ENV, raising=False)
    monkeypatch.setattr(runtime, "port_free", lambda port: True)


def _file(root: Path, relative: str, text: str) -> None:
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def _stack(
    tmp_path: Path, *, dependencies: str | None = DEPENDENCIES, api_env: str = "",
    standin: bool = True, web: bool = False, browser: bool = False, aws: bool = True,
) -> Path:
    root = tmp_path / "acme"
    (root / ".git").mkdir(parents=True)
    book = "services/shop"
    if dependencies is not None:
        _file(root, f"{book}/model/dependencies.py", dependencies)
    _file(root, f"{book}/ops/services/api.yml.j2", "image: api\n" + api_env)
    services: dict = {"api": {"about": "the API", "define": "services/api.yml.j2",
                              "address": "api", "port": 8080, "needs": ["standin"] if standin else []}}
    if standin:
        _file(root, f"{book}/ops/services/standin.yml.j2", "build: {{ standin_dir }}\n")
        services["standin"] = {"about": "flags", "define": "services/standin.yml.j2",
                               "address": "flags", "port": 8080, "host-port": 18081}
    if aws:
        _file(root, f"{book}/ops/services/floci.yml.j2", "image: floci\n")
        services["floci"] = {"about": "the AWS emulator", "define": "services/floci.yml.j2", "address": "aws", "port": 4566}
    if web:
        _file(root, f"{book}/ops/services/web.yml.j2", "image: web\n")
        services["web"] = {"about": "the site", "define": "services/web.yml.j2",
                           "address": "web", "port": 80, "needs": ["standin"], "browser": browser}
    _file(root, f"{book}/ops/stack.yml", yaml.safe_dump({"services": services}))
    return root


def _compose(outcome) -> dict:
    assert outcome.ok, outcome.message
    return yaml.safe_load((Path(outcome.data["directory"]) / render.COMPOSE_FILE).read_text(encoding="utf-8"))


def test_a_service_reading_a_flag_gets_the_stand_in_address_for_its_part(tmp_path: Path) -> None:
    source = DEPENDENCIES + "SITE = Flag('site', ('x', 'y'), {'web': 'LD_CLIENT_URI'})\n"
    compose = _compose(commands.cmd_render(
        _stack(tmp_path, dependencies=source, web=True), ["shop"], copy_name="c1"))
    api = compose["services"]["shop-api"]["environment"]
    assert api == {"LD_BASE_URI": "http://shop-standin:8080/parts/api"}
    web = compose["services"]["shop-web"]["environment"]
    assert web == {"LD_CLIENT_URI": "http://shop-standin:8080/parts/web"}


def test_a_part_reading_an_event_stream_gets_the_stack_emulator_address(tmp_path: Path) -> None:
    compose = _compose(commands.cmd_render(_stack(tmp_path, dependencies=STREAM_ONLY), ["shop"], copy_name="c1"))
    assert compose["services"]["shop-api"]["environment"] == {"ORDERS_URI": "http://shop-floci:4566"}


def test_an_event_stream_on_a_stack_with_no_aws_emulator_is_refused(tmp_path: Path) -> None:
    outcome = commands.cmd_render(_stack(tmp_path, dependencies=STREAM_ONLY, aws=False), ["shop"], copy_name="c1")
    assert not outcome.ok
    assert "declares the event stream `orders`" in outcome.message
    assert "no service at `address: aws`" in outcome.message


def test_the_stand_in_is_told_every_flag(tmp_path: Path) -> None:
    compose = _compose(commands.cmd_render(_stack(tmp_path), ["shop"], copy_name="c1"))
    environment = compose["services"]["shop-standin"]["environment"]
    assert json.loads(environment["STANDIN_FLAGS"]) == [
        {"key": "checkout", "values": ["on", "off"]}, {"key": "banner", "values": ["a", "b", "c"]}]


def test_a_stack_template_builds_the_stand_in_from_its_folder(tmp_path: Path) -> None:
    compose = _compose(commands.cmd_render(_stack(tmp_path), ["shop"], copy_name="c1"))
    build = Path(compose["services"]["shop-standin"]["build"])
    assert build == render.STANDIN_DIR and (build / "Dockerfile").is_file()


def test_an_event_stream_alone_adds_no_stand_in(tmp_path: Path) -> None:
    compose = _compose(commands.cmd_render(
        _stack(tmp_path, dependencies=STREAM_ONLY, standin=False), ["shop"], copy_name="c1"))
    assert "shop-standin" not in compose["services"]


MAILER = "from ostler.book.dependencies import HttpService\nM = HttpService('mailer', {'api': 'MAILER_URI'})\n"


def test_an_http_service_setting_points_at_the_stand_in_which_forwards_to_the_template_address(tmp_path: Path) -> None:
    compose = _compose(commands.cmd_render(
        _stack(tmp_path, dependencies=MAILER, api_env="environment:\n  MAILER_URI: https://mail.localhost:9443\n"),
        ["shop"], copy_name="c1"))
    assert compose["services"]["shop-api"]["environment"] == {"MAILER_URI": "http://shop-standin:8080/services/mailer/parts/api"}
    standin = compose["services"]["shop-standin"]["environment"]
    assert json.loads(standin["STANDIN_SERVICES"]) == [
        {"service": "mailer", "part": "api", "upstream": "https://mail.localhost:9443"}]
    assert "STANDIN_FLAGS" not in standin


def test_an_http_service_whose_template_gives_no_address_is_refused(tmp_path: Path) -> None:
    outcome = commands.cmd_render(_stack(tmp_path, dependencies=MAILER), ["shop"], copy_name="c1")
    assert not outcome.ok
    assert "does not set `MAILER_URI`" in outcome.message and "forwards each request" in outcome.message


def test_a_book_without_dependencies_renders_as_before(tmp_path: Path) -> None:
    compose = _compose(commands.cmd_render(_stack(tmp_path, dependencies=None), ["shop"], copy_name="c1"))
    assert "environment" not in compose["services"]["shop-api"]


def test_a_flag_for_a_part_no_service_publishes_is_refused(tmp_path: Path) -> None:
    source = DEPENDENCIES + "WORKER = Flag('worker', ('on', 'off'), {'worker': 'LD_URI'})\n"
    outcome = commands.cmd_render(_stack(tmp_path, dependencies=source), ["shop"], copy_name="c1")
    assert not outcome.ok
    assert "`worker`" in outcome.message and "flag `worker`" in outcome.message


def test_a_book_that_declares_flags_and_writes_no_stand_in_gets_one_ostler_adds(tmp_path: Path) -> None:
    compose = _compose(commands.cmd_render(_stack(tmp_path, standin=False), ["shop"], copy_name="c1"))
    standin = compose["services"]["shop-standin"]
    assert Path(standin["build"]["context"]) == render.STANDIN_DIR
    assert standin["ports"][0].endswith(":8080")
    assert "shop-standin" in compose["services"]["shop-api"]["depends_on"]
    assert compose["services"]["shop-api"]["environment"] == {"LD_BASE_URI": "http://shop-standin:8080/parts/api"}


def test_a_browser_part_reads_the_added_stand_in_on_the_host_port_ostler_picked(tmp_path: Path) -> None:
    source = DEPENDENCIES + "SITE = Flag('site', ('x', 'y'), {'web': 'LD_CLIENT_URI'})\n"
    root = _stack(tmp_path, dependencies=source, standin=False, web=True, browser=True)
    compose = _compose(commands.cmd_render(root, ["shop"], copy_name="c1"))
    port = compose["services"]["shop-standin"]["ports"][0].split(":")[1]
    assert port.isdigit()
    assert compose["services"]["shop-web"]["environment"] == {"LD_CLIENT_URI": f"http://localhost:{port}/parts/web"}


def test_the_added_stand_in_keeps_the_host_port_its_copy_published_it_on(tmp_path: Path) -> None:
    root = _stack(tmp_path, standin=False)
    copy = runtime.copy_for(root, "c1", None)
    copy.directory.mkdir(parents=True, exist_ok=True)
    addresses.write_books({copy.directory / runtime.ADDRESSES: {"flags": "http://localhost:23456"}})
    compose = _compose(commands.cmd_render(root, ["shop"], copy_name="c1"))
    assert compose["services"]["shop-standin"]["ports"] == ["127.0.0.1:23456:8080"]


def test_a_stack_service_named_standin_beside_added_dependencies_is_refused(tmp_path: Path) -> None:
    root = _stack(tmp_path, standin=False)
    stack = yaml.safe_load((root / "services/shop/ops/stack.yml").read_text(encoding="utf-8"))
    stack["services"]["standin"] = {"about": "other", "define": "services/api.yml.j2"}
    _file(root, "services/shop/ops/stack.yml", yaml.safe_dump(stack))
    outcome = commands.cmd_render(root, ["shop"], copy_name="c1")
    assert not outcome.ok and "service `standin`" in outcome.message


def test_a_template_that_sets_the_injected_key_is_refused(tmp_path: Path) -> None:
    root = _stack(tmp_path, api_env="environment:\n  LD_BASE_URI: http://elsewhere\n")
    outcome = commands.cmd_render(root, ["shop"], copy_name="c1")
    assert not outcome.ok
    assert "api.yml.j2" in outcome.message and "LD_BASE_URI" in outcome.message
    assert "dependencies.py" in outcome.message


def test_a_template_that_sets_the_stand_in_flags_is_refused(tmp_path: Path) -> None:
    root = _stack(tmp_path)
    _file(root, "services/shop/ops/services/standin.yml.j2", "image: x\nenvironment:\n  - STANDIN_FLAGS=[]\n")
    outcome = commands.cmd_render(root, ["shop"], copy_name="c1")
    assert not outcome.ok and "STANDIN_FLAGS" in outcome.message


def test_a_dependencies_file_that_does_not_load_is_a_render_error(tmp_path: Path) -> None:
    outcome = commands.cmd_render(
        _stack(tmp_path, dependencies="raise RuntimeError('boom')\n"), ["shop"], copy_name="c1")
    assert not outcome.ok
    assert "dependencies.py" in outcome.message and "RuntimeError: boom" in outcome.message


def test_loading_leaves_sys_path_and_modules_as_they_were(tmp_path: Path) -> None:
    import sys

    before_path, before_modules = list(sys.path), set(sys.modules)
    _compose(commands.cmd_render(_stack(tmp_path), ["shop"], copy_name="c1"))
    assert sys.path == before_path
    assert not [name for name in set(sys.modules) - before_modules if name.startswith("_ostler_book_")]


def test_a_stack_root_injects_the_flags_of_the_service_book_beside_it(tmp_path: Path) -> None:
    root = tmp_path / "acme"
    (root / ".git").mkdir(parents=True)
    _file(root, "services/shop/service.py", "")
    _file(root, "services/shop/model/dependencies.py", DEPENDENCIES)
    _file(root, "services/ops/services/api.yml.j2", "image: api\n")
    _file(root, "services/ops/services/standin.yml.j2", "build: {{ standin_dir }}\n")
    services = {"api": {"about": "the API", "define": "services/api.yml.j2", "address": "api", "port": 8080,
                        "needs": ["standin"]},
                "standin": {"about": "flags", "define": "services/standin.yml.j2", "address": "flags", "port": 8080}}
    _file(root, "services/ops/stack.yml", yaml.safe_dump({"services": services}))
    compose = _compose(commands.cmd_render(root, ["acme"], copy_name="c1"))
    assert compose["services"]["acme-api"]["environment"] == {"LD_BASE_URI": "http://acme-standin:8080/parts/api"}


def test_a_part_whose_code_runs_in_the_browser_gets_the_stand_in_address_this_machine_publishes(tmp_path: Path) -> None:
    source = DEPENDENCIES + "SITE = Flag('site', ('x', 'y'), {'web': 'LD_CLIENT_URI'})\n"
    root = _stack(tmp_path, dependencies=source, web=True, browser=True)
    compose = _compose(commands.cmd_render(root, ["shop"]))
    assert compose["services"]["shop-web"]["environment"] == {"LD_CLIENT_URI": "http://localhost:18081/parts/web"}
    assert compose["services"]["shop-api"]["environment"] == {"LD_BASE_URI": "http://shop-standin:8080/parts/api"}


def test_a_browser_part_on_a_copy_whose_stand_in_port_is_not_known_yet_is_refused(tmp_path: Path) -> None:
    source = DEPENDENCIES + "SITE = Flag('site', ('x', 'y'), {'web': 'LD_CLIENT_URI'})\n"
    outcome = commands.cmd_render(_stack(tmp_path, dependencies=source, web=True, browser=True), ["shop"], copy_name="c1")
    assert not outcome.ok
    assert "runs in the browser" in outcome.message and "host-port" in outcome.message


def test_a_stack_check_accepts_a_browser_part_that_reads_the_added_stand_in(tmp_path: Path) -> None:
    source = DEPENDENCIES + "SITE = Flag('site', ('x', 'y'), {'web': 'LD_CLIENT_URI'})\n"
    root = _stack(tmp_path, dependencies=source, standin=False, web=True, browser=True)
    problems, _ = commands._check_problems(root, commands.spec.load(root), runtime.run_command)
    assert not [p for p in problems if "runs in the browser" in p]


CLI_BOOK = """from ostler.book import Command, Exit, Lines, Object, Service, Stack


class List(Command):
    does = "List the orders."
    program = "shopctl"
    argv = ("list",)
    args = Object("ListArgs")
    answers = (Exit(0, Lines(), "one line per order"),)


service = Service(name="cli", new_model=object, surface=lambda environment: None, journeys=(),
                  stack=lambda log_dir: Stack((), log_dir), endpoints=(List,))
"""


def _command_book(tmp_path: Path, part: str) -> Path:
    root = _stack(tmp_path, dependencies=None, standin=False)
    for package in ("services", "services/shop", "services/shop/cli"):
        _file(root, f"{package}/__init__.py", "")
    _file(root, "services/shop/cli/service.py", CLI_BOOK)
    _file(root, "services/shop/cli/model/dependencies.py", "from ostler.book.dependencies import HttpService\n\n"
          f"ORDERS = HttpService('orders', settings={{'{part}': 'ORDERS_URL'}})\n")
    return root


def test_a_part_that_is_a_command_books_program_brings_the_stack_up(tmp_path: Path) -> None:
    compose = _compose(commands.cmd_render(_command_book(tmp_path, "shopctl"), ["shop"], copy_name="c1"))
    assert all("ORDERS_URL" not in block.get("environment", {}) for block in compose["services"].values())


def test_a_part_that_is_no_stack_service_and_no_program_is_refused(tmp_path: Path) -> None:
    outcome = commands.cmd_render(_command_book(tmp_path, "shopctx"), ["shop"], copy_name="c1")
    assert not outcome.ok
    assert outcome.message.startswith(str(tmp_path / "acme/services/shop/cli/model/dependencies.py"))
    assert ("names the part `shopctx` for the setting ORDERS_URL of HTTP service `orders`, which is no service in the "
            "shop stack.yml and no CLI program") in outcome.message
