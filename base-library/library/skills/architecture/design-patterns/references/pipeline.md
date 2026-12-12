# Pipeline

**Family**: Behaviour. **Owner**: the Runner.

**Applies when** work is a fixed order of steps, and each step needs only what the step before
produced.

**Use the cheaper thing when** steps branch on each other's outcome. That is a [State](state.md)
machine.

## Roles

- **Runner**: the part that calls the steps in order.
- **Step**: each part the runner calls, listed in order.
- **Carried value**: the type a step takes and returns.

## Rules

- **P1.** Every step takes the carried value and returns it, or returns the next step's input.
  Check: mechanical, over the step signatures.
- **P2.** A step calls no other step. Only the runner knows the order. Check: mechanical, over
  the imports and calls of each step.
- **P3.** The runner holds no rule of a step. It calls, passes on and returns. Check: judged,
  per function.
- **P4.** A step keeps nothing from one run to the next. Check: judged, per class or function.

## Claim

```markdown
- **Behaviour**: pipeline, per `design-patterns` "Pipeline".
  - Runner: ...
  - Step: ...
  - Carried value: ...
```
