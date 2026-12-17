# Around a service: actors, vendors, infrastructure and the stack

The files here sit once per repository, beside its books, under `services/<repo>/`. Each
service's book imports from them.

## Contents

- [Actors](#actors)
- [Vendors, flags and calls](#vendors-flags-and-calls)
- [The infrastructure's book](#the-infrastructures-book)
- [The stack](#the-stack)

## Actors

`shared/actors.py` holds every person and program that asks something of the repository's
services. An actor holds no credential.

```python
from ostler.book import Actor, secret
from .vendors import auth0

reader = Actor("reader", about="Somebody of the company who signed in to look at its events.",
               made_by=auth0.new_user, signs_in=auth0.SignInWithPassword,
               told={"client_id": "event-viewer-login", "client_secret": secret("login"),
                     "audience": "event-viewer-api"})
bus = Actor("bus", about="The company bus, which tells what happens in every service.")
operator = Actor("operator", about="Somebody with a terminal and the company's AWS rights, who runs the programs.")
```

- `made_by` is the fixture that makes the account, here one of a vendor's book.
- `signs_in` is the operation that signs the actor in, or a `secret(...)` for a key the stack
  generates.
- `told` holds what the sign-in sends beyond the account's own fields. A secret value is
  always `secret("name")`.
- An actor with no `signs_in` is a program or a system that needs no sign-in.

Each play makes the accounts it needs through `made_by`. A count that depends on an account's
whole history is never asserted, because the account may be shared.

## Vendors, flags and calls

`shared/vendors.py` names every other book the services call.

```python
from ostler.book import Call, Dependency, Flag

auth0 = Dependency("services.third_party.auth0", settings=("AUTH0_DOMAIN",), stood_in_by="sign-in")
launchdarkly = Dependency("services.third_party.launchdarkly", settings=("LD_BASE_URI",),
                          stood_in_by="flags")

show_detail = Flag("show-event-detail", turned_by=launchdarkly.turned_flag)

programs_report = tuple(Call(launchdarkly, each) for each in ("ReportUse", "ReportHealth"))
flags_followed = (Call(launchdarkly, "ReadFlags"),)
pages_report = tuple(Call(launchdarkly, each)
                     for each in ("ReportUseInBrowser", "ReportHealthInBrowser", "ReadGoals",
                                  "ReadFlagsOnceInBrowser"))
```

- `Dependency(book, *, settings, stood_in_by)`: `book` is the vendor's module. `settings` are the
  environment variables that point the service at it. `stood_in_by` is the stack service that
  answers for it in a play.
- `auth0.SignInWithPassword` names an element of that book. `.by(actor)` asks it, and a call
  `auth0.new_user()` runs one of its fixtures.
- `Flag(name, *, turned_by)`: a feature flag, and the fixture that turns it.
- `Call(dependency, operation, *, sends, refused)`: a call a service makes on the way. An
  operation lists its calls in `calls`, and a screen in `reads`. `refused` maps `Unreachable`
  or a status to the answer the service gives then.

A vendor's book lives at `services/third_party/<vendor>/`, passes `documentation=`, and is never
played alone. The stand-in answers each request of the vendor's book in the shape that book
states. A request the stand-in does not answer shows as a finding on the vendor's operation.

## The infrastructure's book

The infrastructure that deploys the services is a service with its own book, `infra/`. Its
`service.py` passes `app=` the infrastructure's code folder and declares no entries. Each
feature folder holds a `resource.py`:

```python
from ostler.book import Grant, Resource
from ..programs.resource import ViewerHandler

class EventsDeadLetters(Resource):
    """Keeps each event the viewer could not store, for somebody to look at."""
    kind = "queue"
    source = "infra/bus.tf::aws_sqs_queue.dead_letter"

class EventsQueue(Resource):
    """Holds each event until the viewer stores it. One failed try puts the event aside."""
    kind = "queue"
    sends_to = {"delivered": ViewerHandler, "failed once": EventsDeadLetters}
    allows = (Grant("events.amazonaws.com", "send"), Grant(ViewerHandler, "receive", "delete"))
    source = "infra/bus.tf::aws_sqs_queue.events"

class CompanyBus(Resource):
    """Carries what happens in every service of the company, and copies all of it to the viewer."""
    kind = "bus"
    sends_to = {"every event": EventsQueue}
    source = "infra/bus.tf::aws_cloudwatch_event_bus.company"
```

- `kind` is what it is: a queue, a table, a bus, a program.
- `runs` names what a program resource runs.
- `sends_to` maps each case to the resource it goes to.
- `allows` lists who may do what, as `Grant(who, *may)`.

A state's `where` points at a resource. A `Heard` names its queue in `comes_from` and `failed`.
An operation names what it must be allowed in `needs`. A play reads no resource. Terraform or
Pulumi creates each one when it applies to the platform or its stand-in, and that apply shows a
resource that is missing or wrong.

## The stack

`stack/stack.yml` lists what a play starts. A stack starts empty.

```yaml
generates: [login, admin-client, admin, flag-keeper, flag-reader]

services:
  aws:
    about: stands in for the bus, the queues, the table and the programs' platform
    address: aws
  infra:
    about: creates the bus, the queues, the table and the roles, as a deployment does
    once: true
    needs: [aws]
    outputs: [EVENTS_QUEUE_URL, EVENTS_TABLE]
  sign-in:
    about: stands in for Auth0, and starts with the project's clients and no person
    address: sign-in
    scheme: https
  flags:
    about: stands in for LaunchDarkly, with every flag off
    address: flags
  viewer:
    about: the events API, started with viewer serve
    needs: [infra, sign-in, flags]
    address: viewer
  handler:
    about: the queue handler, started with viewer handle
    needs: [infra]
    address: events-queue
  web:
    about: the page and the server behind it
    needs: [viewer, sign-in, flags]
    address: web
  evctl:
    about: the operator's program, run one command at a time
    program: true
    needs: [infra, sign-in]

queues:
  events-queue:
    through: aws
    at: EVENTS_QUEUE_URL
    message: {id: "{id}", source: "{source}", detail-type: "{type}", detail: "{detail}"}
```

- `generates` names every secret the run makes when the stack starts. They are gone when it
  stops.
- Each service has `about`, one line on what it is. `address` publishes it under a name an
  `Entry` uses. `scheme: https` serves it through the stack's certificate.
- `once: true` runs it to the end before the others start, as a deployment or a data load.
  `outputs` names the values it writes to the file at `$STABLEMATE_OUTPUTS` as `NAME=value`
  lines, for the others to read. The stack refuses to go on when one is not written.
- `program: true` builds a command-line program that a play runs one command at a time.
- `needs` lists what must be up first.
- `define` names its template, by default `services/<name>.yml.j2`.
- `queues` publishes a queue address. `through` is the service that holds it, `at` the output
  that names it, and `message` the shape a `Heard` element's request takes.

Each template is a compose service, filled in when the stack starts:

```yaml
build: {{ repo }}/viewer
command: [serve]
environment:
  PORT: "{{ port }}"
  AWS_ENDPOINT_URL: {{ address.aws }}
  AWS_REGION: us-east-1
  AWS_ACCESS_KEY_ID: test
  AWS_SECRET_ACCESS_KEY: test
  EVENTS_TABLE: {{ output.EVENTS_TABLE }}
  AUTH0_DOMAIN: {{ address["sign-in"] }}
  SSL_CERT_FILE: /certificate.pem
  LD_SDK_KEY: {{ secret["flag-reader"] }}
  LD_BASE_URI: {{ address.flags }}
volumes:
  - {{ certificate }}:/certificate.pem:ro
```

`{{ repo }}` is the code checkout, `{{ port }}` the port the service listens on,
`{{ address.x }}` another service's address, `{{ output.X }}` what a `once` service printed,
`{{ secret["name"] }}` a generated secret, and `{{ certificate }}` the stack's certificate. A
template holds no real credential. `AWS_ACCESS_KEY_ID: test` is the stand-in's fixed value.
