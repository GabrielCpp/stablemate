# Security model: where secrets live, and what cannot leak

This is the account to read before trusting saddlebag with a real credential, or before
adding a verb that touches one. The
[README](https://github.com/GabrielCpp/stablemate/blob/main/saddlebag/README.md)
summarises it in a paragraph.

## The threat

The process saddlebag defends against is an AI agent running as the same user, on the
same machine or in a container the user started. The agent reads every command's
output into its context, and that context is logged, summarised and sometimes sent to
a model provider. The goal is that a secret value never appears there by default, and
that every path by which it could is a command the user's permission layer can see
and deny.

The threat is not a hostile root, another user, or a compromised Vault. A process
running as the same user with the will to do so can read any file the user owns and
`/proc/<pid>/environ` of any process the user runs. Saddlebag's job is to leave
nothing there to read.

## Where secrets live

Saddlebag implements no encryption and keeps no database of values. A secret lives in
one of two stores, chosen per command as the README describes:

| Store | Values | Metadata |
|---|---|---|
| the OS keyring, in this process | one keyring item per secret and field, under the service `stablemate-saddlebag` | `saddlebag/catalogue.json` under the stablemate state dir, owner-only, replaced atomically |
| Vault, behind `saddlebag serve` | the secret's data under `secret/saddlebag/<name>` | the same secret's custom metadata |

The catalogue holds names, usernames, descriptions, vars, tags and which fields hold a
value. It never holds a value, so `list` and `tags` cannot emit one. `fill`, `type` and `exec`
are the three readers that use a value, and each hands it to a consumer rather than to
the caller. `doctor` reads values without delivering them, to tell a catalogue entry
from a keyring item deleted behind it, and discards each one at once. The `classify`
request behind `env` reads values the same way, to compare them against text, and
answers with a verdict.

A repository's non-secret configuration lives in its `stack.yml`, not in saddlebag. `ostler env exec` and `ostler env compose` hand the held names to `saddlebag exec --tag`, so no file and no process other than the consumer holds a value.

## The OS keyring

The keyring store accepts three backends of the `keyring` library, by name: the Secret
Service (gnome-keyring, KDE Wallet), the macOS Keychain and the Windows Credential Manager. Any other backend,
including the plaintext ones in `keyrings.alt`, is refused as "no OS keyring on this
session". Nothing degrades to a file.

The keyring protects against the same things the socket protects against: another
user, and a read of the disk. It does not protect against a process of the same user
in an unlocked session. That is the threat model above, so the keyring store is a peer
of the Vault store, not a lesser one.

- A locked keyring stops every verb with one line that says what the operator does:
  answer the prompt on a desktop, or over SSH feed their login password to
  `gnome-keyring-daemon --unlock`. Saddlebag never asks for that password and never
  unlocks a keyring itself.
- With no Secret Service on the session bus and no Keychain, every verb stops with the
  "absent" line. The way out is a desktop session, or a daemon.
- The macOS Keychain trusts the application that created an item. For saddlebag that
  is the Python interpreter of its install, so the same interpreter reads its items
  with no prompt. A reinstalled interpreter prompts once per item, and "Always Allow"
  or `security add-generic-password -T <interpreter>` extends the trust to it.
  `doctor` prints the interpreter path on macOS for that purpose.

## SSH keys sign and stay

An SSH key is one more value of a secret. `serve --store keyring` or `serve --store vault`
signs with it over a socket that speaks the protocol of OpenSSH's agent.

- **The socket never gives a private key back.** It lists public keys and signs. It refuses
  to add, remove or lock a key through `ssh-add`. Among saddlebag's commands only `export`
  writes a private key out, and it asks a person at a terminal first.
- **Nobody is asked per login.** That is the purpose: an agent pushes while you are away.
  Whoever reaches the socket can use every kept key, for as long as they reach it. Keep
  only the keys that agents may use.
- **On a machine, only your account and its administrators can ask.** `serve` closes
  `~/.saddlebag` to other accounts. The Windows pipe takes no request from them.
- **A Docker volume opens it to every container that mounts it**, whatever user runs inside.
  Mount it read-only, so a container cannot delete the socket the others use.
- **No key file is written on a device.** `device add` generates an Ed25519 key (or reuses
  the one already kept), installs its public key in each machine's SSH server, sends the
  private key over the SSH login on stdin, and stores it in each machine's own keyring.
  The private key never reaches a command line, a log, or a key file on disk.
- **`serve` holds an ephemeral in-memory vault.** It reads the kept keys from the store
  when it starts, keeps saddlebag's managed key (`agents`) first in memory for signing,
  updates memory at once when keys change through saddlebag, and discards every key from
  memory when `serve` stops. When the store is locked at startup, it refuses until
  unlocked.
- **One key serves all your machines.** A machine you lose can sign until its key is
  replaced. `device remove HOST --lost` generates a new key, installs it on the machines
  you kept, deletes the old key from their SSH servers and keyrings, and prints the new
  public key so you can replace it on any external servers (such as GitHub) where you
  added it. It names each machine where the old key still works.

An SSH agent that you forward to a server with `ssh -A` lets that server use your keys while
you are connected. Saddlebag turns no forwarding on.

## The daemon holds the token

Only `saddlebag serve` talks to Vault. Everything else is a client over a unix socket.

- The token arrives on stdin, or `serve` reads the one the operator kept in the OS
  keyring with `serve --keep-token`, or a file `saddlebag/vault-token` under the
  stablemate state dir that is mode 0600. It is held in the daemon's memory and never
  placed in an environment variable. `serve` refuses to start when `VAULT_TOKEN` is
  set, because that variable is readable from `/proc`. The kept token is one more
  keyring item, under its own service name, with the keyring's protections above. The
  filed token is the operator's choice for a machine with no keyring, and `doctor`
  names it with a warning, because a file the user owns is readable by their other
  processes.
- The socket is created with owner-only permissions. It is a boundary against other
  users, not against the agent, which runs as the owner.
- `vault login` writes `~/.vault-token`, owned by the same user. A daemon that guards
  its token carefully next to that file guards nothing. Saddlebag never reads the Vault
  token helper, and `doctor` reports the file when it exists. The operator's own Vault
  use on the machine must not leave it behind.
- A run in a container gets the socket bind-mounted and nothing else. It never holds
  a token and never sees the browser's debug port or the adb server. `fill` and `type`
  run where the daemon runs, so the browser and the device stay on the host.

The stronger variant, running the daemon under a second user and chowning the socket,
is possible and not done. The stdin-and-memory daemon already removes the token from
everything a same-user process can read without a debugger.

## The guarantees, by verb

- **No verb returns a stored value to its caller, with two exceptions described below:
  `exec` and `export`.**
  `set` reports a character count. `list` and `tags` print metadata. There is no
  lookup verb and no flag that adds one.
- **A value is entered on stdin only.** `secret set` reads it there. A value on argv
  would land in the process table and the shell history.
- **`fill` moves a value into a browser, not back to its caller.** It types through
  `Input.insertText` and reports a character count, a selector and a URL. The value is
  never interpolated into an evaluated expression, so it does not reach the browser's
  protocol log either. Both the DevTools endpoint and the websocket URL it returns
  must be on loopback. That port is unauthenticated, and a non-local one is a password
  sent to whoever answers.
- **`type` moves a value into an Android device, not back to its caller.** The value
  reaches adb on stdin, so it stays out of the host's process table, and adb's output
  is discarded. `type` reports a character count, a device serial, a package and a field
  id. It types only into the field that has focus, and a password goes only into a field
  the device marks as a password field. A value the device's input command would change
  is refused before the device is touched, by one message that does not say which
  character caused it. The verb reads the field back for its length and keeps nothing
  else. It talks only to the adb server on loopback, and it refuses a device attached
  over the network, because that connection carries the value in the clear.
- **`type` does not hide the value from the device.** Android's input command takes its
  text as an argument, so the value shows in the device's process list while it types.
  A measurement on an Android 15 emulator read it there from a second `adb shell`. Any
  process with shell access to that device during those moments can read it, so use a
  device you trust. A plain field holds its text in the clear after typing, and any later
  screen read returns it. A password field reads back as bullets. On that same emulator
  neither logcat nor a file on the device held the value. A real device over USB has not
  been measured.
- **Maestro under `exec` leaves the value on disk.** Maestro writes the text it types in
  the clear to its own `maestro.log` and `commands-*.json`. Use Maestro to tap the field
  and the submit button, and use `type` for the value. Saddlebag has no verb for a native
  iOS field.
- **A TOTP seed leaves the store only as a computed code**, and only by being typed or
  bound into a command's environment. The seed itself is never filled anywhere. An
  `export` file is the one place the seed is written as it is stored.
- **`exec` carries values out to a child process.** The client asks the daemon for the bound values, places them in the
  child's environment, and never prints them. When its output is a pipe, as in an
  agent's tool call, the client stays as the child's parent and relays its stdout and
  stderr with every secret value masked: as written, `$`-doubled the way compose
  escapes it, URL-encoded, and JSON-escaped. A value under 8 characters is left
  unmasked with a warning that names its variable, because a short string matches
  ordinary output. When stdout and stderr are both a terminal, the client becomes the
  child and masks nothing. Masking is a guard against a mistake, such as
  `docker compose config`, not against a command built to leak: any other encoding,
  a value split by the command itself, or a value written to a file goes through.
  Which commands an agent may run under `exec` is the permission layer's decision,
  and the command line is visible to it in full.
- **`export` writes every value to a plaintext file the operator asked for.** It exists
  so a person can move, back up or hand-edit a store, and it is fenced three ways. The
  command refuses unless its stdin and stdout are a terminal, and asks `[y/N]` before the
  store is read, so an agent's tool call, which has no terminal, gets nothing. The file
  is created mode 0600 with `O_EXCL`, so it never replaces another file. Its name must
  end in `.saddlebag.json`, which the guard denies an agent's read of. The terminal check
  runs in the client, so a same-user process that sends the `export` request over the
  socket itself receives every value, as it would by sending the `env` request once per
  secret (below). Once written, the file is the operator's to keep or delete: saddlebag
  does not encrypt it or track it.
- **`import` reads values from an export file and writes them to the store.** It prints
  the names it imported and never a value. Its errors name secrets, fields and rules,
  never a value, and an unreadable file is reported by line and column.
- **`env show`, `keys` and `classify` read a dotenv and print no secret value.** The
  client sends the file's key and value pairs to the store's `classify` request, which
  marks a pair secret when the store holds its value, when the value is a URL with
  `user:password@`, when it has a vendor token's or a PEM block's shape, or when the key's
  name says so. `show` prints the secret lines with `[REDACTED]` for the value, `keys` and
  `classify` print keys, rules and verdicts. A literal the rules miss prints as written;
  the rules are name-first so that a secret under a telling name never depends on its
  shape.
- **`env import` reads values from a file and writes them to the store.** It prints the
  record names it created and never a value, and it stops before any write when a
  requested key is absent or empty.
- **`env set` writes a literal and never touches a secret line.** It sends the key's
  current values and the new value to `classify` before it writes, and refuses when any
  is secret, so it cannot overwrite a secret the agent never saw, nor place a value the
  store holds. It prints the key and the file, never a value.
- **The guard refuses a secret file's read before a value is read.** `guard --hook` sees
  a tool call's arguments, not its output, and denies the ones that would read a dotenv,
  key, credentials or export file. A denial carries the saddlebag line that gets the same job done.
- **The daemon logs no value.** Its log carries verbs, names, selectors and counts.
- **There is no plaintext path.** If Vault is unreachable or the token is not
  authenticated, the daemon does not start. A locked or absent keyring stops the
  command. Neither store falls back to the other on its own: `SADDLEBAG_BACKEND=daemon`
  or a set `SADDLEBAG_SOCKET` with no daemon answering is an error, and only an unset
  route lets a command take the keyring when no daemon answers. The only plaintext copy
  saddlebag writes is an `export` file.

## What this does not protect

A same-user process that connects to the socket and sends the request `exec` sends
receives the same values. The socket protocol is not a secret, and the agent is the
owner of the socket. The protection is that the only tool which does so is
`saddlebag exec`, invoked with a command line the permission layer sees. An agent
that writes its own client has crossed a line that no local design closes.

The keyring draws the same line. A same-user process in the unlocked session can ask
the Secret Service for any item under the service name, and on macOS an interpreter
the Keychain trusts reads them without a prompt. The tool that does so by design is
`saddlebag`, invoked with a command line the permission layer sees.

The guard is a redirect for the accidental read of a secret file, not an access control.
It knows the file names and the readers listed in the README. A dump of the environment,
`/proc/<pid>/environ`, a secret manager's read and a pasted value all go through, and their output reaches the transcript. So do a command it cannot
parse, a reader it does not know, an interpreter given a script file, and a tool outside
Read, Grep, Write, Edit and Bash. Nothing it denies was ever a boundary: the agent that
wants the value can rename the file or write a loop. What the guard changes is the default,
so that the ordinary move of reading `.env` to see a port lands on `saddlebag env show`
and leaves the password out of the transcript.
