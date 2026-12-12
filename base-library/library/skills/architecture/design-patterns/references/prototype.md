# Prototype

**Family**: Creation. **Owner**: the Prototype.

**Applies when** new values are made by copying a configured exemplar and changing a little.

**Use the cheaper thing when** the language copies a value with changes in one call, such as a
dataclass `replace`.

## Roles

- **Prototype**: the role with the copy operation.
- **Exemplar**: each configured value that is copied.
- **Client**: the part that asks for a copy.

## Rules

- **PT1.** The copy has the type of the exemplar and shares no mutable part with it. Check:
  judged, per method.
- **PT2.** The client names the prototype role, never the concrete type. Check: mechanical, over
  the client's imports.
- **PT3.** An exemplar does not change once a client can copy it. Check: judged, per class.

## Claim

```markdown
- **Creation**: prototype, per `design-patterns` "Prototype".
  - Prototype: ...
  - Exemplar: ...
  - Client: ...
```
