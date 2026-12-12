# Facade

**Family**: Structure. **Owner**: the Facade.

**Applies when** several clients need the same few operations over a subsystem of many parts.

**Use the cheaper thing when** one client needs one part. It calls that part.

## Roles

- **Facade**: the part that offers the few operations.
- **Subsystem part**: each part the facade calls.
- **Client**: each part that calls the facade.

## Rules

- **FC1.** A client imports the facade and no subsystem part. Check: mechanical, over the
  clients' imports.
- **FC2.** The facade adds no rule. It orders calls and passes results. Check: judged, per
  method.
- **FC3.** Every operation of the facade has a client. Check: mechanical, over the callers of
  each operation.

## Claim

```markdown
- **Structure**: facade, per `design-patterns` "Facade".
  - Facade: ...
  - Subsystem part: ...
  - Client: ...
```
