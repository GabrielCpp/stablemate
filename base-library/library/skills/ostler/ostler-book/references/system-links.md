# How the services of a product connect

Reached from [../SKILL.md](../SKILL.md) whenever a book connects to another service book or
third-party book: screen requests, front doors, mobile `listens`, backend-to-backend HTTP or gRPC
calls, CLI-to-CLI calls, feature-flag links, third-party books under `services/third_party/`,
platform books, QA impact analysis, or backfilling existing books into a connected graph.

Every book states local facts only: what a screen sends, what a door routes, what an action or
command calls, what a platform holds. `ostler` assembles those declarations offline into one
`DependencyGraph` across the product and every referenced third-party or cross-repo book, so moving
a service behind another door changes one route and no caller's book.

## A request a page or mobile screen sends

A screen states each request it sends, by verb and path as the client sends it:

```python
class CheckoutScreen(Screen):
    sends = (request("POST", "/api/orders"), request("GET", "/api/orders/received"))
```

A list filled by a request states it in `given`, and that request counts too. State the path the
client sends, prefix included, with `{name}` for each dynamic segment. Never state the answering
service on the screen.

A screen that sends no request declares `sends_none` with a concrete reason instead of leaving
`sends` empty:

```python
class NotFoundScreen(Screen):
    route = "/404"
    sends_none = "static 404 screen"
```

`ostler book check` fails (exit 1) on any screen that sets neither `sends` nor `sends_none`.

