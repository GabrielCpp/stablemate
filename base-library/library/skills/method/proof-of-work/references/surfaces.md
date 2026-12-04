# Proof bars by surface

Pick the surface the user crosses. Every surface requires **retained raw artifact files** saved in the proof bundle and linked from the Proof Report so a reviewer can verify each claim independently. Use the repository's own stack or QA skills for the specific commands and drivers.

## Interactive UI (web, desktop, mobile)

- **Boundary:** Real built and served application in a real browser, simulator, or device. Start from the real entry screen and real authentication or navigation flow.
- **Required retained artifacts:**
  - Saved screenshots (`.png` or `.jpg`) of entry state, key interaction, final result, and at least one error or empty state, captured with realistic populated data (not empty or minimal stubs).
  - Saved screenshots opened and inspected across the app's supported viewports or screen sizes (for example wide and compact desktop viewports, or mobile sizes when responsive), including every opened modal, drawer, or popover.
  - Saved video or screen recording (`.webm`, `.mp4`, or interactive browser trace) for multi-step flows, transitions, animations, scroll or drag interactions, or timing-sensitive UI behaviour where stills miss state changes or visual glitches.
  - Saved runtime or browser console log and network trace (for example HAR or request/response log) proving zero uncaught exceptions, zero failed requests, and zero 5xx responses during the flow.
  - Saved accessibility check output (for example an axe report on web, or the platform's accessibility scan) covering initial load and every newly added or opened interactive state (modals, drawers, tabs).
  - Visual inspection notes paired with the linked artifacts confirming readable text, layout, alignment, no clipping or overflow, opened overlays and modals contained inside viewport bounds with all actions visible and reachable, native controls and surfaces matching the active theme with readable contrast, and correct state after reload when persistence applies.
  - For new screens or major layout rewrites, include a fresh-context visual audit by a subagent given only the saved screenshots or recordings and the UI skills.
- **Stand-ins to reject:**
  - Prose descriptions of how the UI looked without saved screenshots or recordings, console and network logs, and accessibility check output.
  - Component test DOM snapshots or mocked API responses that skip real backend wiring.
  - Deep-linking directly to a target screen past broken navigation or auth.
  - Saving screenshots without opening and visually inspecting them.
  - Running accessibility checks only on initial page load while leaving new modals or dynamic states unscanned.

## CLI or developer tool

- **Boundary:** Real built or installed executable invoked from a fresh shell in a realistic working directory, with real environment and config files.
- **Required retained artifacts:**
  - Saved raw command-line trace file (`.log` or `.txt`, captured directly from the run via `tee`, `script`, or redirection) recording the exact copy-pasteable command line, working directory, verbatim stdout and stderr, and exit code.
  - Saved snapshot or diff of generated or mutated output files or read-back state after the command exits.
  - Saved raw command-line trace of at least one error path showing a non-zero exit code and actionable error text on bad input.
- **Stand-ins to reject:**
  - Paraphrased command output or a short inline snippet with no surviving full CLI trace file.
  - Calling an internal entry function inside a unit test harness.
  - Running only against an empty directory with one-line stub inputs.
  - Checking exit code 0 without inspecting the generated output or state.

## HTTP, RPC, or network service

- **Boundary:** Real running service wired to its real store, migrations, and collaborators, called over real network requests.
- **Required retained artifacts:**
  - Saved raw API call trace file (`.http`, `.log`, or `.json`, captured directly from the client or proxy with secrets redacted) recording exact request method, URL, headers, request body, verbatim status code, response headers, and full response payload.
  - Saved read-back API trace confirming persisted state through the public read path, including after a service restart when durability is promised.
  - Saved service log excerpt covering the run window proving no unhandled errors or partial writes.
  - Saved raw trace of a refusal path showing the expected 4xx or domain error and unchanged state on read-back.
- **Stand-ins to reject:**
  - Summarizing status codes or response fields in a table without keeping the raw request/response trace and service log.
  - In-process test clients backed by in-memory fakes.
  - Asserting status 200 without reading back the side effect.

## Library, SDK, package, or generated artifact

- **Boundary:** Clean external consumer installing, importing, or loading the built package or generated output (configs, schemas, docs, skills) as a real user would.
- **Required retained artifacts:**
  - Saved raw consumer execution trace (setup commands, exact invocation using only the public surface, verbatim stdout and stderr, exit code) plus a saved copy or excerpt of generated output when applicable.
  - Saved raw trace of the error path showing the message observed on invalid usage or bad input.
- **Stand-ins to reject:**
  - Claiming the package builds or imports without saving the consumer execution trace.
  - Importing internal modules directly from the source tree instead of the built or installed artifact.
  - Validating syntax alone without exercising the artifact in its real consumer.

## Data pipeline, migration, or batch job

- **Boundary:** Real job executed end to end on realistic-scale, messy, or pre-existing data (existing rows, nulls, duplicates, special characters, edge dates).
- **Required retained artifacts:**
  - Saved execution trace (command, input shape and volume summary, verbatim logs, exit status, and duration).
  - Saved output verification artifact (output counts plus verbatim spot-checked real records proving transformation accuracy).
  - Saved re-run or idempotency trace when safe re-execution is promised.
- **Stand-ins to reject:**
  - Reporting row counts in prose without keeping the execution trace and spot-checked output records.
  - Running on two clean synthetic rows.
  - Checking row counts without inspecting record contents.

## Internal refactor or performance change

- **Boundary:** The real user-facing surface above the refactored layer (UI, CLI, API, or consumer).
- **Required retained artifacts:**
  - Retained user-boundary proof artifacts (matching the relevant UI, CLI, API, or consumer surface above) proving existing user flows still work identically.
  - Saved raw before-and-after measurement files (benchmark transcripts, profiles, size or latency reports) collected on the same realistic input when a budget move was promised.
- **Stand-ins to reject:**
  - Quoting before-and-after numbers in a table without saving the raw measurement outputs.
  - Green unit tests with no run of the real user flow.
  - Microbenchmarks of isolated functions that never exercise the real end-to-end path.
