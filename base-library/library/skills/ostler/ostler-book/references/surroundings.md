# Around a service: actors, vendors, infrastructure, and the stack

Files shared across a repository's books live once under `services/<repo>/`.

## Contents

- [Shared version and actors](#shared-version-and-actors)
- [Vendor books](#vendor-books)
- [The infrastructure book](#the-infrastructure-book)
- [The stack](#the-stack)

## Shared version and actors

`shared/__init__.py` pins the repository's format version:

```python
format = 1
```

`shared/actors.py` holds every `Actor` of the repository, importing vendor sign-in operations directly with zero hardcoded emails or credentials:

```python
from ostler.servicebook import Actor, secret
from services.third_party.auth0.api.tokens import SignInWithPassword

reader = Actor(
    "reader",
    about="Somebody of the company who signed in to look at its events.",
    signs_in=SignInWithPassword,
    told={"account": "reader", "password": secret("reader"), "returnSecureToken": True},
)
bus = Actor("bus", about="The company bus, which tells what happens in every service.")
operator = Actor("operator", about="Somebody with a terminal who runs the service's CLI tools.")
```

- `signs_in`: imported vendor `Operation`, or `secret("name")` for a shared bearer token.
- `told`: additional sign-in fields using `secret("name")` and `stack.yml` account keys (never literal emails or passwords). A key the sign-in call takes is sent with it. Any other key stays with the person, so a page can name them, as in `told={"name": "Ann", ...}` for a greeting `Hello {name}`.
- Shared RFC 7807 `Answer` subclasses may sit in `shared/errors.py`. `shared/vendors.py` and `Dependency()` are retired in Format v1.

## Vendor books

A vendor book lives at `services/third_party/<vendor>/` (using a valid Python identifier for `<vendor>`), sets `format=1` and `documentation=(...)` instead of `app=`, and defines typed `Answer` subclasses and `def result(self)` on its operations.

The `address` of its entry names the stack service that stands in for the vendor. When no service does and a page calls the vendor on the web, the address is the vendor's own, such as `Entry("api", "http", address="https://maps.example.com")`. The page's book then names the call in `reads`, and a play no longer reports it as a call the book does not name.

Calling books import vendor operations directly:

```python
from services.third_party.auth0.api.tokens import ReadSigningKeys, SigningKeysReply
```

Use `Call(Op)` for non-branching single-outcome side calls, and `From(Op, Unreachable, sends={...}, collapse={...})` whenever the caller branches on the vendor's response or outage.

## The infrastructure book

The infrastructure book lives at `services/<repo>/infra/` (`format=1`, `app=` pointing at the IaC folder, no entries). Program resources import typed `Entry` objects from sibling `service.py` files for `runs=`, and storage/bus/secret resources grant rights to those program resources in `allows=`:

```python
from ostler.servicebook import Grant, Resource
from services.event_viewer.viewer.service import api_entry, queue_entry

class ViewerApi(Resource):
    """Runs the viewer HTTP API."""
    kind = "program"
    runs = api_entry
    source = "infra/deploy.tf::viewer_api"

class ViewerHandler(Resource):
    """Runs the viewer queue worker."""
    kind = "program"
    runs = queue_entry
    source = "infra/deploy.tf::viewer_handler"

class EventsTable(Resource):
    """Stores every ingested company event."""
    kind = "table"
    allows = (
        Grant(ViewerApi, "query"),
        Grant(ViewerHandler, "put"),
    )
    source = "infra/store.tf::aws_dynamodb_table.events"
```

- `State[Record, Resource]` points at its storage `Resource`.
- Any `Operation` whose action chain reaches a `Resource` declaring `allows` declares `needs = ((EventsTable, "query"),)`. `ostler book check` verifies statically that the program running that operation's `Entry` (or `Command.principal`) holds every required right.
- `Resource.source` holds one root `path::symbol` string.

## The stack

`stack/stack.yml` declares the local test containers, generated secrets, and seeded data.

```yaml
generates: [login, reader, flag-reader]

services:
  aws:
    about: stands in for the bus, the queues, and the table
    address: aws
  infra:
    about: creates the bus, queues, and table as a deployment does
    once: true
    needs: [aws]
    outputs: [EVENTS_QUEUE_URL, EVENTS_TABLE]
  viewer:
    about: the events API
    needs: [infra]
    address: viewer
  evctl:
    about: the operator CLI, run one command at a time
    program: true
    needs: [infra]

queues:
  events-queue:
    through: aws
    at: EVENTS_QUEUE_URL
    message: {id: "{id}", source: "{source}", detail-type: "{type}", detail: "{detail}"}

folders:
  exports:
    of: viewer
    at: "{dir}/exports"
```

- `generates`: ephemeral secrets created for each stack run and injected into templates as `{{ secret["name"] }}`. A page names one with `secret("name")`, and the check refuses a name this list leaves out.
- `address`: name referenced by `Entry(..., address=...)`.
- `folders`: the folders a service writes files in, each the `address` of a `"files"` entry. `of` names the service. `at` is where the folder is: `{dir}` is the folder of the running stack, which a container mounts, and `{home}` is the home of a desktop app's session, which exists once a step has opened the app.
- `once: true`: setup job run to completion before dependent services start; `outputs` lists `NAME=value` keys written to `$STABLEMATE_OUTPUTS`.
- `seeds`: jobs a journey runs with `yield seed("<name>", key=value)`, beside `services`. Each states `why` no step of the book can prepare the same thing. Its template gives `image`, `command` as a list, and `volumes`, and the values of the step reach it as environment variables. A job that fails stops the play. To prepare a folder an app is pointed at, mount a folder under `{dir}`, because a container never sees `{home}`.
- `forwards`: the paths a gateway passes on, each with the address that answers it. `/api: api` sends `/api/items` to `/items` at `api`. `/auth: auth/auth` keeps `/auth` in the path. A page that calls through a gateway needs it, because `run` matches each call to the book of the service that answers. The gateway reaches each service at the address the stack gives it, never at the container's own name. A call that goes straight to the container passes no gate, so `stop` never cuts it and `asked` never counts it.
- `accounts`: the account each role has in the data a service seeds, as `accounts: {customer: dana@example.com}`. The play signs that person in with this email, which reaches the sign-in as `email`, and runs no `made_by`. A role with `fresh=True` takes none.
- `program: true`: CLI container invoked one command at a time.
- `desktop: true`: a desktop app, not a container. Its template gives `command`, `environment` (`{home}` is the session's home folder), `keyring` and `secrets`, and a play launches it in its own desktop session. `build` is the command that compiles the app. The play runs it to its end before the launch, so a cold build never counts as a window that did not open.
- `mobile: true`: an app on an Android phone, not a container. Its template gives `app` (the application id), `apk` (the package to install), `build` when the package must be made first, and `listens`, a map from each port the app calls on the phone's host to the `address` that answers there. An emulator reaches that host as `10.0.2.2`. The play listens on each of those ports, passes every request on to the stack and holds the app to what it asked. Set `ANDROID_SERIAL` when more than one phone is attached. On an emulator, the play skips Chrome's first-run questions and clears Chrome between people, because a company sign-in page keeps its session there. It leaves the browser of a physical phone alone, so play a book with a browser sign-in on an emulator.
- Templates live at `stack/services/<name>.yml.j2` (override with `define:`) and use `{{ repo }}`, `{{ repos["name"] }}` for another repository, `{{ port }}`, `{{ address.x }}`, `{{ output.X }}`, `{{ secret["name"] }}`, and `{{ certificate }}`. Never place real credentials in templates.
- A whole `run` reads what the book's own services and its desktop app printed, and every file the desktop app kept in its home. A secret the stack generated, an account's proof, or a text the play typed into a password field is a `Leaked` finding there, written plain or inside a Basic header. A book states nothing for it.

### Reading what the app sent

A mail, a text message or a webhook leaves the app and answers nothing a journey can see. Let the stand-in that receives it keep what it was sent and answer it on a path of its own, such as `GET /requests` with `{"letters": [{"to": "...", "text": "..."}]}`. The stand-in is then one more `"http"` entry of the book, and an ordinary Endpoint reads it:

```python
service = Service("orders", ..., entries=(
    Entry("api", "http", address="orders"),
    Entry("mailbox", "http", address="mail"),
))

class ReadTheMail(Endpoint):
    """Reads the letters the app sent."""
    entry = "mailbox"
    route = "GET /requests"
    by = buyer
    seen = From(SeeLetters)

    def result(self) -> Answer:
        return Answer(200, letters=self.seen.letters)
```

The app may send after it has answered, so the journey waits for the letter: `mail = yield until(ReadTheMail.by(buyer), lambda answer: answer.letters, within="10 seconds")`. It then asserts what the letter says. A link inside a letter is followed by sending the token it holds to the operation the link opens.
