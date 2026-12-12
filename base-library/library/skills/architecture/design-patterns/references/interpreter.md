# Interpreter

**Family**: Behaviour. **Owner**: the Expression.

**Applies when** rules change more often than code ships, so they are written as data in a small
language and evaluated.

**Use the cheaper thing when** the rules change with the code. Write them as functions.

## Roles

- **Expression**: the closed set of node types of the language.
- **Parser**: the part that turns text or data into expressions.
- **Evaluator**: the part that computes an answer from expressions.
- **Context**: the values an evaluation may read.

## Rules

- **IN1.** The set of expression types is closed and stated. Check: mechanical, over the
  subclasses or the union of the expression.
- **IN2.** The parser and the evaluator are separate parts, and the evaluator imports no parser.
  Check: mechanical, over the evaluator's imports.
- **IN3.** An evaluation reads the context and changes nothing. Check: judged, per method.
- **IN4.** An invalid program is refused when it is parsed, with the place of the fault. Check:
  judged, per function.

## Claim

```markdown
- **Behaviour**: interpreter, per `design-patterns` "Interpreter".
  - Expression: ...
  - Parser: ...
  - Evaluator: ...
  - Context: ...
```
