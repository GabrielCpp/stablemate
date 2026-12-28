# Goal configuration and benchmark contract

Read this reference from [../SKILL.md](../SKILL.md) when setting up a new tuning session
or writing the benchmark wrapper consumed by [../scripts/perf_runner.py](../scripts/perf_runner.py).

## `goal.toml` example

Copy and adapt into `STATE_DIR/goal.toml` (outside git history):

```toml
name = "acme-worker-batch"
metric = "p50_ms"
direction = "lower"          # "lower" or "higher"
target = 800.0               # optional; sets goal_hit=true when full tier reaches it
min_gain_pct = 2.0           # minimum % improvement to classify as PASS_WIN
min_hotspot_pct = 5.0        # refuse standalone full evals on smaller hotspots
checkin_minutes = 60         # interval for checkin_due=true reports
timeout_seconds = 900        # per-command timeout for verify, measure, and profile

allow_edit = ["src/**"]
forbid_edit = ["tests/**", "benchmarks/**", ".perf/**"]

[commands]
# Must exit 0 before any measurement runs (tests, golden checks, invariant checks).
verify = "pytest -q"
# Fast screening benchmark; prints JSON containing `metric`.
measure_fast = "python3 bench.py --tier fast"
# Authoritative benchmark; prints JSON containing `metric` (and optional `cases`).
measure_full = "python3 bench.py --tier full"
# Optional: prints a compact hotspot breakdown to stdout for current_profile.txt.
profile = "python3 bench.py --profile"
```

## Field rules

- **`allow_edit` / `forbid_edit`**: git-relative glob patterns checked against
  `git status --porcelain` before every `eval`. Keep tests, golden baselines, and
  benchmark harnesses in `forbid_edit` so an optimization cannot pass by weakening its own
  check.
- **`min_hotspot_pct`**: enforced by `perf_runner.py eval --tier full` unless `--batch`
  is passed. Prevents spending authoritative benchmark minutes on negligible code paths.
- **`target`**: omit if exploring an open-ended speedup; set a concrete number when the
  operator gives a latency, memory, or throughput goal.

## Benchmark JSON stdout contract

`measure_fast` and `measure_full` may print normal logs before the result, as long as the
final JSON line (or full stdout) is a JSON object containing `metric`:

```json
{
  "p50_ms": 742.5,
  "cases": {
    "case_a": 710.2,
    "case_b": 774.8
  }
}
```

- When `cases` is present (mapping case names to numeric readings), `perf_runner.py eval`
  computes paired per-case deltas (`median_gain_pct`, `min_gain_pct`, `max_gain_pct`,
  `wins`, `losses`) against the current best reading so a regression on one workload
  cannot hide behind an average.
- Extra keys (such as determinism hashes, `exact_match`, or per-stage timings) are
  preserved verbatim in `STATE_DIR/state.json` and `STATE_DIR/ledger.jsonl`.
