# The book's stack: `stack.yml`

A book that boots something says what it is made of in one file, `stack.yml`, in the `stack/`
folder beside its service book, at `services/<book>/stack/stack.yml`. The stack root is
`services/stack/stack.yml` beside the code, or `services/<repo>/stack/stack.yml` in the
artifacts folder. A folder named `ops/` is still read in either place. The root is also a book, and takes the repository's name in lowercase.
A command started for a code repository loads the stack roots of the repositories it knows, which are the repository itself or the members of its workspace, so two unrelated products in one artifacts folder never see each other's stacks. Started in the artifacts folder, every stack root loads.

`ostler env` reads every book's file together and runs the product on this machine from them,
one compose project per copy. The file replaces a hand-kept compose file, the make targets that
start it and the proxy config beside it. Those become templates the file names.

## What the file says

```yaml
default-fixtures: [schema]
services:
  web:
    about: the browser app, built from this checkout
    define: services/web.yml.j2
    needs: [api:api, api:provision]
  gateway:
    about: the proxy a browser opens
    define: services/gateway.yml.j2
    files:
      Caddyfile: services/Caddyfile.j2
    needs: [web]
    address: gateway
    port: 80
    host-port: 8443
```

| key | where | what it says |
| --- | --- | --- |
| `services` | book | one entry per service this book defines, named in lowercase letters, digits and `-` |
| `secrets` | root | the one source of `${VAR}` values: `file:` a dotenv file, `decrypt:` a command whose stdout is dotenv, or `saddlebag:` the `key=value` tags that select secrets in saddlebag. `file:` is a path under the book root, or `repo://<name>/<path>` for a dotenv file in the checkout of the code repository `<name>`; in a linked worktree that lacks the ignored file, the main checkout's file is read. Valid only in the stack root |
| `needs` | book | the books whose every service this book's services need. They come up first, and a cycle across books is refused |
| `reaches` | book | the books, or `book:name` services, a play of this book reaches that its own services do not need to start. A bring-up of the book (not of one `book:name`) brings them up too. It adds no start order and no cycle. A play that reaches a service its own services do not need goes here, never in `needs` |
| `default-fixtures` | book | the fixture sets loaded when a bring-up names none |
| `device` | book | the steps that boot a device and install the app before a mobile book plays, in order. Each step is `name`, `run`, an optional `working-directory` resolved against the repo root (`repo://` allowed) an optional `timeout` in seconds and an optional `undo`, a shell command that `ostler env down` runs, last step first, to put back what the step changed (a global HTTP proxy, say). A failing `undo` is logged and skipped. A step runs with the copy's `STABLEMATE_LEASE` and `STABLEMATE_ADDRESS_BOOK`, so `ostler env address NAME` in it names the run's copy |
| `phone` | book | the app a mobile book plays and how to put it on a phone: `app-id`, the `ports` the app calls on the host, and `android:` or `ios:` or both, each with `app` (the built file), `build`, an optional `working-directory` and `timeout`. `android:` takes an `emulator` AVD and `ios:` a `simulator` name to boot when no phone is attached, and `ios:` a `device-app` for a physical iPhone. See [Phones](#phones) |
| `about` | service | one line on what the service is, required. `ostler env ls` shows it |
| `define` | service | the template that renders to this service's compose block |
| `needs` | service | the services that must be up first. `name` is this book's, `book:name` another book's |
| `once` | service | `true` for a job that runs to completion, such as a migration. What needs it waits for it to exit 0, and so does `up` before it reports the copy up |
| `outputs` | service | for a `once` job, the environment names it writes to `$STABLEMATE_OUTPUTS`. The services that need the job read them as `${NAME}` |
| `files` | service | files placed in the service's folder of the copy, target to source. A `.j2` source is rendered, any other file is copied byte for byte, a folder is walked |
| `fixtures` | service | fixture sets by name, each a list of files the service loads. A fixture file must exist only when its set is loaded, so a set no bring-up names may point at a file this checkout lacks, such as a database dump kept out of git. A path sits beside the book's `stack/` folder, or is `repo://<name>/<path>` for a file in the checkout of the code repository `<name>`, and an unknown name is an error that lists the known ones. In a git worktree, a fixture file absent there is read from the main checkout |
| `address` | service | the name a run reads this service's URL by, the same name a QA plan writes as `{gateway}` |
| `port` | service | the container port the address publishes. An address needs one |
| `host-port` | service | the host port the shared copy keeps. Every other copy takes a free one |
| `scheme` | service | the address's URL scheme, `http` unless stated |
| `browser` | service | `true` when the service's code runs in the reader's browser. A stand-in address ostler writes into its settings is then the one this machine publishes, and a copy with no host port known before bring-up is refused |
| `host` | service | the host name the address's URL carries, `localhost` unless stated. A name under `.localhost` reaches this machine, so an app that reads its tenant from the host name is played at its own |

Paths are read from the folder the file sits in, which is `stack/`. `ostler env schema` prints a
JSON Schema for the file, for an editor to validate it with. It comes from the same key table as
the rows above.

## Phones

A mobile book names its app under `phone:`, and the bring-up of its stack puts the app on a phone
before any play. The coder workflow's stack step does the same under the run's lease.

```yaml
phone:
  app-id: com.acme.app
  ports: [19080, 19099]
  android:
    build: flutter build apk --debug --dart-define=API_HOST=$STABLEMATE_PHONE_HOST
    app: build/app/outputs/flutter-apk/app-debug.apk
    working-directory: repo://mobile-app
    emulator: Pixel_7_API_34
  ios:
    build: flutter build ios --simulator --debug --dart-define=API_HOST=$STABLEMATE_PHONE_HOST
    app: build/ios/iphonesimulator/Runner.app
    device-app: build/ios/iphoneos/Runner.app
    simulator: iPhone 15
```

The bring-up picks one phone among those attached and for which the book builds:

- A physical phone comes before an emulator or a simulator.
- Android comes before iOS, and the lower id comes first.
- With no phone attached, it boots the `emulator` AVD, else the `simulator` on macOS.

Physical Android phones are listed by `adb devices`, physical iPhones by `xcrun devicectl`,
and booted simulators by `xcrun simctl`. The bring-up then runs `build` with these variables set,
installs `app`, and opens each port:

| variable | what it holds |
| --- | --- |
| `STABLEMATE_PHONE` | the chosen phone's serial or udid |
| `STABLEMATE_PHONE_PLATFORM` | `android` or `ios` |
| `STABLEMATE_PHONE_KIND` | `physical` or `virtual` |
| `STABLEMATE_PHONE_HOST` | the host the app calls the stack at: `localhost`, or this machine's LAN address on a physical iPhone |
| `ANDROID_SERIAL` | the serial, on Android |

On Android `adb reverse` maps each port on the phone to the same port on this machine, so the
app calls `localhost` on an emulator and on a USB phone alike. An iOS simulator shares this
machine's network. A physical iPhone calls the LAN address, so what listens on a port must bind
every interface.

The bring-up records the choice as `phone.json` beside the copy's address book. Maestro flows,
the resident reader and the book's `device:` steps then drive that phone. A book play through
`ostler book run` drives the chosen Android phone, and an attached Android device when the
bring-up chose an iPhone. A QA plan whose target drives the other platform is blocked. Recording the screen of a physical iPhone is unsupported,
so its plays set `recording: {required: false}`.

## What `stack/` is for

A book's `stack/` folder holds everything it takes to run the book on a machine: `stack.yml`, the
templates and plain files it places.
Nothing in `stack/` is product. The stack root, `services/stack/stack.yml` beside the code or
`services/<repo>/stack/stack.yml` in the artifacts folder, is the file of a
one-book repo as well.

## One service, one book

A service another book uses is defined once, in the book that owns it, and named in the other
book's `needs:`. The web book does not copy the api's database. It needs `api:db`, and a
bring-up of both books starts the database once. Two books defining the same template, or two
services publishing the same address, are refused.

## Templates

A `define` template renders to one compose service block. It sees these values:

| value | what it holds |
| --- | --- |
| `copy` | the copy's name: `shared`, or the run's lease |
| `project` | the compose project, `<repo>-<copy>` |
| `shared` | `true` for the shared copy |
| `repo` | the checkout root, for a build context or a bind mount |
| `repos` | the workspace's repositories by member name, `{{ repos["todo-api"] }}` being the folder of `todo-api`, for a build context in a book kept in the artifacts folder; empty outside a workspace |
| `ops_dir` | the folder `stack.yml` sits in |
| `dir` | this service's folder in the copy, where its `files` land |
| `env_dir` | the copy's folder |
| `fixtures` | the files of the chosen fixture sets this service declares, each with `path` and `name` |
| `fixture_sets` | the names of the fixture sets the bring-up loads, in order, whether or not this service declares them |
| `service('book:name')` | another service's host name inside the copy |

```yaml
image: caddy:2
volumes:
  - {{ dir }}/Caddyfile:/etc/caddy/Caddyfile:ro
  - data:/data
environment:
  UPSTREAM: http://{{ service('web') }}:5173
  API_KEY: ${GATEWAY_API_KEY}
```

ostler writes `depends_on`, `ports` and `container_name` from the file, so a template that sets
one is refused. A named volume such as `data` above becomes the copy's own. A `${VAR}` value
comes from the stack root's one secret source. A secret value is never written into a template or a fixture.

A template names a host from `service(...)` and never as a literal, because each copy has its
own. A dependency with a `healthcheck` is waited for until healthy, so a service that clients
reach before it is ready declares one. A service with no `healthcheck` is waited for until its
published port accepts a TCP connection, and `up` fails naming the service if it never does.

## Files

`files:` maps a target to a source. The target is a path inside the service's folder of the copy,
so an absolute target or one with `..` is an error. The source is read from `stack/` and must exist.

- A source ending in `.j2` is rendered with Jinja and written under the target name as given.
- Any other file is copied byte for byte, so an executable bit survives and a literal `{{ }}`
  stays as it is.
- A source folder is walked. Each file lands at `target/<relative path>`. A `.j2` file in it is
  rendered and loses its `.j2` suffix, and every other file is copied.

A service builds from the checkout with its Dockerfile in the copy. A `Dockerfile.dockerignore`
beside the Dockerfile applies to the build:

```yaml
build:
  context: {{ repo }}
  dockerfile: {{ dir }}/Dockerfile
```

```yaml
files:
  Dockerfile: images/web.Dockerfile.j2
  Dockerfile.dockerignore: images/web.dockerignore
```

## Secrets

One repo has one secret source, named in the stack root, `services/stack/stack.yml` beside the code or
`services/<repo>/stack/stack.yml` in the artifacts folder. A
`secrets:` key in any other book's file is an error.

```yaml
secrets:
  file: .env
```

```yaml
secrets:
  decrypt: sops --decrypt services/stack/secrets.enc.env
```

```yaml
secrets:
  saddlebag: environment=local
```

- `file:` is a dotenv file, read from the repo root. Compose reads it in place, so ostler makes
  no copy of it. In a git worktree, a file absent there is read from the main checkout.
- `decrypt:` is a shell command, run with `sh -c` from the repo root. Its stdout is dotenv. ostler
  runs it once per `up` and writes the output to `secrets/stack.env` in the copy, mode `0600`.
  A failure is reported by exit code and the last five lines of stderr. The output is never
  printed or logged. `down` deletes the file.
- `saddlebag:` is one or more `key=value` tags separated by spaces. ostler asks
  `saddlebag list --tag <k=v> --json` for the matching secrets and takes each one's `var` as a
  name the source defines. Every `docker compose` command for the copy then runs under
  `saddlebag exec --tag <k=v> --`, so compose reads the values from its own process environment
  and no secrets file is written. A matching secret with no `var` fails `check` and `up` by name.

The copy's manifest records the env files and the `saddlebag exec` prefix `up` used, so
`ostler env compose` runs the same way.

Every `$NAME`, `${NAME}` and `${NAME:?msg}` a rendered template uses must be a name the source defines, or a job it needs writes.
`$NAME` without braces is checked too. `${NAME:-default}` has a default and is not checked, nor
are the other default and alternative forms, `${NAME-x}`, `${NAME:+x}` and `${NAME+x}`. `$$` is
an escape, so `$$NAME` and `$${NAME}` are literal text. `ostler env up` fails
before docker runs, and `ostler env check` fails too, each naming the missing name and its
service. Neither prints a value. The check reads names only, so a `KEY=value` line gives it `KEY`.

## Job outputs

A `once` job that declares `outputs:` hands values to the services that need it. A job is a
container the template defines, so ostler adds no tool-specific key or code. Pulumi and Terraform
are two examples of what such a job runs.

```yaml
services:
  infra:
    about: creates the upload bucket
    once: true
    outputs: [UPLOAD_BUCKET]
    define: services/infra.yml.j2
  api:
    about: the HTTP API, built from this checkout
    needs: [infra]
    define: services/api.yml.j2
```

```yaml
image: example.com/infra-tool:1
command: ["sh", "-c", "create-bucket && echo UPLOAD_BUCKET=$(bucket-name) >> $STABLEMATE_OUTPUTS"]
```

ostler mounts a folder of the copy into the job and sets `STABLEMATE_OUTPUTS` to the path of the
file the job writes `KEY=value` lines to, one line per name. A template that sets the variable
itself is an error. The job must write every name it declares, or `up` fails and names the job
and each name it left out. A service reads a name as `${NAME}`, and the name check allows the
outputs of every job in its needs, so `api` above may use `${UPLOAD_BUCKET}`.

An `up` that holds such a job runs compose twice on one project. The first run brings up only
the job and what it needs, and waits for it to exit 0. ostler reads its file and writes the
values to `secrets/outputs.env` in the copy, mode `0600`, then deletes the raw file. The second
run brings up the whole copy with that file as an env file. The services that need the job stay
down until the second run. Compose starts the job a second time in that run, so a job with
outputs must be safe to run twice, as every `once` job already must be. An `up` with no job
outputs runs compose once.

## Copies

Each run that holds a lease brings up its own copy, with its own volumes and ports. The shared
copy is the one a person runs by hand, and keeps each `host-port`.

```bash
timeout 60 ostler env check
timeout 900 ostler env up web --copy story-12
timeout 30 ostler env address gateway --copy story-12
timeout 30 ostler env ls
timeout 120 ostler env down --copy story-12
timeout 900 ostler env reset --copy story-12
```

`ostler env ls` prints each book's services, one line each: the reference, its `about`, the
address and host port it publishes, and the copies that run it. A copy docker does not report as
running shows its status in parentheses. It exits 1 when the stack files have errors, after it
lists the services that did load. `--json` keeps the `copies` rows and adds a `services` list.

A QA run needs none of these by hand. `ostler env up --copy story-12` brings the book up
from its `stack.yml` as that copy, and the coder workflow does the same under the run's lease.
A call without a lease takes the shared copy.

Each bring-up of a copy that is already up does the same work:

- It holds what this `up` names and what that needs, plus every service an earlier `up`
  started from a book this one does not name. So `ostler env up web` and then
  `ostler env up docs` leave both books running in one copy. A service of a named book that
  this `up` leaves out is removed. From the repo root, `up` with no target names every book,
  so `timeout 900 ostler env up --copy "$STABLEMATE_LEASE"` rebuilds the whole run's copy.
- It keeps the fixture sets the copy loaded for the services it carries over, when no
  `--fixtures` is given. A database the first `up` filled with `--fixtures prod-copy` keeps
  that data through a second `up` that names another book. `--fixtures` replaces the list for
  every service in the copy.
- It rebuilds every built image from the checkout, through Docker's build cache, so an edit
  reaches the copy on the next `up`. A service whose image or block changed is recreated.
- It starts every `once` job again, so a job such as a migration or a seed is idempotent.
- It keeps the copy's volumes. `ostler env up --fresh` drops them first, so the fixtures load
  again.

`ostler env reset --copy story-12` returns a copy to the data it started with. It reads the copy's
`copy.json` and does what `up --fresh` does for its recorded targets and fixture sets, so it takes no
target. It keeps the copy's `holder`, `started_by` and `worktree`. It is refused for a copy that was
never brought up and for a copy another live process holds, since it would pull the data from under
that process's play. The process that holds the copy, as `$STABLEMATE_LEASE_HOLDER` names it, may
reset it. A reset keeps the copy's addresses: it publishes each service on the host port the copy
had, and fails when that port is taken instead of taking another.

`ostler env down` and `ostler env down --copy` drop the copy's volumes with it.
`ostler env down --keep-data` keeps them for the next `up`.

A fixture or a step that runs a command inside a service reaches it through `ostler env
compose`. The copy defaults to `$STABLEMATE_LEASE`, so the same line serves every run. Compose
names each service `<book>-<service>`:

```bash
timeout 60 ostler env compose -- exec -T api-db mysql -e 'select 1'
timeout 30 ostler env compose -- ps --format '{{.Service}} {{.Name}}'
```

A container's name is `<repo>-<copy>-<book>-<service>-1`. It starts with the repository's
main checkout directory name, which a `git worktree` of the repository shares, so a `docker ps` filter on the lease alone finds it only unanchored. With the books in the artifacts folder the name is the code repository's, or its workspace's in a workspace run, and the artifacts folder's own name only when the command starts there.

A run killed before its teardown does not leave its copy up for good. The next leased bring-up
on the machine tears down every copy whose run is gone, and says which. A copy brought up by
hand, outside any run, has no holder and stays until `ostler env down` removes it.

Each copy's `copy.json` records the `worktree` its `up` ran from and `used_at`, the time of its
last use. `ostler env up`, `ostler book run` and `ostler qa run` against a copy refresh
`used_at`. A copy made before these fields existed is never orphaned and never idle.
`started_by` names the run that brought the copy up from stopped, and stays empty for a hand
start. The coder workflow's end of run tears down the shared copy only when it started it.
A running copy whose starter is dead, as after a resumed run, is adopted by the next `up` that holds it.
The run clears its `holder` at its end, so a copy a person keeps using is not reclaimed.

A copy is orphaned when its worktree is no directory and `git worktree list` of its repo does
not list it. A copy whose repo is missing, or whose worktree's parent directory is missing, is
not orphaned. A copy is idle when `used_at` is more than 24 hours old and its holder is absent
or dead.

```bash
timeout 30 ostler env ls --all
timeout 600 ostler env prune --dry-run
timeout 600 ostler env prune
```

`ostler env ls --all` lists every copy on the machine, of any repo: repo, copy, worktree,
running or stopped, age since `rendered_at`, time since `used_at`, and the mark `orphaned` or
`idle`. It takes `--json`.
`ostler env prune` tears down every orphaned copy and drops its data, and stops every idle
running copy and keeps its data. It prints one line per copy it acts on, or `nothing to prune`.
`--dry-run` prints the same lines and acts on nothing. `--json` prints the rows.
Every leased bring-up also prunes, after it reclaims the copies whose run is gone, and never
touches the copy it brings up.
