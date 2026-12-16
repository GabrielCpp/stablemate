# When the design is at fault

Some effects show on every case. Each part does what it was written to do, each fix gains a
little or nothing, and no passing case exists to contrast with. The cause is then in what the
design can do, and it is found by asking which of its **abilities** runs out first.

The loop of Phase 1 is still the benchmark that reports the effect. Runs already recorded that
show it count as red. What changes is the set of
hypotheses and the way one is confirmed.

## 1. The four abilities

Anything that turns a situation into an outcome needs four abilities. Write one line for each,
in the design's own terms, with the place in the code or the process that holds it:

| Ability | The question | What its fault looks like |
| --- | --- | --- |
| **Express** | Can the design state the good answer at all? | The good answer has no form in its inputs, options or output |
| **Find** | Does it reach the good answer among those it can state? | It rates the good answer higher and returns another |
| **Judge** | Does it rate the good answer above its own? | It had the good answer in hand and preferred a worse one |
| **Foresee** | Does what it counts on happen? | The outcome it expects and the outcome delivered part ways |

A design that chooses nothing still has express and foresee: what it can produce, and what it
takes for granted about the world around it.

## 2. A good answer to push through

Take the **exemplar** from the first of these that exists: a better performer's answer on the
same input, the outcome of an older version, a small case solved by exhaustion, an answer built
by hand with no limit on time. Replay it through the real benchmark first. An exemplar that does
not beat the design there is no exemplar. It may come from a source the product is forbidden to
use, because it measures and never ships.

The same input means the same start state, not the same name. A comparison with a performer on
other inputs, or under other rules, shows a gap and locates
nothing.

With no exemplar, start at **foresee**: set what the design expected beside what it got, case by
case, from its own records. Then build an exemplar by hand on the smallest case that shows the
effect.

## 3. Push it through, in order

The order below is the order of reasoning. When runs are dear, take first the one that costs
least and can still change the verdict.

When the outcome comes from a long series of decisions, first find the stretch that loses it.
Let the exemplar's author play up to a date and hand the state over to the design, then the
reverse. A lead that survives the handover puts the loss before that date, and one that melts
puts it after. This locates the decisions to push through. It is not the fault yet.

Run these in order and write down the figure each one gives. Each is a throwaway script that
calls the design's own code:

1. **Express.** Write the exemplar in the design's own terms, with nothing left out. What
   cannot be written is the finding. Name the missing form.
2. **Judge.** Let the design rate the exemplar and its own answer, on the same input. Then read
   both outcomes in the benchmark **at the date or scale where the operator feels the loss**. A
   design that prefers the worse outcome is at fault here. Its own rating is the suspect, so it
   settles nothing about which answer is better.
3. **Find.** When the design rates the exemplar higher and did not return it, start its search
   at the exemplar, then raise the effort tenfold.
4. **Foresee.** Compare expected with delivered for both answers. Where they part, find what the
   size of the miss follows: another part, the rival, time, the load. That is what the design
   takes for granted.

**Judge or foresee?** Look only at what the design counts, inside the span it counts it over.
When that came out as expected and the loss falls later, or in something it never counts, the
fault is judge: it stops counting too soon or counts the wrong thing. When what it counted did
not come out as expected, the fault is foresee. The two call for opposite repairs, so settle
this before naming either.

Run all four even when the first one fails. Two abilities can be short, and step 4 says which
one the loss comes from.

## 4. Confirm by lending the ability

A design fault is confirmed the way any cause is: take it away and the effect goes. Replace the
one ability with a **perfect stand-in** and leave the other three as they are: the missing form
added by hand, the real outcome in place of the rating, the exemplar as the start of the search,
the real world in place of the expectation. The stand-in may cheat, be slow and read what the
product may not, because it is a measurement and never ships.

- The figure reaches the bar, or most of the way: this ability is the cause.
- The figure hardly moves: the ability is short and is not the cause. Lend the next one.
- Only two together move it: the cause is both, and the next design changes both.

Read the figure over the full set of cases, beside the spread of the unchanged design. Set the
figure that confirms and the figure that clears the ability before the run.

Look for a loan the system already offers: a debug switch, an oracle mode, a recorded answer.
Where one real outcome costs a whole run, lend judgement on a sample: at a few decisions that
matter, carry the design's own top options through to the real end, keep the best one, and
compare it with the option the design picked. Read how much of the gap to the exemplar it
closes. Repeat each option enough to see its spread,
since the best of several noisy runs looks better than it is.

## 5. Hold it against the history

The named fault must explain the record. For each fix that failed, write in one line why this
fault made it fail. A fix it cannot explain is evidence for another ability. A fix that died on
a measure the fault itself bends, such as a short-term figure when the design judges too short,
is not dead: say so.

Done when one line holds the verdict: `Design fault: <ability>: <what the design cannot do, in
the operator's words>, shown by <the loan and its figure against today's>`, and the history is
explained. Without the loan the line reads `suspected`, and names the run that would settle it.
