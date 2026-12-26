# The stack a play runs on

A play starts the app for real, on this machine, with nothing in it. `services/<repo>/stack/stack.yml` lists the parts it starts, and one stack serves every book of the repository.

```yaml
generates: [session]

services:
  rows:
    about: keeps the notes
    address: rows
    keeps: [services.acme.notes]
  outside:
    about: stands in for the sign-in and the flags
    address: outside
    stands_in_for: [Auth0, Flags]
  notes:
    about: the notes API
    address: notes
    needs: [rows, outside]
    serves: [services.acme.notes]
  notes_tool:
    about: the operator's command, run one at a time
    program: true
    needs: [rows]
    serves: [services.acme.notes]
```

Three keys tie a part to a book, so the book itself names no address:

- `serves` lists the books this part runs. Calls and pages go to the served part that has an `address`. Commands go to the served one with `program: true`. A book with both kinds of entry needs both parts.
- `keeps` lists the books whose data this part holds. A play stops it to see what the app does when its store is gone.
- `stands_in_for` lists the places of the books, by class name, that this part answers for. It needs no template. It answers each place under `/outside/<Place>`, gives the captured answers the book holds, and keeps what the app sent for the play to compare.

Two more keys let the play learn from the app's code. Give the stack both where the language has the tools:

- `coverage` lists the books whose app counts the lines it runs. The app writes its counts into a volume as it stops, and this part, a `program: true`, prints them as lcov or as a Go cover profile. The play then lists the lines no step ran. Each is a behaviour the book leaves out, one no step tries, or dead code.
- `works_out` lists the books whose [rules](reading.md#rules-for-values) this part, a `program: true`, runs in the app's own code. It gets one line of JSON for each input, `{"rule": "trimmed", "inputs": ["  Milk "]}`, and prints one line for each, in the same order: `{"gives": "Milk"}`, `{"fails": true}`, or `{"unknown": true}` for a rule it does not know. The play makes two thousand inputs for each rule from its examples, and shows the shortest one on which the two differ.
- `signs_in` lists the books whose hosted sign-in this part, a `program: true`, performs. When an input asks for a column of a store place that no move writes, the play sends one line of JSON per row on standard input and reads one line of JSON per row back with the fetched columns, caching them until the row changes or they age out.

The other keys:

- `address`: the name other parts and the play reach it by.
- `needs`: the parts that start first.
- `once: true`: a job that runs to its end before the parts that need it. `outputs: [NAME]` lists the `NAME=value` lines it writes to `$STABLEMATE_OUTPUTS`.
- `forwards`: for a gateway, each path with the address that answers it. `/api: api` sends `/api/items` to `/items` at `api`. `/auth: auth/auth` keeps `/auth`.
- {% raw %}`generates`: secrets made anew for each stack. A template reads one as `{{ secret["session"] }}`.

## How one part starts

`stack/services/<name>.yml.j2` holds what a compose service holds. The settings of the container go under `environment` here, because `stack.yml` refuses that key:

```yaml
build:
  context: {{ repo }}
environment:
  PORT: "{{ port }}"
  SESSION_SECRET: {{ secret["session"] }}
  SIGN_IN_ADDRESS: {{ address.outside }}/outside/Auth0
  FLAGS_ADDRESS: {{ address.outside }}/outside/Flags
depends_on:
  rows:
    condition: service_healthy
```

A template may use `{{ repo }}`, `{{ repos["name"] }}` for another repository, `{{ dir }}`, `{{ port }}`, `{{ address.x }}`, `{{ output.X }}`, `{{ secret["name"] }}` and `{{ certificate }}`. Real credentials stay out of it.{% endraw %}

- **The names of the settings are the book's.** `Setting(str, sources=("SIGN_IN_ADDRESS",))` gets the value the template gives under that name, and the play compares with it.
- **An app that opens its store as it starts waits for it.** Give the store a `healthcheck`, and the app `condition: service_healthy`.
- **The stack holds no data.** The commands of the book fill it. A job with `once: true` may create a queue or a table, as a deployment does, and adds no record.

## Trying the stack

`ostler env up [--copy NAME]` starts it, `ostler env address <service> --copy NAME` prints where a part answers, and `ostler env down --copy NAME` removes it. `ostler book run` uses a copy of its own, starts it empty and takes it down. When a part does not start, `run` exits 3 and names it. Read that part's log before touching the book.

## Several books that meet

- **Another book's app** that this one calls is a `Place` on `call`, as any company is. The stack may run the real one in place of a stand-in: give the caller its address and leave the place out of `stands_in_for`.
- **Machines and cloud parts** are a book of their own, whose entry is the command that makes them. [Servers](example-servers.md) shows one.
- **A store two apps share** is one `Place` in each book, with the other app under `read_by`. Its product then belongs to the book, because a builder who chose another would cut the other app off: `at = At(store, product="Acme Identity", shared_with="the web app")`.
- **A company's product that remembers**, such as a sign-in service that keeps accounts, is played on its emulator. Write it as that same `At(store, product=, shared_with=)`, run the emulator as a part, and list the book under its `keeps`. The play then follows what it holds, as it does for any store. A stand-in gives captured answers and remembers nothing.
