---
name: saddlebag
description: "saddlebag holds test logins, tokens, TOTP and SSH keys. Load before typing a password, hunting test credentials, asking for a login, reading or changing a `.env`, when a command needs a secret, when `git push` or `ssh` says permission denied, when adding or removing a machine, or when its guard denied a call."
tags: [cli, tests, qa]
---

# Operating saddlebag

saddlebag holds the secrets a run needs and delivers each one to the place that consumes
it. The value goes into a browser field, an Android field or a child process's environment. It never
comes back to the caller, so it never reaches your transcript. Every move below keeps it
that way: **the value travels to its consumer, and you handle names, tags and
descriptions.**

`saddlebag --help` and `saddlebag <verb> --help` are the flag reference. This skill
covers what `--help` cannot tell you: which verb fits the job, the conventions the tags
follow, and what each error asks of you.

## Where the secrets are

A secret lives in one of two stores, and every verb works the same over either:

- **The OS keyring** of the machine you run on. This is the default when nothing else
  is set up: no server, no token, one process per command. Values sit in the keyring
  (Secret Service on Linux, Keychain on macOS) and the metadata `list` reads sits in a
  catalogue file under the stablemate state dir.
- **A Vault behind `saddlebag serve`**, for a store shared by a team, a container or
  several machines. One daemon process holds the Vault token and talks to Vault. Every
  other verb is a client of it over a unix socket.

A command takes the daemon when `SADDLEBAG_BACKEND=daemon` or `SADDLEBAG_SOCKET` is
set, when `backend = "daemon"` sits under `[saddlebag]` in the shared stablemate
`config.toml`, or when a daemon answers on the default socket. Otherwise it takes the
keyring. `saddlebag doctor` prints `backend:` and `route:`, so never guess.

The daemon and its token are the operator's. They start it in their own terminal:

```bash
export VAULT_ADDR=http://127.0.0.1:8200
printf '%s' "$TOKEN" | saddlebag serve                # token for this run
printf '%s' "$TOKEN" | saddlebag serve --keep-token   # store it in the OS keyring, once
saddlebag serve                                       # later runs read the kept token
```

`serve --store keyring` is another process: it answers SSH from the keyring and serves no
command. `device add` starts it at sign-in, so leave it running.

Keep your hands off the token and anything that holds it: `VAULT_TOKEN`,
`~/.vault-token`, the kept keyring item, the socket protocol. `serve` refuses to start
with `VAULT_TOKEN` set, and `doctor` warns when `~/.vault-token` exists or the token
comes from a file, because any process of this user can read either one.

The keyring is the operator's session too. A verb that says the keyring is locked or
absent is running headless or over SSH, and its line says what the operator does:
unlock it, or start a daemon. Unlocking takes their login password, which is theirs to
type, so hand them the line and wait.

`saddlebag doctor` is the health check. It exits 0 when the store is reachable, every
secret has a stored value and `serve` offers any SSH key kept. Otherwise it exits 1 and names what is missing.

## Find the secret by its tags

Tags are `key=value` pairs, and they are the whole query vocabulary. Two conventions
carry meaning across tools:

- `environment=<slug>` names the environment a secret belongs to. The stack's
  `secrets: saddlebag:` query and `saddlebag exec --tag` find the same secrets.
- `role=<name>` separates the identities within one environment (`role=admin`,
  `role=user`).

```bash
saddlebag tags                                        # every pair in use
saddlebag list --tag environment=staging --tag role=admin
saddlebag list --tag environment=staging --json       # name, username, description, var, tags, fields
```

`list` matches secrets that carry **every** tag you pass. Choose between candidates by
their `description`, which exists for exactly this. The username is metadata and may
print. `fields` says which values are stored (`password`, `totp`, `ssh-key`), never what they are.

## Sign in to a page: `fill`

`fill` types one value into one field of a page in a browser that exposes a DevTools
port on loopback. The browser must be one you can also drive, so you can click the
submit button afterwards. Either start it with a debug port and connect your browser
tooling to that endpoint over CDP, or launch it from your tooling with
`--remote-debugging-port=9222`.

```bash
saddlebag fill admin_login --field username --selector "#login_field" --url-contains example.com
saddlebag fill admin_login --field password --selector "#password"    --url-contains example.com
saddlebag fill admin_login --field totp     --selector "#app_totp"    --url-contains example.com
```

