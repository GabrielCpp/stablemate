# Assumptions

Never block on a question. When the problem, the domain facts or the code leave a choice
open, make the choice and go on.

The choices you knew you made are half the list. Then sweep for the ones you made without
noticing. Take the section 1 outcome, each invariant and each slice, and ask what must
already be true for it to work:

- **Time**: how long it takes to run, and how long before its value shows.
- **Inputs**: what must exist before it starts, and who or what produces that input.
- **Environment**: the machine, the credentials, the network and the data it needs.
- **Proof**: whether each proof case shows the value section 1 promised at the real user
  boundary, or a stand-in for it.

An answer already known to be false is a change to the design, not an assumption. Order
the rest by the cost of being wrong, the most expensive first. An assumption with no
basis and a high cost is the first thing to measure. Do that before you present when it
takes minutes.

An assumption has two owners. The choice it led to is stated on the page it shapes, as
what the system does. The assumption itself goes in your result: what you took to be
true, what the design does because of it, the evidence, and which pages to redo if it is
wrong. A story built on one names it in its context. A caller that keeps a record for the
work, such as a milestone's `grills/` folder, files the assumptions there.
