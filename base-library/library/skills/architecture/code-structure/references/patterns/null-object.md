# Null Object

**Family**: Behaviour. **Owner**: the Base interface.

**Applies when** an optional collaborator (telemetry, logger, cache, notifier) would otherwise require `if dep is not None:` checks at two or more call sites.

**Use the cheaper thing when** only one call site checks for absence and nothing else shares the collaborator.

## Roles

- **Base**: the interface callers depend on.
- **Null**: the no-op subclass that satisfies Base and does nothing.
- **Dependency**: the parameter or attribute name callers receive.
- **Composition Root**: the one place that picks the real implementation or Null.

## Rules

- **NO1.** The Null class subclasses or implements Base. Check: mechanical, over the class bases.
- **NO2.** Call sites outside the Composition Root do not repeat `if dep is not None:` or `if dep is None:` checks. Check: mechanical, over AST call sites.

## Claim

```markdown
- **Behaviour**: null object, per `code-structure` "Null Object".
  - Base: Telemetry
  - Null: NullTelemetry
  - Dependency: telemetry
  - Composition Root: build_run
```