- `--url-contains` picks the tab. It must match exactly one open page. The error lists
  the open URLs when it matches none or several, so narrow it and retry.
- `--field totp` types a code computed from the stored seed. When fewer than five
  seconds remain in the current 30-second window, `fill` waits for the next one, so
  the code survives your submit click. `--min-seconds N` changes that margin.
- The reply carries the selector, the URL, the length the field holds after the insert
  and, for a TOTP code, how many seconds it stays valid. A field that is still empty is
  an error. A length that differs from the value's only logs a warning on the daemon:
  the field may mask, truncate or reformat what it was given.
- `--cdp URL` overrides the daemon's endpoint. Only a loopback endpoint is accepted,
  because a DevTools port is unauthenticated.

Confirm the sign-in by what the page shows next, through your browser tooling. The
field's value is the one thing on that page you leave unread.

## Sign in to an Android app: `type`

`type` types one value into the field that has focus on an Android device or emulator.
Drive the screen with your usual tool, such as Maestro, and let `type` carry the value:
tap the field, run `type`, then tap submit.

```bash
saddlebag type admin_login --field username --device emulator-5554
saddlebag type admin_login --field password --device emulator-5554
saddlebag type admin_login --field totp     --device emulator-5554
```

- `--device` takes an adb serial. Leave it out when exactly one device is ready. USB
  devices and emulators work. A device attached over the network is refused.
- `--field password` is the default. It goes only into a field the device marks as a
  password field. A username, a TOTP code or `meta.KEY` goes into any focused field.
- The reply carries the character count, the serial, the package and the field id.
  Confirm the sign-in by what the app shows next.
- Keep the value out of Maestro. Maestro writes the text of `inputText` in the clear to
  its logs, so `saddlebag exec -- maestro test` with a secret in `inputText` leaves it on
  disk.
- A plain field holds its text in the clear, so avoid reading the screen while a secret
  sits in one. Any screen read returns it. A password field reads back as bullets.
- The value shows in the device's own process list for the moments it is being typed.
  Use a device you trust.
- iOS has no such verb.

## Run a command with secrets: `exec`

`exec` asks the daemon for the values and puts them in the command's environment. The
command reads the values itself.

```bash
saddlebag exec --tag environment=local -- docker compose up -d
saddlebag exec --env API_TOKEN=ci_bot --env BOT_USER=ci_bot.username -- make smoke
saddlebag exec --tag environment=local --env OTP=admin_login.totp -- ./scripts/e2e
```

- `--tag` binds every matching secret's `var` to its password. A matching secret with
  no `var` is an error that names it. Two secrets filling the same `var` is also an
  error.
- `--env VAR=NAME[.field]` binds one variable explicitly. The field is `password`
  (the default), `username` or `totp`.
- The command runs with your privileges. In your tool call its output reaches you with
  each secret value replaced by `[REDACTED]`, as written and as compose, a URL or JSON
  escapes it. A value under 8 characters is not masked, and `exec` warns with its
  variable name. Pick a command that consumes the variable: a test runner, a
  migration, `docker compose`. The mask catches a mistake, not every path out: a
  command that encodes the value or writes it to a file still leaks it, so a command
  whose job is to show its environment stays out of `exec`.

## Log in with SSH: `device`

`git push` and `ssh` need no saddlebag command around them. On a machine set up with
`device add`, SSH asks `saddlebag serve` for the signature, and no person is asked.

When a login says permission denied:

1. Run `saddlebag doctor` on that machine. For containers, run
   `docker exec saddlebag saddlebag doctor`.
2. Do what its warning says. A key or a `serve` that is missing asks for
   `saddlebag device add HOST` again. A locked keyring asks the operator to sign in at the
   machine.
3. Run the login again.

Agents have one SSH key of their own, which `device add` makes and each machine's keyring
keeps. The operator's own key is theirs alone. It logs in to a new machine once, and you
never read it, copy it or store it.

The operator asks for a machine to be added or removed, and you run the command, from a
machine that keeps the agents' key. They approve the SSH login to a new machine, and
GitHub's page the first time.

