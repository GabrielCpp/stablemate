---
name: find-levers
description: "Load before saying a goal needs a redesign or the current structure does not allow it, when a plan only moves, filters, ranks or repairs what already exists, or when two attempts at one stage fell short. Lists what the system sets itself against what it was given."
argument-hint: "[the goal, and the plan or attempt that fell short]"
tags: [process, design]
---

# Find levers

A plan stays inside the space its author can see. The author sees the system as it stands:
its modules, its data shapes, the order of its stages, the decisions that built it, the
stage where the symptom shows and the measure that reports it. The plan treats each as a
**given** and designs around it. Many of them are not given by anyone. They are choices the
system makes, and one of them is often the cheapest way to the goal.

A **lever** is a value or a choice the system makes itself that moves the outcome. A lever
hides as a given because the code that sets it reads like plain data: a count, a size, a
price, a threshold, a default, an order.

[[brainstorm]] widens the options inside a problem as stated and counts every written
constraint as narrowing. This skill checks the constraints first. [[step-back]] judges
attempts after they have failed. This one runs before the first attempt, or between two.

Out of the box here means outside the author's habits and inside the owner's rules. A rule
the owner stated stands in every step below.

## 1. Write the outcome where it is felt

Name the outcome as the person it serves experiences it, and the reading that shows it. A
reading taken at one stage shows only that stage's levers. A reading that counts one kind of
thing hides every lever on the other kinds.

Done when one sentence names the outcome and one reading, taken at the whole, shows it.

## 2. List the givens

A given is whatever the current plan holds still. Ask of the plan what it moves and what it
leaves where it is. Sweep five sources:

- **Structure.** Modules, schemas, the order of stages.
- **Data.** What arrives, and what looks like input.
- **The past.** Earlier decisions and the shape they left.
- **The stage.** The place the symptom shows, where the fix went by habit.
- **The measure.** What the reading counts.

Done when the list holds a given from each source, or says why a source has none.

## 3. Sort each given by its owner

| Owner | Test | Standing |
| --- | --- | --- |
| **Stated** | The owner said it in words. Quote it. | Binds. |
| **Reasoned** | A written reason exists and holds today. Cite it. | Binds. |
| **Inherited** | It exists and no record says why. | Open. It is a past choice made under conditions that may have changed. |
| **Assumed** | You inferred it from how the code looks. | Open until read. |

The test for the sort is who can say change it and have it changed. A given nobody outside
this change can lift is inherited.

Done when every given carries its owner and its evidence: the quote, the record or none found.
Stated and reasoned givens bound the search. Everything else is open.

## 4. Find the dials

A **dial** is a quantity the system writes, as opposed to one it reads from outside. Find it
by assignment: for each quantity the outcome depends on, find the line that sets it. A value
the system's own code or configuration sets is a dial. A value that arrives from a source the
owner does not control is a given. A value read from a dataset is a dial in one respect: the
system chose which data to read and how to apply it.

Then walk the outcome backward from where it is felt. List each place between the inputs and
the reading where it is decided, with the values set there. A repair made after the place
that decided the outcome is bounded by what that place left, because a stage cannot hand out
what an earlier stage did not make. The lever sits upstream, or sideways in another thing
that feeds the same reading.

A delivery service wants even waits across customers. The plan re-routes drivers, which moves
what exists. The promised window at checkout is a value the service sets itself, and it
decides the wait a customer judges against. The window is a dial the routing plan never lists.

Done when each open given carries the dials it holds, or the line none, bound by a stated or
reasoned given.

## 5. Price the dials

For each dial write the direction it moves the reading, the size, and what else reads the
value. Take the size from the smallest reading that settles it. A dial's cost is the
readers it moves along with the outcome.

Rank by reach over cost. Hand the top dials to [[brainstorm]] for mechanisms, or build the
first.

Done when every dial has a priced line and the top one is named with the reading that chose it.

## 6. Say no only with the list

A claim that the goal cannot be met inside the current structure carries two things: the
stated and reasoned givens that bind, and for every dial found the reading that shows it
falls short. A reason such as the change being larger than planned is a cost to weigh, and
it leaves the dial on the list.

## Smells

- The structure, the format or the schema is named as the reason, with no owner and no date.
- Every attempt sits at the same stage.
- The plan moves, filters, ranks or repairs what exists and sets no value.
- The lever list matches the module list.
- The measure counts one kind of thing and the plan touches only that kind.
- A past decision is cited as the reason and nobody can say what it was for.
- Each dial found is a value read from data, with no question of how the system chose it.
