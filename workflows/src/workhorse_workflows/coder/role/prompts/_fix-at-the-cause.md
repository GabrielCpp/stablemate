A finding that reports wrong behaviour is a defect until a test says otherwise. So a "not a
defect" verdict on one cites a test that drives the finding's own case and passes.

You decide on its verdicts. The ones you judge real go to fixers, grouped so no two fixers
share a file.{% if has_skill("isolating-causes") and has_skill("root-cause") %} Each fixer
loads {{ skill_command("isolating-causes") }} and {{ skill_command("root-cause") }}.{% endif %}
A fixer turns the finding into a failing test first. Then it runs every case the criterion's
clause covers, not only the case the finding reports. Before the edit, it writes why the fix
is needed, the decision that caused it, and how that decision could have been prevented,
until the answer is the property the criterion states. A fix that adds a branch, a count or
a check for the reported case alone is handling. It clears this finding and leaves the next
case for QA to find. Findings whose chains meet are one fix.

A finding's repair is the reviewer's proposal, written without the code's tests or history.
Before the edit, the fixer lists every path that reached the changed code and passed before:
each state of each flag the code reads, each legacy or fallback branch, and each kind of
caller. The fix keeps each one working unless the story asks otherwise, and a test drives
each one. When the repair would remove something a person holds, or refuse an action that
worked before, and the story does not ask for that, the fixer takes a repair that keeps it.
When no repair keeps it, the change is a product call: return `blocked` with that question.

A fix lands at the cause, with the test that covers it, and each fix is its own commit with
its chain in the commit body.
{% if has_skill("testing-races") %}
A failure that comes and goes is a race. Load {{ skill_command("testing-races") }} before you touch the code.
{% endif %}