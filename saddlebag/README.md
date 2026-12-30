# saddlebag

> Carry the right credentials for every ride.

`saddlebag` holds the secrets a QA run needs and puts each one where it is consumed, so
that an agent driving a `workhorse` workflow never holds a secret in its context. A
secret leaves the store in exactly three ways. `fill` types it into a field of a browser
over the Chrome DevTools Protocol. `type` types it into the focused field of an Android
device over adb. `exec` runs a command with it set in that command's process
environment. None of them hands the value back to whoever ran it. An SSH key takes none
of the three. `serve` loads it into an ephemeral in-memory vault and signs a login with
it, asking nobody ([SSH keys](#ssh-keys)). Around the store, `env` reads a dotenv file with its secret lines masked, and `guard` is the
Claude Code hook that refuses the tool call which would have read a dotenv, key or
credentials file.

With a Vault, one daemon holds the HashiCorp Vault token, and every other command is a thin
client over a unix socket. That is what lets the same tool serve a run on the host and a run
in a container: the container sees the socket and nothing else.

---

## Position in the ecosystem

| Tool | Job |
|---|---|
| **ostler** | Tends the knowledge graph: epics, stories, seeds, specs |
| **farrier** | Fits the shared prompt library onto each repo |
| **workhorse** | Runs the workflow graph unattended |
| **saddlebag** | Carries secrets and fills them where they are consumed |

Ostler owns the spec of what a test needs and which environment it runs against.
Saddlebag owns the secret material that satisfies it. Ostler's stack bring-up asks
saddlebag for the variables a stack needs, as described under
[The ostler stack](#the-ostler-stack).

---

## Install

Saddlebag publishes to PyPI as `stablemate-saddlebag`, because the name `saddlebag` is
unavailable. The command and the import package stay `saddlebag`.

```bash
uv tool install stablemate-saddlebag
pipx install stablemate-saddlebag
```

The `stablemate` package installs it along with the other tools (`uv tool install stablemate`).
From a checkout of the [stablemate](https://github.com/GabrielCpp/stablemate) workspace:

```bash
uv run --package stablemate-saddlebag saddlebag --help
```

Requires Python ≥ 3.12 and a reachable HashiCorp Vault with a KV v2 mount named
`secret`. For a developer machine, `vault server -dev` is enough.

---

## Sixty seconds

```bash
# 1. Start the daemon. The token arrives on stdin and stays in the daemon's memory.
export VAULT_ADDR=http://127.0.0.1:8200
printf '%s' "$VAULT_TOKEN_FROM_YOUR_LOGIN" | saddlebag serve

# 2. In another shell: describe a secret, then give it its value on stdin.
saddlebag secret create normal_login \
  --username gab \
  --description "Log in as a normal user" \
  --var LOGIN_PASSWORD \
  --tag environment=local --tag role=user
printf '%s' "$PASSWORD" | saddlebag secret set normal_login

# 3. An agent finds it by tag and reads the description. No value is printed.
saddlebag list --tag environment=local

# 4. Deliver it. Into a browser field, or into a command's environment.
saddlebag fill normal_login --field username --selector "#login_field" --url-contains example.com
saddlebag fill normal_login --field password --selector "#password"    --url-contains example.com
saddlebag exec --tag environment=local -- docker compose up
```

The browser the fourth step talks to is one you started with a debugger port:

```bash
chromium --remote-debugging-port=9222 --user-data-dir=/tmp/qa-profile
```

Saddlebag connects only to a DevTools endpoint on loopback and refuses any other
host. That port is unauthenticated and grants total control of the browser.

---

## The daemon

`saddlebag serve` is the one process that talks to Vault. It reads the token from
stdin when piped, else from the OS keyring where `saddlebag serve --keep-token` stored
it, else from `saddlebag/vault-token` under the stablemate state dir when that file is
mode 0600. It refuses to start if `VAULT_TOKEN` is set in its environment, and listens
on a unix socket created with owner-only permissions. Every other verb connects to
that socket, sends one request and reads one reply.

| | |
|---|---|
| Backend | `$SADDLEBAG_BACKEND` (`keyring` or `daemon`), else `backend` under `[saddlebag]` in the shared stablemate `config.toml`, else a daemon that answers on the socket, else the OS keyring |
| Socket path | `$SADDLEBAG_SOCKET`, else `$XDG_RUNTIME_DIR/saddlebag.sock`, else the OS runtime dir |
| Vault address | `$VAULT_ADDR` or `--vault-addr` |
| Browser | `--cdp`, default `http://127.0.0.1:9222` |

saddlebag never puts the token in an environment variable, because a process of the
same user can read `/proc/<pid>/environ`. The kept token lives in the OS keyring. The
filed token is the operator's choice, and `doctor` warns about it because any file the
user owns is readable by their other processes. For the same reason the operator's own
Vault login must not leave `~/.vault-token` behind, and `doctor` warns when that file
exists.

### A run in a container

Mount the socket and name it. The client inside the container talks to the daemon
on the host, which is also where the browser and its debug port live.

```bash
docker run \
  -v "$SADDLEBAG_SOCKET:/run/saddlebag.sock" \
  -e SADDLEBAG_SOCKET=/run/saddlebag.sock \
  ...
```

---

## SSH keys

An agent that runs `git push` while you are away stops at the prompt of your SSH agent.
Saddlebag keeps an SSH key in the store and signs with it, so the push goes through. No
private key file is written.

```bash
saddlebag device add HOST            # a machine reachable over SSH via your configured master key
saddlebag device add --here          # this machine
saddlebag device remove HOST         # you still have it
saddlebag device remove HOST --lost  # it is gone: a new key replaces the old one everywhere else
```

`device add` generates an Ed25519 key if no machine in your fleet holds one yet, or reuses
the key already kept on this machine or another member. It connects to remote machines
using your own SSH configuration (whatever master key or SSH agent you use), installs the
public key in each machine's SSH server (`authorized_keys`, or
`administrators_authorized_keys` on Windows), stores the private key in each machine's OS
keyring, installs saddlebag for that account, starts `serve` at each sign-in, and points
SSH at it for your other machines. It prints the public key so you can add it to external
servers such as GitHub if needed. To bring a new machine into the fleet without SSH setup
access, export the store with `saddlebag export`, import it on the new machine with
`saddlebag import`, and run `saddlebag device add --here`.

It works on Linux, macOS and Windows, and Git inside WSL uses the key kept in Windows. It
ends with real logins and fails when one of them does. Run it again after it stops, after
an upgrade of saddlebag, or when a machine has a new address.

`serve` answers SSH only when `--store` names the store it reads. When it starts, it loads
the kept SSH keys from that store into an ephemeral in-memory vault and discards them when
it stops. Saddlebag's managed key (`agents`) is always offered first, ahead of any other
kept keys:

| | |
|---|---|
| `serve --store keyring` | a desktop: loads keys from the OS keyring into memory and signs with them. `device add` starts it |
| `serve --store vault` | a container or a server: loads keys from Vault into memory, signs with them, and serves saddlebag's commands |
| `serve` | Vault for saddlebag's commands, and no SSH |

The socket is `~/.saddlebag/ssh/agent.sock`, and `//./pipe/saddlebag-ssh` on Windows. It
speaks the protocol of OpenSSH's agent, so `SSH_AUTH_SOCK` set to that address serves
`ssh-add -L` and Git commit signing too. It lists keys and signs. It never gives a private
key back, and it refuses to add or remove one through `ssh-add`. Whoever reaches the
socket can use every key kept there, so keep only the keys that agents may use.

`saddlebag doctor` says whether `serve` answers, which keys it offers, and what to do about
each one it cannot read. After a restart, sign in at the machine once: the keyring opens
at sign-in.

### SSH for containers

Agents in containers get their keys from Vault. Run `serve` in a container of its own, with
its socket in a Docker volume. `saddlebag` here is an image with `stablemate-saddlebag`
installed.

```bash
printf '%s' "$VAULT_TOKEN" | docker run --rm -i --name saddlebag -e VAULT_ADDR=ADDRESS \
  -v saddlebag-ssh:/root/.saddlebag/ssh saddlebag saddlebag serve --store vault
```

Import a store exported from a workstation (or pipe a key straight into `secret set`) so
Vault holds the key:

```bash
docker exec -i saddlebag saddlebag import /path/to/export.saddlebag.json
# or store an existing private key directly:
docker exec saddlebag saddlebag secret create agents --description "SSH for agents"
docker exec -i saddlebag saddlebag secret set agents --field ssh-key < private_key
```

Then mount the socket and the known servers in each agent's container:

```bash
docker run -v saddlebag-ssh:/run/saddlebag-ssh:ro \
  -e SSH_AUTH_SOCK=/run/saddlebag-ssh/agent.sock \
  -v "$HOME/.saddlebag/ssh/known-servers:/etc/ssh/ssh_known_hosts:ro" IMAGE
```

`device add` writes the known servers file on the machine that runs the containers.
`serve` renews the token for as long as Vault allows, and says at start when Vault will end
it.

---

## Secrets and tags

A **secret** has a name, an optional username, a description an agent reads to choose
between candidates, an optional `var` naming the environment variable `exec` fills it
into, a set of `key=value` tags, and a map of printable metadata such as a phone number
or a role, given with `--meta key=value` and changed later with `secret meta` and `secret
unmeta`. It holds up to three values: a `password`, a `totp` enrolment seed and an
`ssh-key`. The username and the metadata may print. The values never do. Of an SSH key,
saddlebag prints the public line.

```jsonc
{
  "name":        "normal_login",
  "username":    "gab",
  "description": "Log in as a normal user",
  "var":         "LOGIN_PASSWORD",
  "tags":        [["environment", "local"], ["role", "user"]],
  "metadata":    {"phone": "+15555550100"},
  "fields":      ["password"]
}
```

Tags are the whole query vocabulary. `list --tag environment=local --tag role=admin`
returns the secrets carrying both pairs. `tags` lists the distinct pairs in use. The
convention the ostler integration relies on is that a secret for a QA environment
carries `environment=<slug>`, the tag the stack root's `secrets: saddlebag:` names.

---

## Commands

| | |
|---|---|
| `serve` | run the daemon; token from stdin, the OS keyring or a 0600 file; `--keep-token` stores one; `--store keyring` or `--store vault` answers SSH from that store |
| `device add` `remove` | set up a machine with saddlebag's SSH key so its agents log in to your other machines, or take it out |
| `list` `tags` | query by tag; neither can emit a value |
| `secret create` `edit` `set` `unset` `remove` `tag` `untag` `meta` `unmeta` | manage a secret; `edit` changes its username, description or var, and an empty value clears one; `set` reads its value from stdin, and `--field ssh-key` keeps a private key; `meta K=V` adds or overwrites printable metadata, `unmeta KEY` drops it |
| `fill` | type a secret's username, password or current TOTP code into a browser field |
| `type` | type a secret's username, password, current TOTP code or metadata value into the focused field of an Android device |
| `exec` | run a command with matching secrets in its environment |
| `env show` `keys` `classify` | read a dotenv file with its secret values masked, list its keys with the rule that marks each secret one, or print the verdicts as JSON |
| `env import` | store a dotenv's chosen keys as secrets, one record per key, without printing a value |
| `env set` | assign a value to a key in a dotenv when neither the line nor the value is secret |
| `export` `import` | write the whole store with its values to a plaintext JSON file, from a terminal only, and load such a file back |
| `guard --hook` `guard install` | the Claude Code PreToolUse hook that denies a read of a dotenv, key, credentials or export file, and its installer |
| `doctor` | backend and route in use, store reachable, secrets with no value, orphan keyring items, stray token file, whether `serve` answers SSH and with which keys, and on the daemon route where its token came from |

```bash
saddlebag fill NAME --field username|password|totp --selector S [--url-contains X]
saddlebag type NAME [--field username|password|totp|meta.KEY] [--device SERIAL]
saddlebag exec [--tag k=v]... [--env VAR=NAME[.field|.meta.KEY]]... -- cmd args...
saddlebag secret set NAME [--field password|totp|ssh-key] [--replace]
saddlebag serve [--store keyring|vault]
saddlebag device add HOST|--here
saddlebag device remove HOST [--lost]
saddlebag env show|keys|classify FILE [--json]
saddlebag env import FILE --keys KEY[,KEY...] [--tag k=v]... [--prefix TEXT] [--json]
saddlebag env set FILE KEY VALUE
saddlebag export FILE.saddlebag.json
saddlebag import FILE [--replace] [--json]
saddlebag guard install --user|--project
```

`exec` fills each tag-matched secret's `var` with its password. An explicit
`--env VAR=NAME.field` binding may name any field, including the username, the
current TOTP code and a metadata key as `NAME.meta.KEY`. A secret matched by tag that has no `var` is an error naming it,
not a silent skip.

`secret set --field ssh-key` takes an Ed25519 key, or an RSA key of 2048 to 4096 bits, with
no passphrase. A secret that already holds another key refuses it unless `--replace` is
given. `fill`, `type` and `exec` cannot name the `ssh-key` field.

**What each verb guarantees.** `fill` reports a character count, a selector and a URL.
The value is typed through `Input.insertText` and never interpolated into an evaluated
expression. A TOTP seed leaves the store only as a computed six-digit code, and only
by being typed. `type` reports a character count, a device and a field id. It covers
Android only, and iOS has no such verb. `docs/SECURITY.md` states what the device itself
can see. `exec` masks what the command prints when its output goes to a pipe,
which is how an agent's tool call runs it. Saddlebag stays as the command's parent and
copies its stdout and stderr through, with each secret value replaced by `[REDACTED]`.
It masks the value as written and in the forms tools escape it into: compose's `$$`,
URL encoding and JSON string escaping. It looks for no other encoding, such as base64.
A value shorter than 8 characters is not masked, and `exec` names its variable in a
warning on stderr. A username bound with `--env` is metadata and is not masked. When
stdout and stderr are both a terminal, `exec` becomes the command and masks nothing,
so colors, `-it` and progress bars keep working for a person at the keyboard.

Masking catches the leak an agent makes by mistake, such as running
`docker compose config` under `exec`. It does not stop a command written to leak, and
it does not reach what the command writes to a file. Saddlebag itself writes a value to
disk only in a file the operator asked `export` for. The agent's permission layer
decides which commands it may run under `exec`.

---

## A dotenv file

A `.env` mixes literals with secrets, so reading it is the commonest way a value lands
in an agent's context. `env show FILE` prints the file with each secret value replaced
by `[REDACTED]`, and ends with `masked N of M values`. `env keys FILE` prints one key
per line and marks each secret one with the rule that caught it. `env classify FILE`
prints `KEY<TAB>literal` or `KEY<TAB>secret:<rule>` per line, or the same as JSON with
`--json`. `FILE` may be `-` for stdin.

The store decides which lines are secret. A line is secret when the store already
holds its value (`held-value`), when its value is a URL carrying `user:password@`
(`url-userinfo`), when its value has the shape of a vendor token or a PEM block
(`token-shape`), or when its name says so (`key-name`: a part such as `TOKEN`,
`SECRET`, `PASSWORD` or `API_KEY`, with `PUBLIC` names exempt). The rules are
deliberately few and name-first: a literal the rules miss prints in the clear.

`env import FILE --keys K[,K...]` moves the chosen keys into the store, one record per
key: the key becomes the record's `var`, the record is named `<prefix>` plus the key
lowercased with `_` as `-`, and every record carries the `--tag` pairs. It prints
`stored KEY as NAME` per key and never a value. A key the file lacks or an empty value
stops it before any write; a record name already in use stops it at that key, and the
keys before it stay stored.

`env set FILE KEY VALUE` changes a literal in place. It sets every assignment of `KEY`
and keeps each line's `export `, spacing, trailing comment and line ending, or appends
`KEY=VALUE` when the file has none. It quotes `VALUE` only as much as a dotenv reader
needs to read it back unchanged. It asks the store to classify the current line and the
new value first, and refuses with exit 2 when either is secret, leaving the file
untouched. A secret stays the operator's to edit, or goes into the store and reaches
its consumer through `exec`. It prints `set KEY in FILE` or `added KEY in FILE` and
never a value.

---

## Moving a store

`export FILE.saddlebag.json` writes every secret of the store the route picks to one
JSON file, values included, so a store can move to another machine, be backed up, or be
edited by hand. It runs only when stdin and stdout are a terminal, and asks
`Write N secrets with their values in plaintext to FILE? [y/N]` first. An agent's tool
call has no terminal, so it is refused before the store is read. The file is created
owner-only (0600), never over an existing file, and its name must end in
`.saddlebag.json` so the guard denies an agent's read of it.

```json
{
  "format": "saddlebag-export",
  "version": 1,
  "secrets": [
    {
      "name": "normal_login",
      "username": "gab",
      "description": "Log in as a normal user",
      "var": "LOGIN_PASSWORD",
      "tags": [["environment", "local"], ["role", "user"]],
      "metadata": {"phone": "+15555550100"},
      "values": {"password": "…", "totp": ""}
    }
  ]
}
```

Each secret has the shape `list --json` prints, with `values` in place of `fields`.
`values` always carries `password` and `totp`, and `""` means no value. It carries `ssh-key`
for a secret that holds one. A value the
catalogue lists and the keyring no longer holds exports as `""` too. Secrets are in
name order, so export, import into an empty store and export again gives the same bytes.

`import FILE` loads such a file into the store the route picks, which may be another
kind than the one it came from: export from the macOS Keychain, import into Vault
behind the daemon. It checks every secret first, with the same rules `secret create`
and `secret set` apply, and a name already in the store is refused unless `--replace`
is given. Every problem is reported at once and nothing is written. With `--replace`
the file's version of a secret wins whole: a value the file leaves `""` is dropped. A kept
SSH key stays when the file has none for it. `import` prints `imported NAME` per secret and
never a value, then tells you to delete the file. If the store fails partway, the
error names the secrets imported before the failure.

---

## The guard

`saddlebag guard --hook` reads a Claude Code PreToolUse payload on stdin and prints a
deny decision when the tool call would read a dotenv, key or credentials file. The
denial's reason is the saddlebag line that gets the same thing done, so the agent is
redirected rather than stopped. It watches the Read, Grep and Bash tools.

It refuses `.env` and its variants other than `.env.example`, `.env.sample`,
`.env.template` and `.env.dist`. It refuses `.pem`, `.key`, `.p12` and `.pfx` files and
`id_rsa` and its siblings. It refuses `.netrc`, `.npmrc`, `.pypirc`, `.git-credentials`,
`.vault-token`, `~/.aws/credentials` and `~/.docker/config.json`, and any file ending in
`.saddlebag.json`, the name `export` gives its files. In a shell command the
readers it knows are `cat`, `grep`, `sed`, `head`, `source`, `python`, `jq` and the rest of
that family, behind wrappers such as `sudo`, `env`, `timeout` and `xargs`.

It refuses nothing else. A dump of the environment, `/proc/<pid>/environ` and a secret
manager's read such as `aws secretsmanager get-secret-value` all pass, and their output
reaches the agent's transcript.

A command that starts with `saddlebag exec` passes whole. Anything the guard cannot parse
is allowed: it is a guard against the accidental read, not an access control.
`saddlebag guard install --user` registers it in `~/.claude/settings.json`, `--project` in
`./.claude/settings.json`, replacing an entry it installed before.

---

## The ostler stack

A repository's `services/stack/stack.yml` names one secret source for its compose
stack. With saddlebag as that source, ostler asks `saddlebag list` for the variable
names the matching secrets fill, checks them against the `${VAR}` references in the
rendered compose file, and runs every `docker compose` command under `saddlebag exec`.
No `stack.env` file is written.

```yaml
secrets:
  saddlebag: environment=local
```

The value is one or more space-separated tag pairs. The ostler README documents the
other two sources and the required-name check.

`ostler env exec -- CMD` runs a command under the same tags.

---

## Where secrets live

A command picks its route in this order: `SADDLEBAG_BACKEND`, then the `backend` key
of the `[saddlebag]` table in the shared stablemate `config.toml`, then a daemon that
answers on the socket, else the OS keyring in this process. The file is read through
stablemate's typed config loader, so a `backend` other than `keyring` or `daemon`, or a
`config.toml` that is not valid TOML, stops the command with an error that names the key
and the file. A set `SADDLEBAG_SOCKET` always means the daemon, and nothing listening there is an error, never a silent
fall-back to the keyring.

Without a daemon, values live in the OS keyring, one item per secret and field under
the service `stablemate-saddlebag`, and their metadata in `saddlebag/catalogue.json`
under the stablemate state dir, owner-only. Behind the daemon, values and metadata both
live in Vault under `secret/saddlebag/<name>`: the values as the secret's data, the
metadata as its custom metadata. Saddlebag implements no encryption and keeps no
plaintext fallback. A locked or absent keyring stops the command with a line that says
what to do, and if Vault is unreachable, the daemon does not start.

Over SSH the keyring is usually locked. Feed your login password to
`gnome-keyring-daemon --unlock` to open it, or set `SADDLEBAG_BACKEND=daemon`. On
macOS the Keychain trusts the interpreter that stored an item, so a reinstalled
interpreter prompts once per item; `doctor` prints the interpreter path, which
`security add-generic-password -T <path>` takes to pre-authorise it. The full account,
including what the socket and the keyring do and do not protect against, is in
[docs/SECURITY.md](https://github.com/GabrielCpp/stablemate/blob/main/saddlebag/docs/SECURITY.md).
Driving saddlebag from a workflow node is in
[docs/INTEGRATION.md](https://github.com/GabrielCpp/stablemate/blob/main/saddlebag/docs/INTEGRATION.md).

---

## Upgrading from 1.x

Version 2.0 removed the 1.x OS keyring backend, the SQLite pool, credential leases,
AI selection, the 1.x `env` command family and the YAML manifest. The `env` of 2.x
reads dotenv files and shares only the name. Nothing is migrated.
Credentials in a 1.x pool and 1.x keyring items under the service `saddlebag` are left
in place and orphaned; the keyring store of 2.x reads only items under
`stablemate-saddlebag`, which it wrote itself. Create each secret you still need with
`secret create` and `secret set`.

---

## From Python

A Python program that consumes a secret in its own process asks for it by name. The
call goes through the route a command would pick, so it reaches the daemon or the OS
keyring the same way.

```python
from saddlebag import SecretUnavailable, secret_value

token = secret_value("github-token")
```

`secret_value(name, field="password")` returns the stored value, and raises
`SecretUnavailable` with saddlebag's own message when the route refuses or the secret
or field is unknown. It never prints or logs the value, so what the caller does with it
is the caller's to keep out of logs and checkpoints.

---

## Package layout

```
saddlebag/
├── __init__.py
├── cli.py        # argparse front end: build a request, route it, print the reply; `exec`
├── guard.py      # the PreToolUse hook: the verdict on a secret file's read, its redirect, and the installer
├── dotenv.py     # a dotenv file's lines, and the masked form of a secret one
├── shapes.py     # the secret rules a classified line can match: key-name, token-shape, url-userinfo
├── route.py      # how a command reaches the counter: the daemon's socket, or in-process over the keyring
├── verbs.py      # the verb handlers over one store, used in-process or behind the daemon
├── transfer.py   # export and import: the whole store as one plaintext JSON document, and the import plan
├── lookup.py     # `secret_value`: a secret's value for Python code, and SecretUnavailable
├── store.py      # the SecretStore contract every verb talks to, and StoreUnavailable
├── ssh/          # kept SSH keys: the key, the in-memory vault, the agent protocol, and the socket that signs
├── devices/      # `device add` and `device remove`: key generation, SSH server setup and the start at sign-in
├── serving.py    # `serve`: which store, the Vault daemon and the SSH socket
├── diagnosis.py  # `doctor`
├── console.py    # what every command shares: print a result or an error, ask the store
├── custody.py    # the Vault token's three sources and the refusal
├── daemon.py     # the socket accept loop over the verbs
├── protocol.py   # the socket path, newline-JSON framing and the client's send()
├── vault.py      # Vault KV v2: values in the secret's data, metadata in its custom metadata
├── keyring_store.py  # the OS keyring door and the shelf: values in the keyring, records in the catalogue
├── catalogue.py  # the keyring shelf's records, in one owner-only JSON file
├── models.py     # Secret and tag parsing; no field of it carries a value
├── redact.py     # `exec` off a terminal: the child's output relayed with every secret form masked
├── browser.py    # CDP target discovery and Input.insertText; only a length comes back
├── device.py     # adb device selection and the focused field; only a length comes back
└── totp.py       # RFC 6238, computed in-process so the seed never leaves
```

## Name

A **saddlebag** is the kit a horse carries on a ride: the right tools, ready when
needed, returned to the stable when the ride is done. It fits the stablemate
vocabulary. Ostler tends the stable, farrier fits the gear, workhorse does the
riding, and saddlebag carries what the journey needs.