```bash
saddlebag device add HOST             # an SSH name or user@address that accepts their SSH login
saddlebag device add --here           # the machine you run on
saddlebag device remove HOST          # they still have it
saddlebag device remove HOST --lost   # it is gone: replaces the key on GitHub and everywhere else
```

- `add` ends with real logins and exits 0 only when they pass. Running it again is safe.
- `add` stops when this machine does not keep the agents' key, and names the machines that
  may. Run the command it prints on one of them.
- Run `--lost` only when the operator says the machine is lost. GitHub asks them once in the
  browser. Report every machine and server the command names, because the old key still
  works there.
- For a store that no `device add` reaches, `saddlebag secret set NAME --new-key` makes a key
  there and prints its public line.

saddlebag's README holds the setup for agents in containers, under "SSH for containers".

## Read or change a dotenv without reading its secrets: `env`

A `.env` file mixes literals with secrets, and reading it whole puts every value in your
transcript. The `env` verbs read it for you and keep the secret values out of the
output. `FILE` is a path, or `-` for stdin.

```bash
saddlebag env show .env              # the file, each secret value replaced by [REDACTED]
saddlebag env keys .env              # one key per line, the secret ones marked with their rule
saddlebag env classify .env --json   # {"file", "verdicts": [{"key", "secret", "rule"}]}
```

A line is secret by one of four rules, and `keys` and `classify` name the rule:
`held-value` (the store already holds that value), `url-userinfo` (a URL carrying
`user:password@`), `token-shape` (a vendor prefix such as `sk-`, `ghp_`, `AKIA`,
`xoxb-`, `glpat-`, or a PEM block) and `key-name` (the name says so: `TOKEN`, `SECRET`,
`PASSWORD`, `API_KEY` and their kin, except `PUBLIC`). A literal the rules miss is read
in the clear, so look at `keys` before `show` on a file you did not write.

`env import` moves chosen keys into the store, one record per key, without printing a
value:

```bash
saddlebag env import .env --keys DATABASE_URL,STRIPE_KEY --tag environment=local --prefix local-
```

Each record takes the key as its `var`, the tags you pass, and the name
`<prefix><key lowercased, _ to ->`, so `STRIPE_KEY` becomes `local-stripe-key`. It
prints `stored STRIPE_KEY as local-stripe-key` per key. A key the file lacks, or one with
an empty value, stops it before anything is written.

`env set` changes a literal, such as a port, a host or a feature flag, without opening
the file:

```bash
saddlebag env set .env APP_PORT 9090   # prints `set APP_PORT in .env`, or `added` for a new key
```

It keeps every other line as it was and quotes the value when it must. It refuses a key
whose current line or new value is secret by the four rules above, and writes nothing.
A secret is the operator's to change: store it with `saddlebag secret` and run the
consumer under `exec --env KEY=NAME`, or ask the operator to edit the file.

A whole store moves as one `*.saddlebag.json` file. The operator writes it with
`saddlebag export FILE.saddlebag.json`, which runs only from their own terminal, and the
guard denies your read of it. You may load one with
`saddlebag import FILE [--replace]`: it prints `imported NAME` per secret and never a
value. A name already in the store stops it before any write unless `--replace` is given.

## An ostler stack

A repo's `services/stack/stack.yml` names one secret source. With saddlebag it is a
tag query:

```yaml
secrets:
  saddlebag: environment=local
```

ostler then runs `saddlebag list --tag environment=local --json`, checks each secret's
`var` against the `${VAR}` references in the rendered compose file, and runs every
`docker compose` command under `saddlebag exec`. No `stack.env` is written. A variable
the compose file references and no secret fills fails `ostler env check` with the
variable's name. The fix is a secret with that `var` and that tag, registered as below.

## The guard

`saddlebag guard --hook` is a Claude Code PreToolUse hook. It denies a read of `.env` and
its variants (`.env.example` and the like excepted), private keys and `id_*` files,
`.netrc`, `.npmrc`, `.pypirc`, `.git-credentials`, `.vault-token`, `~/.aws/credentials`
and `~/.docker/config.json`, and a `*.saddlebag.json` export, through the file tools or a shell
reader such as `cat`, `grep`, `sed`, `source` or `python`. Its denial names the saddlebag
line that gets the same job done. It watches Read, Grep and Bash. A write through
Write or Edit passes, so change a dotenv literal with `env set`.

