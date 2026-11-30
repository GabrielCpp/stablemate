# How the services of a product connect

Reached from [../SKILL.md](../SKILL.md) when a page sends a request, when a front door stands
between a page and the service that answers, or when the book is of the platform a product runs
on. It is the reference of a book reached by `platform`. A book states local facts only: what a page asks, what a door hands where, what the platform
holds. Which endpoint of which book answers a request is derived from those facts and never
written. So a service that moves behind another door changes one route, and no caller's book.

## A request a page sends

A screen states each request its page sends, by verb and path as the browser sends it:

```python
class ReportsPage(Screen):
    sends = (request("GET", "/api/projects/{projectId}/reports"), request("POST", "/api/projects/{projectId}/reports"))
```

A list filled by a request states it in `given`, and that request counts too. State the path the
browser sends, prefix included, with a `{name}` for each part that changes. Never state the
service that answers. A screen whose page sends no request states none, and the note `check`
prints for it is declined with that reason.

`sends` alone is read by `check`. With `api` set on a screen the run also watches the page, as
[screens.md](screens.md#how-the-run-judges-a-screen) says.

A page that sends requests to an address other than its own states it once, on the surface:

```python
class DocsWeb(PageSurface):
    host = "docs-web"
    calls = {"/v1": "docs-api"}
```

A key is a path prefix and its value the host that answers there. The longest prefix wins.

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

A request resolves in this order: a `calls` prefix, then the router at the page's host, then the
page's own host.

The run asks the live door where it hands one sample path per route. The surface answers through
one method:

```python
def handed(self, router: type[Router], path: str) -> str:
    return response_headers(self.environment.address(router.host), path).get("x-handed-to", "")
```

It returns the host name the door handed `path` to, read from whatever the door shows: a header
its local stand-in adds, a log line, an admin API. A run plays every router its book registers,
so the surface of a book with a door offers `handed`, a page surface included. A door no
environment of the book deploys is declared `Unseen(FrontDoor, Because.NOT_DEPLOYED, "<why>")`,
and the run lists it as not played.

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

## What `check` says

It fails:

- a request that reaches a host some book covers where no endpoint answers,
- a route to a host nothing in the product has,
- two routers on one host,
- a route an earlier route always takes,
- a runtime with no `host` or `name`, a resource with no `kind` or `name`, and a `sends` with no `to`,
- a grant, a `runs_as` or a `reaches` that names a resource no book of the product registers,
- a name word an environment does not state in `names`,
- two elements of one kind with one name, in one book or across the books of the product,
- an `Unseen` that names a router, runtime or resource the service does not register.

It prints a `NOTE` for requests that reach a host no loaded book has, for requests that stay at
the page's own host where no endpoint answers, for a runtime whose `host` no loaded book has,
and one per screen that states no request.

## Playing and reading back

```bash
ostler book run <module> --only FrontDoor,Assets    # the routes of one door, the grants of one resource
ostler book system <module> [--json]                # every router, runtime, resource and resolved request of the product
ostler book explain <module> <Screen>               # `asks:` each request and the endpoint that answers it
ostler book explain <module> <Endpoint>             # `asked by:` each screen and resource that asks it
ostler book explain <module> <Runtime or Resource>  # its name, grants and what it reaches
ostler book search <term> --kind router|runtime|resource
```

A whole run plays every route and every held kind, and only a whole run judges a held thing no
element states. `--only` with a router, runtime or resource name plays that element alone. The
run's summary ends with `platform: N routes, N resources, N runtimes played, N unplayed, N fail`.

`system` prints one line per fact: `router <book>:<Class> at <host>` with its routes under it,
`runtime <book>:<Class> at <host> (<name>)`, `resource <book>:<Class> <kind> (<name>)`, each with
its `grant` lines, then `link <asker> <VERB> <path> -> <endpoint> through <router> <route>` for
a request an endpoint answers and `open` for one no endpoint answers. `--json` holds the same
under `routers`, `runtimes`, `resources`, `links` and `open`, and names who sends a request in
`asker`.

## A book written before this format

Work through the notes `check` prints. For each screen, read the page's code, state every request
it sends, and run `check` again: a request no endpoint answers is then a finding about one of the
two books. Add the door when the page's host is one. Done is no screen note left that is neither
stated nor declined, and `ostler book system <module>` showing no `open` line for a host a book
covers.
