# The planning graph from a node — the in-process `ostler` API

The planning-graph branch of [`stablemate-workhorse-workflows`](../SKILL.md): why a node commands ostler as a
library rather than a subprocess, the facade calls a node actually makes, the snapshot and
cache semantics that decide what a read sees after a mutation, and the lazy-imported QA /
artifact / edit subsystems. Reached when a node reads or mutates anything under `docs/`. The
full verb→method reference is the [[ostler]] skill.

Don't shell out to the `ostler` CLI — no `subprocess.run(["ostler", …])`, no
`kit.run_tool(["ostler", …])`, no local `ostler_json`/`ostler_run` helper scraping
`--json` out of stdout with `raw_decode`. `ostler` is a dependency of the workflow
distribution, so command the planning graph **as a library** through the `Ostler` facade — it
returns plain Python objects (`dict`/`list`/`str` and `Result`), and an in-process test
fakes it by patching the class:

```python
from ostler import Ostler

okf = Ostler(root)                         # root discovered upward, like `ostler -C DIR`
milestone = okf.select_milestone("authored", "")  # the one with that status, or the one named; raises when none or several fit
epics   = okf.milestone_epics()            # ["epic-a", …]            (every epic the milestones list, in order)
stories = okf.list("story", epic="epic-a") # [{"slug","status",…}]    (ostler list --type story)
spec    = okf.spec_path("01-foo")          # "<artifacts_dir>/epics/<epic id>/stories/<story id>/spec" (ostler path spec)
report  = okf.doctor(epic="epic-a")        # dict, == doctor --json's report

res = okf.create_story("epic-a", "02-baz", "Baz", covers=["seed-1"])  # Result(.ok, .entity_id, .message)
okf.update_story("02-baz", title="Baz", covers=["seed-1"], depends=["01-foo"])
okf.delete_epic("epic-a")
okf.add_seed("epic-a", "seed-2", status="researched", meta={"sourceRecord": "…"})
okf.set_status("01-foo", "QA passed")
```

The graph is a **snapshot** read at load time: reads reuse one cached snapshot (the win over
a subprocess-per-call); mutations (`create_*` / `update_story` / `delete_*` / `add_seed` / `set_status` / `backlog_*` /
`settle_review`) apply against a fresh load and invalidate the cache, so the next
read sees them (`reload()` forces a refresh). A read never returns `None` — on a genuinely
unloadable graph the call raises `(OSError, ValueError, RuntimeError)`; catch that to take a
fallback (e.g. a JSON sidecar). Don't paper over an empty result as "unavailable": `[]` means
an empty list, a raise means unreadable.

QA / artifact / edit subsystems live on the same facade, **lazy-imported** so the read path
never loads the QA/vet machinery: `okf.qa_validate(plan, spec=…)`,
`okf.qa_run(plan, spec=…)`, `okf.artifact_vet(kind, spec)`,
`okf.settle_review(slug, write=True)`.

**A check answers, it does not raise.** Those methods — plus `okf.doctor()`, which reports the graph rather than a story — all return a `QaOutcome`:
`.ok` (the verdict), `.status`, `.message` (the line the CLI prints), `.data` (the payload the
CLI would `--json`, including an unloadable book). So a node calls the method and branches on
a field; there is no adapter in between and nothing to wrap in
`except (OSError, ValueError, RuntimeError)`. Branch on `status == "invalid"` where "the check
never ran" must not read as "the check found nothing". Full verb→method reference: the
`ostler` skill.
