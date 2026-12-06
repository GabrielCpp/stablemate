"""Shared multi-book fixture for cross-book link, impact, affected, and audit tests."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Iterator

import pytest


def write_file(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.lstrip("\n"), encoding="utf-8")


def reload_services() -> None:
    for name in list(sys.modules):
        if name == "services" or name.startswith("services."):
            del sys.modules[name]


JIRA_BOOK = """
from ostler.book import Answer, Documentation, Endpoint, Environment, Field, Object, Service, Stack, State, Str

class JiraState(State):
    pass

class CreateIssue(Endpoint):
    does = "Create an issue in Jira."
    method = "POST"
    path = "/rest/api/3/issue"
    body = Object("NewIssue", summary=Field(Str(max_len=100)))
    answers = (Answer(201, Object("Issue", key=Field(Str())), "created"),)
    source = ("https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/#create",)

service = Service(
    name="jira-cloud",
    environments={"local": Environment("local", hosts={"jira": "http://127.0.0.1:9999"})},
    default_environment="local",
    new_model=JiraState,
    surface=lambda env: None,
    journeys=(),
    stack=lambda log_dir: Stack((), log_dir),
    endpoints=(CreateIssue,),
    documentation=Documentation(sites=("https://developer.atlassian.com/",)),
)
"""

LD_BOOK = """
from ostler.book import Answer, Documentation, Endpoint, Environment, Field, Object, Service, Stack, State, Str

class LdState(State):
    pass

class EvaluateFlag(Endpoint):
    does = "Evaluate a feature flag."
    method = "GET"
    path = "/sdk/evalx/users/{context}"
    params = Object("EvalParams", context=Field(Str()))
    answers = (Answer(200, Object("EvalBody", value=Field(Str())), "evaluated"),)
    source = ("https://apidocs.launchdarkly.com/tag/Flags#eval",)

service = Service(
    name="launchdarkly",
    environments={"local": Environment("local", hosts={"ld": "http://127.0.0.1:9998"})},
    default_environment="local",
    new_model=LdState,
    surface=lambda env: None,
    journeys=(),
    stack=lambda log_dir: Stack((), log_dir),
    endpoints=(EvaluateFlag,),
    documentation=Documentation(sites=("https://apidocs.launchdarkly.com/",)),
)
"""

BILLING_BOOK = """
from ostler.book import Action, Answer, Code, Endpoint, Environment, Field, HttpService, Object, Request, Rpc, Service, Stack, State, Str

API = HttpService("api", host="api")

class BillingState(State):
    pass

class ChargeAction(Action):
    calls = (Request(API, "GET", "/orders/{orderId}"),)

class CreateInvoice(Endpoint):
    does = "Create an invoice."
    method = "POST"
    path = "/v1/invoices"
    body = Object("InvoiceBody", order_id=Field(Str(max_len=40)))
    answers = (Answer(201, Object("Invoice", id=Field(Str())), "created"),)
    carries = ChargeAction

class QuoteRpc(Rpc):
    does = "Compute a price quote."
    rpc = "billing.Quoter/Quote"
    body = Object("QuoteReq", sku=Field(Str(max_len=20)))
    answers = (Answer(Code.OK, Object("QuoteResp", total=Field(Str())), "quoted"),)

service = Service(
    name="billing",
    environments={"local": Environment("local", hosts={"billing": "http://127.0.0.1:9002"})},
    default_environment="local",
    new_model=BillingState,
    surface=lambda env: None,
    journeys=(),
    stack=lambda log_dir: Stack((), log_dir),
    endpoints=(CreateInvoice, QuoteRpc),
    dependencies=(API,),
)
"""

VAULT_BOOK = """
from ostler.book import Command, Environment, Exit, Field, Flag, Lines, Object, Service, Stack, State, Str

class VaultState(State):
    pass

class ListSecrets(Command):
    does = "List stored secret handles."
    program = "vault"
    argv = ("--plain", "list", Flag("--prefix", "prefix"))
    args = Object("ListArgs", prefix=Field(Str(max_len=40), required=False))
    answers = (Exit(0, Lines(), "listed"),)

