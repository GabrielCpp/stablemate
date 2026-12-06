"""Cross-book QA impact analysis, git-diff affected propagation, and upgrade audit."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Iterator

import pytest

from ostler.book import cli
from tests.cross_book_fixture import build_workspace, reload_services, write_file


@pytest.fixture
def multi_book_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    yield from build_workspace(tmp_path, monkeypatch)


def test_impact_computes_exact_third_party_qa_surface_without_false_positives(
    multi_book_workspace: Path, capsys: pytest.CaptureFixture[str]
):
    assert cli.main(["system", "services.third_party.jira_cloud", "--impact", "CreateIssue", "--json"]) == 0
    said = json.loads(capsys.readouterr().out)
    upstream_books = {entry["book"]: entry for entry in said["upstream"]}
    assert set(upstream_books) == {"services.acme.api", "services.acme.web", "services.acme.runner"}
    assert "PlaceOrder" in upstream_books["services.acme.web"]["only"]
    assert upstream_books["services.acme.web"]["command"] == "ostler book run services.acme.web --only PlaceOrder"
    assert upstream_books["services.acme.runner"]["only"] == ["RunJob"]


def test_impact_terminates_cleanly_on_mutual_service_cycle(
    multi_book_workspace: Path, capsys: pytest.CaptureFixture[str]
):
    billing_file = multi_book_workspace / "services" / "acme" / "billing" / "service.py"
    billing_file.write_text(
        billing_file.read_text().replace('Request(API, "GET", "/orders/{orderId}")', 'Request(API, "POST", "/orders")'),
        encoding="utf-8",
    )
    reload_services()
    assert cli.main(["system", "services.acme.billing", "--impact", "CreateInvoice", "--json"]) == 0
    said = json.loads(capsys.readouterr().out)
    upstream_books = {entry["book"]: entry for entry in said["upstream"]}
    assert {"services.acme.api", "services.acme.web", "services.acme.runner"} <= set(upstream_books)
    assert "services.third_party.jira_cloud" in {d["book"] for d in said["downstream"]}
    assert "services.third_party.launchdarkly" in {d["book"] for d in said["downstream"]}


GLOBEX_PORTAL_BOOK = """
from ostler.book import Action, Answer, Endpoint, Environment, Field, HttpService, Object, RpcCall, Service, Stack, State, Str

QUOTER = HttpService("quoter", book="services.acme.billing")

class PortalState(State):
    pass

class PriceAction(Action):
    calls = (RpcCall(QUOTER, "billing.Quoter/Quote"),)

class ShowPrice(Endpoint):
    does = "Show a price from the acme quoter."
    method = "GET"
    path = "/price"
    answers = (Answer(200, Object("Price", total=Field(Str())), "priced"),)
    carries = PriceAction

service = Service(
    name="portal",
    environments={"local": Environment("local", hosts={"portal": "http://127.0.0.1:9100"})},
    default_environment="local",
    new_model=PortalState,
    surface=lambda env: None,
    journeys=(),
    stack=lambda log_dir: Stack((), log_dir),
    endpoints=(ShowPrice,),
    dependencies=(QUOTER,),
)
"""


def test_impact_from_a_product_book_reaches_callers_in_another_product(
    multi_book_workspace: Path, capsys: pytest.CaptureFixture[str]
):
    write_file(multi_book_workspace / "services" / "globex" / "__init__.py", "")
    write_file(multi_book_workspace / "services" / "globex" / "portal" / "__init__.py", "")
    write_file(multi_book_workspace / "services" / "globex" / "portal" / "service.py", GLOBEX_PORTAL_BOOK)
    reload_services()
    assert cli.main(["system", "services.acme.billing", "--impact", "QuoteRpc", "--json"]) == 0
    said = json.loads(capsys.readouterr().out)
    upstream_books = {entry["book"]: entry for entry in said["upstream"]}
    assert upstream_books["services.globex.portal"]["only"] == ["ShowPrice"]
    assert "services.acme.api" in upstream_books


def test_impact_rejects_unknown_element_with_exit_2(
    multi_book_workspace: Path, capsys: pytest.CaptureFixture[str]
):
    assert cli.main(["system", "services.acme.api", "--impact", "DoesNotExist"]) == 2
    assert "DoesNotExist" in capsys.readouterr().err


def test_affected_propagates_git_diff_to_dependent_books(
    multi_book_workspace: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    app_repo = tmp_path / "acme_code"
    (app_repo / "api").mkdir(parents=True)
    write_file(
        app_repo / "api" / "orders.go",
        """
package api

func CreateOrder() string {
    return "v1"
}

func ReadOrder() string {
    return "ok"
}
""",
    )
    subprocess.run(["git", "-C", str(app_repo), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(app_repo), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(app_repo), "config", "user.name", "Test"], check=True)
    subprocess.run(["git", "-C", str(app_repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(app_repo), "commit", "-q", "-m", "initial"], check=True)
    base = subprocess.run(["git", "-C", str(app_repo), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    write_file(
        app_repo / "api" / "orders.go",
        """
package api

func CreateOrder() string {
    return "v2"
}

func ReadOrder() string {
    return "ok"
}
""",
    )
    api_file = multi_book_workspace / "services" / "acme" / "api" / "service.py"
    api_file.write_text(
        api_file.read_text()
        .replace(
            "dependencies=(BILLING, JIRA, NEW_CHECKOUT),",
            'dependencies=(BILLING, JIRA, NEW_CHECKOUT),\n    app=App(roots=("api",), verified="VERIFIED"),',
        )
        .replace("from ostler.book import ", "from ostler.book import App, "),
        encoding="utf-8",
    )
    reload_services()
    out_dir = tmp_path / "affected_out"
    code = cli.main(["affected", "services.acme.api", "--app", str(app_repo), "--since", base, "--out", str(out_dir)])
    assert code == 0
    stdout = capsys.readouterr().out
    assert "dependent books" in stdout
    assert "services.acme.web" in stdout
    data = json.loads((out_dir / "api-affected.json").read_text(encoding="utf-8"))
    assert not any("dependent books" in item for item in data["not_computed"])
    dep_map = {d["book"]: d for d in data["dependent_books"]}
    assert "services.acme.web" in dep_map
    assert "services.acme.runner" in dep_map
    assert "PlaceOrder" in dep_map["services.acme.web"]["only"]


def test_audit_discovers_quiet_screens_disconnected_books_and_code_calls(
    multi_book_workspace: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    web_file = multi_book_workspace / "services" / "acme" / "web" / "service.py"
    web_file.write_text(web_file.read_text().replace('    sends_none = "static 404 screen"\n', ""), encoding="utf-8")
    legacy_file = multi_book_workspace / "services" / "acme" / "legacy_report" / "service.py"
    legacy_file.write_text(legacy_file.read_text().replace('standalone="retired archive with no live calls",', ""), encoding="utf-8")
    code_root = tmp_path / "code"
    write_file(
        code_root / "api" / "stripe_client.go",
        """
package api
import "github.com/stripe/stripe-go/v79"
""",
    )
    write_file(
        code_root / "tools" / "helper.py",
        """
import subprocess
def run():
    subprocess.run(["vault", "list"])
""",
    )
    reload_services()
    assert cli.main(["system", "services.acme.api", "--audit", "--app", str(code_root), "--json"]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert any(item["target"] == "services.third_party.stripe" for item in plan["third_party_books"])
    assert any(item["source"] == "NotFoundScreen" for item in plan["quiet_screens"])
    assert any(item["book"] == "services.acme.legacy_report" for item in plan["disconnected_books"])
    assert plan["total"] >= 3
