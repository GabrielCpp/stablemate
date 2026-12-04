# Proof bars by surface

Pick the surface the user crosses. Use the repository's own stack or QA skills for the specific commands and drivers.

## Interactive UI (web, desktop, mobile)

- **Boundary:** Real built and served application in a real browser, simulator, or device. Start from the real entry screen and real authentication or navigation flow.
- **Evidence:**
  - Screenshots or recordings of entry state, key interaction, final result, and at least one error or empty state, captured with realistic populated data (not empty or minimal stubs).
  - For web UI changes, capture and open screenshots at both desktop (`1920x1080`) and compact laptop (`1280x720`) viewports, including every opened modal, drawer, or popover.
  - Visual inspection notes confirming readable text, layout, alignment, no clipping or overflow, active modals contained inside viewport bounds with visible footer actions, dark-theme native controls (`<select>`, `<option>`, checkboxes) rendering dark computed backgrounds, and correct state after reload when persistence applies.
  - Accessibility scan (axe) run on every newly added or opened interactive state (modals, drawers, tabs), not only initial page load.
  - Clean console and network logs: zero uncaught exceptions, zero failed requests or 5xx responses during the flow.
  - For new screens or major layout rewrites, include a fresh-context visual audit by a subagent given only the rendered screenshots and the UI skills.
- **Stand-ins to reject:**
  - Component test DOM snapshots or mocked API responses that skip real backend wiring.
  - Deep-linking directly to a target screen past broken navigation or auth.
  - Saving screenshots without opening and visually inspecting them.
  - Running axe only on initial page load while leaving new modals or dynamic states unscanned.

## CLI or developer tool

- **Boundary:** Real built or installed executable invoked from a fresh shell in a realistic working directory, with real environment and config files.
- **Evidence:**
  - Exact copy-pasteable command line.
  - Verbatim stdout, stderr, and exit code.
  - Inspected output files or side effects read back after the command exits.
  - Error path showing non-zero exit code and actionable error text on bad input.
- **Stand-ins to reject:**
  - Calling an internal entry function inside a unit test harness.
  - Running only against an empty directory with one-line stub inputs.
  - Checking exit code 0 without inspecting the generated output or state.

## HTTP, RPC, or network service

- **Boundary:** Real running service wired to its real store, migrations, and collaborators, called over real network requests.
- **Evidence:**
  - Exact request (method, path, headers excluding secrets, body).
  - Real status code and response payload.
  - Persisted state read back through the public read path, including after a service restart when durability is promised.
  - Clean service logs with no unhandled errors or partial writes.
  - Refusal path showing the expected 4xx or domain error and unchanged state.
- **Stand-ins to reject:**
  - In-process test clients backed by in-memory fakes.
  - Asserting status 200 without reading back the side effect.

## Library, SDK, package, or generated artifact

- **Boundary:** Clean external consumer installing, importing, or loading the built package or generated output (configs, schemas, docs, skills) as a real user would.
- **Evidence:**
  - Consumer setup and exact invocation using only the public surface.
  - Verbatim output or behaviour observed by the consumer.
  - Error message observed on invalid usage or bad input.
- **Stand-ins to reject:**
  - Importing internal modules directly from the source tree instead of the built or installed artifact.
  - Validating syntax alone without exercising the artifact in its real consumer.

## Data pipeline, migration, or batch job

- **Boundary:** Real job executed end to end on realistic-scale, messy, or pre-existing data (existing rows, nulls, duplicates, special characters, edge dates).
- **Evidence:**
  - Summary of real input shape and volume.
  - Execution transcript, exit status, and duration.
  - Output counts plus spot-checked real records proving transformation accuracy.
  - Re-run or idempotency proof when safe re-execution is promised.
- **Stand-ins to reject:**
  - Running on two clean synthetic rows.
  - Checking row counts without inspecting record contents.

## Internal refactor or performance change

- **Boundary:** The real user-facing surface above the refactored layer (UI, CLI, API, or consumer).
- **Evidence:**
  - Proof that existing user flows still work identically at the real boundary.
  - Before-and-after measurements (latency, memory, artifact size, throughput) collected on the same realistic input when a budget move was promised.
- **Stand-ins to reject:**
  - Green unit tests with no run of the real user flow.
  - Microbenchmarks of isolated functions that never exercise the real end-to-end path.