The guard refuses nothing else. A dump of the environment, `/proc/<pid>/environ` or a
secret manager's read passes, and its output lands in your transcript. Keep those
out yourself: pipe a manager's read into `saddlebag secret set NAME`, and print one
variable by name with `printenv NAME`.

A command that starts with `saddlebag exec` passes whole. The operator installs it once:

```bash
saddlebag guard install --user      # ~/.claude/settings.json
saddlebag guard install --project   # ./.claude/settings.json
```

A denial is not a wall. Run the line it names: `saddlebag env show` or `env keys` to read
a dotenv, `env set` to change a literal in it, `secret set NAME < FILE` then `exec --env` for a key file.

## A workflow node

A node that needs a secret wraps its command in `exec` and passes it through
`run_tool`. The secret stays out of the node's return value, its checkpoint and its
telemetry, because the node only ever holds the command line.

```python
run_tool(
    ["saddlebag", "exec", "--tag", f"environment={environment}", "--", "make", "seed"],
    check=True,
    logger=logger,
)
```

## A run in a container

The daemon, the browser and its debug port stay on the host. The container gets the
socket and its path, and nothing else:

```bash
docker run -v "$SADDLEBAG_SOCKET:/run/saddlebag.sock" -e SADDLEBAG_SOCKET=/run/saddlebag.sock ...
```

The client finds the socket at `$SADDLEBAG_SOCKET`, else `$XDG_RUNTIME_DIR/saddlebag.sock`,
else the OS runtime directory.

## Register a secret

You may create a secret's metadata. The value comes from the operator.

```bash
saddlebag secret create api_db --var POSTGRES_PASSWORD \
  --tag environment=local --description "The local stack's database password"
saddlebag secret create admin_login --username admin --meta phone=+15555550100 \
  --tag environment=local --tag role=admin --description "The seeded admin account"
```

`--meta K=V` is printable metadata: a phone number, a role, an account id. It prints
with `list --json`, and `exec --env VAR=NAME.meta.KEY` binds it. `secret meta` and
`secret unmeta` change it later.

Then hand the operator the line that stores it, which reads the value on stdin:

```bash
saddlebag secret set api_db                  # password
saddlebag secret set admin_login --field totp  # the TOTP enrolment seed
```

When the value is one the project generates for a local stack, such as a database
password, you may generate it and pipe it straight into `secret set` in the same
command, so it never prints:

```bash
openssl rand -hex 24 | saddlebag secret set api_db
```

A value that belongs to a real account comes from the
operator, typed into their own terminal.

`secret edit NAME --username U` changes the username after creation. `--description` and
`--var` work the same way, and an empty value clears the field. The values stay as they
were. `secret tag` / `untag NAME K=V...` adjust tags. `secret unset NAME --field F` forgets
one value. `secret remove NAME` deletes the secret and every value it holds. Removal is
permanent, so ask the operator before you run it.

## Errors and what they ask

