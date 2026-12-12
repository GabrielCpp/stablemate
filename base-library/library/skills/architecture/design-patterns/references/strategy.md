# Strategy

**Family**: Behaviour. **Owner**: the Strategy.

**Applies when** one operation has several interchangeable algorithms, and the choice is made at
run time or by configuration.

**Use the cheaper thing when** the algorithm is one function with no state. Pass the function.

A strategy does the work. A [Factory](factory.md) returns the thing that will.

## Roles

- **Strategy**: the role with the one operation.
- **Strategy variant**: each algorithm.
- **Context**: the part that holds a strategy and calls it.
- **Chooser**: the one part that names a variant.

## Rules

- **ST1.** The context holds the strategy as an argument typed as the role. Check: mechanical,
  over the context's constructor or signature.
- **ST2.** The context names no variant. Check: mechanical, over the context's imports.
- **ST3.** What varies between two variants is logic. Two variants that differ only in literals
  are one variant with data, per `code-structure` "1.9". Check: judged, per pair of classes.
- **ST4.** The strategy role has one operation. A second one is a second role. Check:
  mechanical, over the role's members.

## Claim

```markdown
- **Behaviour**: strategy, per `design-patterns` "Strategy".
  - Strategy: ...
  - Strategy variant: ...
  - Context: ...
  - Chooser: ...
```