service = Service(
    name="vault",
    environments={"local": Environment("local", hosts={})},
    default_environment="local",
    new_model=VaultState,
    surface=lambda env: None,
    journeys=(),
    stack=lambda log_dir: Stack((), log_dir),
    endpoints=(ListSecrets,),
)
"""

RUNNER_BOOK = """
from ostler.book import CliService, Command, Environment, Exit, HttpService, Invoke, Lines, Object, Request, Service, Stack, State

VAULT = CliService("vault", program="vault")
API = HttpService("api", host="api")

class RunnerState(State):
    pass

class RunJob(Command):
    does = "Run a job using vault and api."
    program = "runner"
    argv = ("run",)
    args = Object()
    answers = (Exit(0, Lines(), "ran"),)
    calls = (Invoke(VAULT, "list"), Request(API, "POST", "/orders"))

service = Service(
    name="runner",
    environments={"local": Environment("local", hosts={})},
    default_environment="local",
    new_model=RunnerState,
    surface=lambda env: None,
    journeys=(),
    stack=lambda log_dir: Stack((), log_dir),
    endpoints=(RunJob,),
    dependencies=(VAULT, API),
)
"""

API_BOOK = """
from ostler.book import Action, Answer, Endpoint, Environment, Field, HttpService, Object, Request, RpcCall, Service, Stack, State, Str
from ostler.book.dependencies import Flag as FeatureFlag

BILLING = HttpService("billing", host="billing")
JIRA = HttpService("jira", book="services.third_party.jira_cloud")
NEW_CHECKOUT = FeatureFlag("new-checkout", ("on", "off"), book="services.third_party.launchdarkly")

class ApiState(State):
    pass

class SubmitOrder(Action):
    reads = (NEW_CHECKOUT,)
    calls = (
        Request(BILLING, "POST", "/v1/invoices"),
        RpcCall(BILLING, "billing.Quoter/Quote"),
        Request(JIRA, "POST", "/rest/api/3/issue"),
    )

class CreateOrder(Endpoint):
    does = "Create an order."
    method = "POST"
    path = "/orders"
    body = Object("OrderBody", item=Field(Str(max_len=40)))
    answers = (Answer(201, Object("Order", id=Field(Str())), "created"),)
    carries = SubmitOrder
    source = ("api/orders.go::CreateOrder",)

class ReadOrder(Endpoint):
    does = "Read one order."
    method = "GET"
    path = "/orders/{orderId}"
    params = Object("OrderParams", orderId=Field(Str()))
    answers = (Answer(200, Object("Order", id=Field(Str())), "found"),)
    source = ("api/orders.go::ReadOrder",)

class ListReceivedOrders(Endpoint):
    does = "List received orders."
    method = "GET"
    path = "/orders/received"
    answers = (Answer(200, Object("Orders", count=Field(Str())), "listed"),)

class DownloadOrder(Endpoint):
    does = "Download an order archive."
    method = "GET"
    path = "/orders/{orderId}/download"
    params = Object("DlParams", orderId=Field(Str()))
    answers = (Answer(200, Object("File", name=Field(Str())), "downloaded"),)

service = Service(
    name="api",
    environments={"local": Environment("local", hosts={"api": "http://127.0.0.1:9001"})},
    default_environment="local",
    new_model=ApiState,
    surface=lambda env: None,
    journeys=(),
    stack=lambda log_dir: Stack((), log_dir),
    endpoints=(CreateOrder, ReadOrder, ListReceivedOrders, DownloadOrder),
    dependencies=(BILLING, JIRA, NEW_CHECKOUT),
)
"""

WEB_BOOK = """
from ostler.book import Environment, Interaction, Journey, PageSurface, Route, Router, Screen, Service, Stack, State, request
from ostler.book.screen import Button, Heading

class WebState(State):
    pass

class FrontDoor(Router):
    \"\"\"Routes API calls to api.\"\"\"
    host = "gateway"
    routes = (Route("/api/**", to="api", drops="/api"),)

class WebSurface(PageSurface):
    host = "gateway"