| Message | Do this |
| --- | --- |
| `no saddlebag daemon on <path>` | The route is the daemon by setting or by `SADDLEBAG_SOCKET`, and nothing answers. Ask the operator to start `saddlebag serve`, or to drop the setting so the keyring is used. In a container, check the socket mount and `SADDLEBAG_SOCKET`. |
| `the OS keyring is locked. ...` | Headless or over SSH. The operator unlocks it (the desktop prompt, or `gnome-keyring-daemon --unlock` fed their login password) or starts a daemon and sets `SADDLEBAG_BACKEND=daemon`. Not yours to do. |
| `no OS keyring on this session: ...` | No Secret Service and no Keychain here. Ask the operator for a desktop session, or a daemon with `SADDLEBAG_BACKEND=daemon`. |
| `the Keychain refused this interpreter (<path>) for <name>` | macOS. The operator answers Always Allow in the Keychain prompt, or runs the quoted `security add-generic-password -T` line. `doctor` prints the interpreter path. |
| `something listens on <path> but does not answer saddlebag ping` | Another process owns the socket path. Ask the operator to stop it or to point `SADDLEBAG_SOCKET` elsewhere. |
| `unknown SADDLEBAG_BACKEND '<x>'` / `unknown backend '<x>' in [saddlebag] of <path>` | The value is `keyring` or `daemon`. Fix the variable or the config key. |
| `no Vault token: pipe one to saddlebag serve, ...` | `serve` found no token. Operator-only: hand them the line as printed. |
| `warning: the catalogue lists a value for <name>/<field> that the keyring no longer holds` | The item was deleted in the keyring UI. Hand the operator the `secret set` line for that field. |
| `<name> has no <field>. Store one with: ...` | Hand the operator the quoted `secret set` line. |
| `<name> has another SSH key. Pass --replace ...` | The operator decides whether the new key takes its place. |
| `HOST does not keep the key your agents use, ...` | Run the `device add` it prints on a machine it names. Add `--lost` only when the operator says that machine is gone. |
| `no serve answers SSH here. ...` | Run `saddlebag device add` for that machine again, or have the operator sign in at it. |
| `no such secret: <name>` | `saddlebag list` with the environment's tags, and pick by description. |
| `no secret carries all of those tags` | `saddlebag tags` shows the pairs in use. Drop or correct a tag. |
| `<name> matches the tags but has no var to fill` | Bind it with `--env VAR=<name>`, or narrow the tags so it does not match. |
| `<a> and <b> both fill <VAR>` | Narrow the tags, or bind one of them explicitly with `--env`. |
| `no open page's URL contains ...` / `N pages match ...` | Pick a `--url-contains` that matches exactly one of the listed URLs. |
| `the browser has no inspectable pages open` | Open the page first, in the browser that owns the debug port. |
| `no element matches <selector> on that page` | Read the page's structure through your browser tooling and pick the input's selector. |
| `<selector> matches a <tag>, which cannot hold typed text` | Point the selector at the `<input>` itself, not its wrapper or label. |
| `no editable field has focus` | `type` found nothing to type into. Tap the field with your device tooling, then retry. |
| `the focused field <id> in <package> is not a password field` | The focus is on the wrong field, or the app does not mark its password field. Tap the right one. A field the app does not mark is the operator's call: nothing here overrides the refusal. |
| `the field holds <n> characters after typing <m>` | It held text already, or it dropped or changed characters. Clear the field with your device tooling, then retry. |
| `the focus moved while typing` | The value may have reached another field. Read the screen before you retry, and tell the operator if it landed somewhere visible. |
| `the value holds something the device's input command would drop or change` | Nothing was typed, and `type` cannot deliver this value. Tell the operator, who decides whether to change the secret. |
| `<n> devices are ready` / `no device is ready` / `<serial> is not a ready device` | The line lists what is attached and each state. Pick a serial with `--device`, or ask the operator to accept the debugging prompt on an `unauthorized` device. |
| `<serial> is attached over the network` | `type` refuses it. Attach the device over USB or use an emulator. |
| `adb was not found` | Put the platform-tools on PATH or set `ANDROID_HOME` where saddlebag runs. On the daemon route that is the daemon's environment. |
| `<serial> did not return its screen` | The device is asleep, locked or still booting. Wake it, then retry. |
| `<selector> is still empty after the insert` | The field is read-only or the page re-rendered it. Wait for the form to settle, then fill again. |
| `<path> holds secrets. Read it masked: ...` (guard) | A dotenv. Run the `saddlebag env show` or `env keys` line it names. |
| `<path> holds secrets. Store it: ...` (guard) | A key or credentials file. Hand the operator the `secret set NAME < <path>` line, then run the consumer under `exec --env`. |
| `<file> has no <KEY>` / `<KEY> has an empty value in <file>` | `env import` stopped before any write. Fix `--keys` or the file. |
| `<KEY> is secret (<rule>); env set writes literals only` | Nothing was written. Store the secret and use `exec --env`, or ask the operator to edit the file. |

## Install

The distribution is `stablemate-saddlebag`. The command and the import package are
`saddlebag`. `pipx install stablemate` installs it with the rest of the stablemate
tools, and `pipx install stablemate-saddlebag` installs it alone. It needs Python
3.12 or newer. The keyring store needs a Secret Service (gnome-keyring, KDE Wallet) on
Linux or the Keychain on macOS. The daemon needs a Vault with a KV v2 mount named
`secret`; for a developer machine, `vault server -dev` is enough.
