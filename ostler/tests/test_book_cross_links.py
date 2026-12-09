"""Cross-book link resolution, exact matching, and breaking check rules."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterator, cast

import pytest

from ostler.book import Environment, Service, cli
from ostler.book.systemgraph import answers_path, default_hosts
from tests.cross_book_fixture import build_workspace, reload_services


@pytest.fixture
def multi_book_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    yield from build_workspace(tmp_path, monkeypatch)


def test_exact_segment_matching_prevents_literal_subpath_false_positives():
    assert answers_path("/orders/received", "/orders/received", exact=False) is True
    assert answers_path("/orders/received", "/orders/{orderId}/download", exact=False) is False
    assert answers_path("/todos", "/todos/{id}", exact=False) is True
    assert answers_path("/todos", "/todos/{id}/items", exact=False) is False
    assert answers_path("/todos/**", "/todos/{id}/items", exact=False) is True
    assert answers_path("/v1/invoices", "/v1/invoices", exact=True) is True
    assert answers_path("/v1/invoices", "/v1/invoices/{id}", exact=True) is False


def test_unified_graph_resolves_http_grpc_cmd_flag_mobile_and_third_party(
    multi_book_workspace: Path, capsys: pytest.CaptureFixture[str]
):
    assert cli.main(["system", "services.acme.api", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    edges = {(e["kind"], e["source"], e["target"]) for e in payload["edges"]}
    assert ("http", "services.acme.api:SubmitOrder", "services.acme.billing:CreateInvoice") in edges
    assert ("grpc", "services.acme.api:SubmitOrder", "services.acme.billing:QuoteRpc") in edges
    assert ("http", "services.acme.api:SubmitOrder", "services.third_party.jira_cloud:CreateIssue") in edges
    assert ("flag", "services.acme.api:SubmitOrder", "services.third_party.launchdarkly:EvaluateFlag") in edges
    assert ("cmd", "services.acme.runner:RunJob", "services.acme.vault:ListSecrets") in edges
    assert ("http", "services.acme.runner:RunJob", "services.acme.api:CreateOrder") in edges
    assert ("http", "services.acme.mobile:OrdersPhoneScreen", "services.acme.api:ReadOrder") in edges
    assert ("http", "services.acme.mobile:OrdersPhoneScreen", "services.acme.api:ListReceivedOrders") not in edges
    assert ("http", "services.acme.billing:ChargeAction", "services.acme.api:ReadOrder") in edges
    assert ("http", "services.acme.billing:ChargeAction", "services.acme.api:ListReceivedOrders") not in edges
    assert ("http", "services.acme.web:CheckoutScreen", "services.acme.api:ListReceivedOrders") in edges
    assert ("http", "services.acme.web:CheckoutScreen", "services.acme.api:ReadOrder") not in edges
    assert ("http", "services.acme.web:CheckoutScreen", "services.acme.api:DownloadOrder") not in edges
    assert payload["disconnected"] == []


def test_system_check_passes_when_product_is_connected_and_complete(
    multi_book_workspace: Path, capsys: pytest.CaptureFixture[str]
):
    assert cli.main(["system", "services.acme.api", "--check"]) == 0
    out = capsys.readouterr().out
    assert "system check: ok" in out


def test_check_and_system_check_fail_on_disconnected_book_without_standalone(
    multi_book_workspace: Path, capsys: pytest.CaptureFixture[str]
):
    target = multi_book_workspace / "services" / "acme" / "legacy_report" / "service.py"
    target.write_text(target.read_text().replace('standalone="retired archive with no live calls",', ""), encoding="utf-8")
    reload_services()
    assert cli.main(["system", "services.acme.api", "--check"]) == 1
    out = capsys.readouterr().out
    assert "services.acme.legacy_report" in out and "disconnected" in out
    assert cli.main(["check", "services.acme.legacy_report"]) == 1
    assert "disconnected" in capsys.readouterr().out


def test_check_fails_on_broken_declared_http_and_kind_mismatch_cmd(
    multi_book_workspace: Path, capsys: pytest.CaptureFixture[str]
):
    api_file = multi_book_workspace / "services" / "acme" / "api" / "service.py"
    api_file.write_text(
        api_file.read_text().replace('Request(BILLING, "POST", "/v1/invoices")', 'Request(BILLING, "GET", "/v1/ghost")'),
        encoding="utf-8",
    )
    runner_file = multi_book_workspace / "services" / "acme" / "runner" / "service.py"
    runner_file.write_text(
        runner_file.read_text().replace(
            'VAULT = CliService("vault", program="vault")',
            'VAULT = CliService("vault", program="vault", book="services.acme.billing")',
        ),
        encoding="utf-8",
    )
    reload_services()
    assert cli.main(["check", "services.acme.api"]) == 1
    assert "/v1/ghost" in capsys.readouterr().out
    assert cli.main(["check", "services.acme.runner"]) == 1
    assert "different kind" in capsys.readouterr().out


def test_check_fails_on_quiet_screen_until_sends_none_is_set(
    multi_book_workspace: Path, capsys: pytest.CaptureFixture[str]
):
    web_file = multi_book_workspace / "services" / "acme" / "web" / "service.py"
    web_file.write_text(web_file.read_text().replace('    sends_none = "static 404 screen"\n', ""), encoding="utf-8")
    reload_services()
    assert cli.main(["check", "services.acme.web"]) == 1
    out = capsys.readouterr().out
    assert "screen NotFoundScreen" in out and "sends_none" in out


def test_explain_prints_outgoing_and_incoming_cross_book_calls(
    multi_book_workspace: Path, capsys: pytest.CaptureFixture[str]
):
    assert cli.main(["explain", "services.acme.api", "CreateOrder"]) == 0
    out = capsys.readouterr().out
    assert "calls:" in out
    assert "services.acme.billing:CreateInvoice" in out
    assert "services.third_party.jira_cloud:CreateIssue" in out
    assert "called by:" in out
    assert "services.acme.runner:RunJob" in out
    assert cli.main(["explain", "services.acme.vault", "ListSecrets"]) == 0
    out_vault = capsys.readouterr().out
    assert "called by:" in out_vault
    assert "services.acme.runner:RunJob" in out_vault


def _vendor(name: str) -> Service[Any]:
    cloud = Environment("cloud", {"api": "http://api.test", "auth": "http://auth.test", "media": "http://media.test"})
    return cast("Service[Any]", SimpleNamespace(name=name, environments={"cloud": cloud}, default_environment="cloud"))


def test_an_endpoint_that_names_no_host_answers_at_every_host_of_a_book_without_pages():
    assert default_hosts(_vendor("vendor")) == ("api", "auth", "media")


def test_an_endpoint_that_names_no_host_answers_at_the_host_named_after_its_book():
    assert default_hosts(_vendor("auth")) == ("auth",)
