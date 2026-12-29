# The lenses

Each lens is a set of questions about one kind of limit. Ask every question of the use case in
hand. An answer that leaves the person no state to see is not finished.

## Size

How much there is, and what the person sees of it.

- What is the largest collection this use case meets, today and after two years of use? Cite
  the source of the number.
- How much does the design hold at once, and what lies beyond that bound?
- Which operations run over the whole collection: count, total, filter, sort, group, search,
  select all, export? For each one, does it run at the source or over the part that is loaded?
  A local operation over a partial set returns a wrong answer that looks right. Move it to the
  source, or show on screen which part it covers.
- How does the person reach item N+1: a next page, a load-more control, scrolling, or a
  narrower query? What tells them more exists, and how much?
- Which other screens hold the same collection? They get the same answer.
- What does one item cost in memory and on the wire, times the largest collection?

## Freshness

How old the copy is, and who knows it.

- What is the source of truth, and who else writes to it?
- What does the design copy, where does it keep the copy (memory or disk), and for how long?
- What ends a copy's life: time, an event from the source, the person's own write, or a refresh
  they ask for?
- How old may a copy be when the person sees it, and what on screen tells them its age?
- What happens when the person acts on a stale copy? Two writers of one record is a race. Run
  [[testing]] on it.
- A copy on disk is data at rest. Who can read it, is it as sensitive as the source, and what
  removes it on sign-out?
- A lifetime setting earns its line only when two use cases need different lifetimes.

## Load

What one action costs the remote side.

- How many calls does one person action make, on the largest data? Look for one call per row.
- What are the remote side's limits: rate, page size, batch size, cost quotas?
- Which calls are safe to repeat, and which repeat a write?
- Does typing send a request? Then name the wait before it sends, and which answer wins when two
  are in flight. [[ui]] covers the stale answer.
- What does the person see when the remote side throttles them?

## Failure

What breaks, what survives, and the way out.

- Which mechanism of the product carries each failure of the changed steps, and what message does
  the person read? Run [failure-modes.md](failure-modes.md). The grid cell names the mechanism.
- Which failure does no mechanism carry? Only that one is designed.
- A silent fallback is a rule nobody sees. Fail where the person can see it.

## Person

Whether the person can use what the design draws.

- Walk the route at the screen: where focus goes after each step, and where each message appears.
- Every control has a visible label, an accessible name and a keyboard path. Run
  [[ui]].
- Every control in the mockup traces to a rule of the manual, and every value to a stored
  field. Step 5 proves it with [screen-trace.md](screen-trace.md). Every designed
  state in the grid has a state in the mockup. A carried failure needs none.

## Interface

The contract between the design and the service it calls or offers.

- For an API the design offers, run [[http-design]]: the collection grammar, cursor or offset
  paging chosen once, batch atomicity, honest status codes.
- For an API the design calls, write down its paging, its query language, its limits and its
  failure codes. They feed Size and Load. Mark each fact the docs leave unconfirmed, and name the
  first slice that confirms it on the real service.

## Production readiness (delta-scoped)

Run on every component the change touches and classify each item as **Carried**, **Designed**,
**Inherited**, or **Accepted**.

- **Auth, permissions, multi-tenancy & PII:** Which actor can perform each action on each resource?
  Are route guards, role checks, tenant boundaries, and PII/secret redaction explicit?
- **Empty, loading & error states:** What does the person see with zero records, while a request is
  in flight, and when an action fails (what failed, what survived, how to retry safely)?
- **Persistence, migrations & rollout/rollback:** Does state survive reload and sign-out? Is the
  schema or data migration zero-downtime, idempotent on backfill, and safe to roll back?
- **Degraded, offline & partial-failure paths:** What happens when the network drops, an upstream
  service stalls, or a multi-step write fails halfway? Where are idempotency keys and concurrency
  guards?
- **Backward compatibility & existing receivers:** Which existing callers (API, CLI, webhooks, UI)
  depend on changed records or endpoints, and what must not regress?
- **Observability, kill-switches & budgets (SLOs):** Which error signals or metrics expose failure,
  can rollout be gated or reverted, and are hot paths bounded against N+1 queries or runaway spend?

## Technical & algorithmic systems (`target/systems/**/*.md`)

Run on every non-user-facing backend, AI/ML, ranking, or data-pipeline spec under `target/systems/`.

- **Mathematical & algorithmic soundness:** Does the formulation match the real domain structure
  (for example, symmetric shared-interest overlap versus asymmetric directional preference)? How are
  cold-start entities initialized and calibrated, and what happens on empty sets, ties, or skew?
- **Runtime, hardware & cost envelope:** For on-device models, what are the model footprint, peak
  RAM, download path, p95 latency, and low-end device fallback? For cloud paths, what are the
  per-turn token/compute budget, rate limits, caching strategy, and spend ceiling?
- **Offline evaluation & ship gates:** Which replay dataset or golden set evaluates quality before
  launch, what metric and baseline define improvement, and what threshold blocks rollout?
- **Failure, fallback & kill-switch:** What happens when a model fails to load, an embedding is
  stale, or a scoring dependency times out? Can an operator flip a kill-switch to a deterministic
  fallback without deploying code?
- **Real API & service contract alignment:** Do endpoints, fields, storage tables, indices, and
  privacy or protected-attribute rules match the live service books and API contracts — and are any
  required API or UI deltas explicitly filed?