class CheckoutScreen(Screen):
    route = "/checkout"
    name = "Checkout"
    first = True
    root = Heading("checkout-root", "Checkout")
    submit = Button("submit-btn", "Submit")
    sends = (request("POST", "/api/orders"), request("GET", "/api/orders/received"))

class NotFoundScreen(Screen):
    route = "/404"
    name = "Not Found"
    root = Heading("notfound-root", "Not Found")
    sends_none = "static 404 screen"

class PlaceOrder(Interaction):
    screen = CheckoutScreen
    does = "Submit an order from checkout."

class CheckoutJourney(Journey):
    \"\"\"A shopper places an order.\"\"\"
    def steps(self, today):
        yield PlaceOrder()

service = Service(
    name="web",
    environments={"local": Environment("local", hosts={"gateway": "http://127.0.0.1:9000"})},
    default_environment="local",
    languages=("en",),
    new_model=WebState,
    surface=WebSurface,
    journeys=(CheckoutJourney,),
    stack=lambda log_dir: Stack((), log_dir),
    screens=(CheckoutScreen, NotFoundScreen),
    interactions=(PlaceOrder,),
    routers=(FrontDoor,),
)
"""

MOBILE_BOOK = """
from ostler.book import Environment, Interaction, Journey, MobileSurface, Screen, Service, Stack, State, request
from ostler.book.screen import Heading

class MobileState(State):
    pass

class AppSurface(MobileSurface):
    app_id = "com.acme.mobile"
    listens = {19080: "api"}

class OrdersPhoneScreen(Screen):
    name = "Orders"
    first = True
    root = Heading("orders-root", "Orders")
    sends = (request("GET", "/orders/{orderId}"),)

class OpenOrders(Interaction):
    screen = OrdersPhoneScreen
    does = "Open the orders screen."

class MobileOrderJourney(Journey):
    \"\"\"A mobile user views an order.\"\"\"
    def steps(self, today):
        yield OpenOrders()

service = Service(
    name="mobile",
    environments={"local": Environment("local", hosts={"api": "http://127.0.0.1:9001"})},
    default_environment="local",
    languages=("en",),
    new_model=MobileState,
    surface=AppSurface,
    journeys=(MobileOrderJourney,),
    stack=lambda log_dir: Stack((), log_dir),
    screens=(OrdersPhoneScreen,),
    interactions=(OpenOrders,),
)
"""

LEGACY_BOOK = """
from ostler.book import Environment, Service, Stack, State

class LegacyState(State):
    pass

service = Service(
    name="legacy_report",
    environments={"local": Environment("local", hosts={})},
    default_environment="local",
    new_model=LegacyState,
    surface=lambda env: None,
    journeys=(),
    stack=lambda log_dir: Stack((), log_dir),
    standalone="retired archive with no live calls",
)
"""

BOOKS = {
    ("third_party", "jira_cloud"): JIRA_BOOK,
    ("third_party", "launchdarkly"): LD_BOOK,
    ("acme", "billing"): BILLING_BOOK,
    ("acme", "vault"): VAULT_BOOK,
    ("acme", "runner"): RUNNER_BOOK,
    ("acme", "api"): API_BOOK,
    ("acme", "web"): WEB_BOOK,
    ("acme", "mobile"): MOBILE_BOOK,
    ("acme", "legacy_report"): LEGACY_BOOK,
}


def build_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    root = tmp_path / "artifacts"
    root.mkdir()
    for init_dir in (root / "services", root / "services" / "acme", root / "services" / "third_party"):
        write_file(init_dir / "__init__.py", "")
    for (group, name), source in BOOKS.items():
        write_file(root / "services" / group / name / "__init__.py", "")
        write_file(root / "services" / group / name / "service.py", source)
    saved_path = sys.path[:]
    sys.path.insert(0, str(root))
    reload_services()
    importlib.invalidate_caches()
    monkeypatch.chdir(root)
    monkeypatch.setenv("STABLEMATE_ARTIFACTS_DIR", str(root))
    try:
        yield root
    finally:
        sys.path[:] = saved_path
        reload_services()
        importlib.invalidate_caches()