`sends` alone is read by `check`. With `api` set on a screen the run also watches the page, as
[screens.md](screens.md#how-the-run-judges-a-screen) says.

### Routing screen requests (`calls`, `listens`, `Router`)

- **Web `PageSurface.calls`:** A page that calls another host states the prefix map once on its
  surface. Longest prefix wins:

  ```python
  class DocsWeb(PageSurface):
      host = "docs-web"
      calls = {"/v1": "docs-api"}
  ```

- **Mobile `MobileSurface.listens`:** A mobile surface that records traffic on a single host via
  `listens = {19080: "api"}` resolves its screen `sends` against that host automatically.
- **Desktop `DesktopSurface.calls`:** A desktop surface names its hosts in `calls`, as a page does.
  The run places each plain HTTP host `calls` names as the address of a recording proxy, so a list
  stated with `request(...)` reads the app's own call. The proxy is gone when the play ends.
- **Front door `Router`:** See [A front door](#a-front-door) below.

A screen ask resolves in this order: a `calls` prefix, then a single-host `MobileSurface.listens`,
then a `Router` at the page's host, then the page's own host.

### Path matching rules

- **Exact segments for backend `Request` calls:** Segment counts must match, with `{param}`
  matching any segment in the declared endpoint. A `{param}` in the caller matches only a `{param}`
  in the target endpoint, never a literal segment.
- **Exact or trailing `{param}` for screen asks:** A screen ask `GET /todos` matches both `/todos`
  and `/todos/{id}`, never extra literal subpaths such as `/todos/{id}/download`.
- **Literal specificity:** When both a literal route (`/orders/received`) and a parameterized route
  (`/orders/{orderId}`) exist on the same host, `GET /orders/received` resolves only to the literal
  route.
- **Explicit prefix wildcard:** End an ask path with `/**` (for example `request("GET", "/v1/pages/**")`)
  when a screen intentionally covers every route under a prefix.

## A front door

A front door is one public address that hands each path to a service: a hosting rewrite, a
gateway, a proxy. It is a `Router`, one module `routers.py` with an `ALL`, registered as
`routers=` on the `Service`:

```python
class FrontDoor(Router):
    """The pages and every request they send go to one address. The door hands an API path to the api without its
    `/api` prefix and the rest to the server of the web app."""

    host = "gateway"
    routes = (
        Route("/api/**", to="api", drops="/api"),
        Route("**", to="web"),
    )
    source = ("web/hosting.json",)
```

- `host` is the environment host the door answers at. A page whose surface has that `host` sends
  its requests through the door.
- Routes are read in order and the first match wins, as the platform reads them. `**` stands for
  any rest of a path.
- `to` is the host of the service handed the path: the word its endpoints, its pages or its
  runtime use.
- `drops` is a prefix the door's path has and the answering book's path lacks. State it whichever
  side strips it, because no call from outside can tell.
- A door goes in the book of the app whose pages it fronts. One door, one book.

The run asks the live door where it hands one sample path per route through `handed`:

```python
def handed(self, router: type[Router], path: str) -> str:
    return response_headers(self.environment.address(router.host), path).get("x-handed-to", "")
```

A door no environment of the book deploys is declared `Unseen(FrontDoor, Because.NOT_DEPLOYED, "<why>")`,
and the run lists it as not played.

## Backend-to-backend HTTP and gRPC calls

Declare each outbound HTTP or gRPC service as an `HttpService` in `Service.dependencies`, then list
each call in `Action.calls` or `Endpoint.calls` using `Request` (HTTP) or `RpcCall` (gRPC):

```python
from ostler.book import Action, Endpoint, HttpService, Request, RpcCall, Service

BILLING = HttpService("billing", host="billing")
JIRA = HttpService("jira", book="services.third_party.jira_cloud")

class SubmitOrder(Action):
    calls = (
        Request(BILLING, "POST", "/v1/invoices"),
        RpcCall(BILLING, "billing.Quoter/Quote"),
        Request(JIRA, "POST", "/rest/api/3/issue"),
    )

service = Service(..., dependencies=(BILLING, JIRA))
```

- **Same-product target:** Set `host="<target-host>"` on `HttpService` (matching the target book's
  endpoint host or default environment host), or omit `host` when `name` already matches it.
- **Third-party or cross-repo target:** Set `book="services.<group>.<name>"` on `HttpService`.
- **Link-only dependencies:** An `HttpService` declared with `book=` or `host=` and no `settings`
  (or whose `host` is already in the environment's `hosts`) does not require a `StandIn` binding in
  `Environment.services`.
- **gRPC call format:** `RpcCall(service, "package.Service/Method")` matches an `Rpc` endpoint with
  the exact `rpc` string.

## CLI-to-CLI calls

Declare each invoked CLI tool as a `CliService` in `Service.dependencies`, and declare each
subcommand invocation with `Invoke` in `Command.calls` or `Action.calls`:

```python
from ostler.book import CliService, Command, Invoke, Service

VAULT = CliService("vault", program="vault", book="services.acme.vault")

class RunJob(Command):
    program = "runner"
    argv = ("run",)
    calls = (Invoke(VAULT, "list"),)

service = Service(..., dependencies=(VAULT,))
```

- `program` defaults to `name` when omitted.
- `book` is optional for a CLI book inside the same product (resolved by `Command.program`) and
  required when targeting a CLI book in another repository.
- `Invoke(cli, *words)` matches any `Command` with the same `program` whose literal `argv` words
  or non-flag subcommand words (ignoring leading `-` flags) equal `words`.

## Feature-flag links

Import feature `Flag` from `ostler.book.dependencies` (top-level `ostler.book.Flag` is the CLI
argument token) and pass `book=` pointing at the flag vendor book:

```python
from ostler.book.dependencies import Flag as FeatureFlag

NEW_CHECKOUT = FeatureFlag(
    "new-checkout",
    ("on", "off"),
    book="services.third_party.launchdarkly",
)

class SubmitOrder(Action):
    reads = (NEW_CHECKOUT,)
```

Register `NEW_CHECKOUT` in `Service.dependencies`. Every action or screen listing it in `reads`
creates a `flag` edge to the target vendor book's operations.

## Third-party vendor books

Third-party books model only the external operations your product calls. They declare
`documentation=Documentation(sites=(...))` and omit `app`, so `check`, `system`, and `--impact` run
offline with no vendor code repository:

```python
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
```

Two locations are valid under the book root:

- **Shared across products:** `services/third_party/<vendor>/` (module
  `services.third_party.<vendor>`, for example `services.third_party.launchdarkly`,
  `services.third_party.jira_cloud`). Use underscores in `<vendor>` so Python imports stay clean.
- **Product-local vendor contract:** `services/<repo>/<vendor>/` (for example a vendor book with
  product-specific local fake fixtures).

Books under `services.third_party.` must declare `documentation=Documentation(...)`; omitting it
fails `check`.

## Standalone books

A retired service or genuinely isolated CLI that has no cross-book callers or dependencies declares
`standalone` on its `Service`:

```python
service = Service(
    name="legacy_report",
    ...,
    standalone="retired archive with no live calls",
)
```

Setting `standalone` opts the book out of product graph connectivity checks.

## The platform book

Where each service runs, what the platform holds for the product and who may use it go in a book
of their own, named for the infrastructure program it is read from. It has no endpoint, screen,
journey or model. It registers `runtimes=` and `resources=`, and its surface extends
`PlatformSurface`.

```python
class ApiAccount(Resource):
    """The identity the api runs as."""
    kind = "account"
    name = "api-{stage}@{project}.iam.example.com"
    source = ("infra/src/accounts.ts",)

class Assets(Resource):
    """Every file a user uploads."""
    kind = "bucket"
    name = "acme-assets-{stage}"
    grants = (Grant(ApiAccount, "roles/storage.objectAdmin"), Grant(DocsAccount, "roles/storage.objectViewer", within="docs/"))
    source = ("infra/src/buckets.ts",)

class Api(Runtime):
    """The unit that runs the api."""
    host = "api"
    name = "api-{stage}"
    runs_as = ApiAccount
    grants = (Grant("allUsers", "roles/run.invoker"),)
    reaches = (Assets,)
    source = ("infra/src/services.ts",)
```

- `kind` is the platform's word for what is held: bucket, account, secret, schedule, database.
- `name` is the platform name. A `{word}` in it is a word that changes with the environment, and
  each `Environment` states its words in `names=`.
- A `Grant` says who may do what, in the platform's role word. `who` is a resource of the book or
  the platform's own word. `within` limits the grant to a part of the resource.
- A `Runtime`'s `host` is the service name its book's endpoints or pages use. `runs_as` is the
  account it runs as, `grants` who may call it, `reaches` the resources its configuration names.
- A resource that sends a request on its own, as a schedule does, states it in `sends` with the
  host in `to`. It resolves like a page's request.
- State what the program writes. A setting no field carries stays out of the book.

The surface reads the live platform, one kind at a time:

```python
class LocalPlatform(PlatformSurface):
    def held(self, kind: str) -> Mapping[str, Held]:
        ...
```

`held(kind)` returns everything of that kind the platform holds, by platform name, each as a
`Held`: its `grants` as `(who, may, within)`, and for a runtime the account in `runs_as` and the
platform names of what it `reaches`. A resource that sends requests answers them in `asks` as
`(verb, path)`. The runtimes are asked as `held("runtime")`. `self.read(host, path)` asks the
platform over HTTP. The run compares both ways: a stated element or grant the platform lacks
fails, and so does a held name or grant no element states.

An element the local platform never holds is declared `Unseen` with `Because.NOT_DEPLOYED` and
the reason. `Unseen` takes a router, a runtime or a resource the service registers. The run
lists it as not played, and fails it the day the platform holds it. A whole run asks `held` only
for a kind with at least one element not declared unseen, so a surface answers no kind its
platform cannot show.

## What `check` and `system --check` say

Both `ostler book check <module>` (scoped to `<module>`) and `ostler book system <module> --check`
(across the whole product graph) exit 1 on broken or incomplete cross-book links.

**Blocking integrity findings (stop both `check` and `run`):**

- a declared `Request`, `RpcCall`, `Invoke`, `Flag`, or screen ask targeting a missing `book=` or
  a missing operation on a known host/book,
- a cross-kind mismatch (for example `Invoke` targeting an HTTP-only book or `Request` targeting a
  CLI-only book),
- a book under `services.third_party.` that omits `documentation=Documentation(...)`,
- a route to a host no loaded book holds, two routers on one host, or a shadowed route,
- a sibling product book that fails to import (reported by `system --check`),
- platform book faults (missing `host`/`name`/`kind`/`to`, unknown grant/reaches resource, missing
  environment `names`, duplicate platform names, unregistered `Unseen`).

**Completeness and connectivity findings (fail `check` and `system --check` with exit 1, while
still letting `ostler book run` replay journeys during migration):**

- a screen that declares neither `sends` nor `sends_none`,
- a screen ask that stays on the page's own host or reaches an unknown host with no `calls`,
  `listens`, or `Router`,
- an `HttpService` or `CliService` in `dependencies` whose target host/program no loaded book
  serves,
- a non-standalone product book disconnected from the main product component, or an unreferenced
  product-local third-party book.

## Playing, reading back, and QA surface

```bash
ostler book run <module> --only FrontDoor,Assets        # the routes of one door, the grants of one resource
ostler book system <module> [--json]                    # routers, runtimes, resources, HTTP/gRPC/CMD/flag/event/foreign links, open calls, disconnected books
ostler book system <module> --check                     # verify the entire product graph; prints `system check: ok` (exit 0) or findings (exit 1)
ostler book system <module> --impact [Element ...] [--json]  # cycle-safe upstream QA surface (elements, --only, journeys, shortest paths, `ostler book run` commands) and downstream dependencies
ostler book system <module> --audit [--app <root>] [--json]  # ordered migration checklist of missing third-party books, open asks, quiet screens, undeclared source calls, and disconnected books
ostler book affected <module> --app <root> [--since <rev>]   # diff-driven plays for `<module>` plus `dependent_books` across upstream consumer books
ostler book explain <module> <Screen|Endpoint|Command|Action|Runtime|Resource>  # `asks:`, `asked by:`, `calls:`, `called by:`
ostler book search <term> --kind router|runtime|resource
```

- `ostler book system <module> --json` keeps `routers`, `runtimes`, `resources`, `links`, and
  `open`, and adds `edges` (all typed cross-book edges), `books` (`module`, `kind`, `standalone`,
  `connected`), and `disconnected`.
- `ostler book system <third-party-book> --impact <Endpoint>` works offline with no `--app`: it
  reverse-discovers every product book referencing that third-party book and lists every transitive
  upstream screen, CLI, and runnable `ostler book run` command.
- `ostler book affected` populates `dependent_books` in `<service>-affected.json` and prints each
  impacted consumer book with its dependency path and `ostler book run` command.

## Backfilling a product written before this format

Follow these five steps to upgrade an existing product's books to a connected graph:

1. **Open a book branch and audit.** Run `ostler book branch` in the code repository, then run
   `ostler book system <entry-book> --audit --app <code-root>`. Review the five numbered sections:
   third-party books to create, open asks, quiet screens, undeclared source calls, and disconnected
   books.
2. **Create missing third-party books.** For each external vendor your code calls (feature flags,
   auth, payments, issue trackers), author `services/third_party/<vendor>/` (shared) or
   `services/<repo>/<vendor>/` (product-local) with `Documentation(sites=(...))` and only the
   operations your product uses.
3. **Wire UI screens and front doors.** For every screen listed under quiet screens or open asks,
   read its page code, add `sends = (request(...),)` for real requests or `sends_none = "<reason>"`
   for static/error screens, and fix `PageSurface.calls`, `MobileSurface.listens`, or `Router`
   until zero open asks remain.
4. **Wire backend, CLI, and flag links.** Register `HttpService`, `CliService`, and feature `Flag`
   in `Service.dependencies` and declare `Request`, `RpcCall`, `Invoke` in `calls` and flags in
   `reads`.
5. **Opt out standalone books and run the gate.** Set `standalone = "<reason>"` on retired or
   genuinely isolated books. Done is `ostler book system <entry-book> --check` printing
   `system check: ok` (exit 0), every book passing `ostler book check`, and
   `ostler book system <entry-book> --impact <Element>` returning the expected upstream consumers.

For large products, `workhorse-okf-book run catch_up` automatically files every book whose
`ostler book check` is red (quiet screens, open asks, disconnected books) and works through them in
batches. Create any missing `services/third_party/<vendor>/` books first, or author a missing
product service book with `workhorse-okf-book run python_book` before wiring links to it.
