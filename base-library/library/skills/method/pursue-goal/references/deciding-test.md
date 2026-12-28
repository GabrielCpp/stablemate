# Can this test decide?

Load this reference from [../SKILL.md](../SKILL.md) before a test judges a bet, a prototype,
or a track. A test that cannot tell a right candidate from a wrong one spends the budget and
ends good ideas. Write the answers beside the test in `TRACKS.md` before its first run. Reuse
them while the test and its conditions stay the same.

## The ends of the scale

- **A known good passes (instrument ceiling).** Before Bet 1's first candidate run, run the
  best known performer, or a correct answer made by hand, through the test harness and
  verify the harness actually loads, invokes, and scores the candidate build without silent
  fallback or timeout. That reading is the test's **ceiling**. When the ceiling sits below
  the bar, the test can rank candidates and cannot show that one reaches the bar. Change the
  test before judging any candidate by it.
- **A known bad fails.** Run the unchanged system or a deliberately wrong answer. When it
  passes, the test reads something other than the goal.
- **A stand-in agrees.** When the test replaces the operator's benchmark with a part, a proxy
  or a later starting point, show on records already paid for that the two rank known
  performers alike.

## Minimum-viable capability before noisy or adversarial benchmarks

Before running a new or floor-bound system against a strong opponent, production traffic, or
an expensive noisy end-to-end suite, prove it clears a **minimum-viable capability check**
on an easy, isolated, or unopposed input (a trivial baseline, synthetic fixture, or
single-actor task).

- If the candidate still sits at the floor (zero completions, zero wins, or total failure)
  on the minimum-viable check, do not spend budget on full-suite runs. Isolate the missing
  foundational capability first with `isolating-causes`.
- Move up to the harder benchmark only after the candidate reliably clears the easy rung.
  When an experiment fails at the hard rung, check whether it broke the easy rung before
  interpreting noisy end-to-end variance.

## Enough runs for the decision

A check that gives the same answer every time needs one run. For any other test, write
before the first run:

1. The two results it must tell apart, such as today's figure and the bar.
2. The chance of a wrong verdict each way at the planned number of runs, computed from the
   spread in `PROFILE.md` or from the odds of the counted outcome.
3. The reading that passes, the reading that kills, and the band between them that settles
   nothing.

When a wrong verdict is likelier than the bet can bear, take the cheapest repair that works:
compare on identical inputs pair by pair, read a finer measure that a paid record shows
moving with the goal, or add runs. When none fits the budget, record the result as a
**hint**. A hint orders the next tracks. It never ends a bet and never confirms a cause.

A few runs can always show a crash, a broken output, or a forbidden means. Use a small first
batch for those alone.

Done when `TRACKS.md` holds the verified instrument ceiling, the known bad reading, the
minimum-viable capability rung (when starting from the floor), the two results, the chance
of error each way, and the pass, kill and unsettled readings.
