# Chain of responsibility

**Family**: Behaviour. **Owner**: the Handler.

**Applies when** a request goes past several handlers until one takes it, and the set or the
order of handlers changes.

**Use the cheaper thing when** the handlers are few and fixed. One function with one branch each
is easier to read.

## Roles

- **Handler**: the role with the handle operation.
- **Handler variant**: each handler.
- **Chain builder**: the one part that orders them.
- **Client**: the part that sends the request to the first.

## Rules

- **CH1.** Every handler has the same operation, and it either answers or passes the request on.
  Check: mechanical, over the handlers' signatures.
- **CH2.** A handler knows its successor by role, never by type. Check: mechanical, over the
  handlers' imports.
- **CH3.** The order is built in one place. Check: mechanical, over the construction sites of
  the handlers.
- **CH4.** A request no handler takes has one stated answer. Check: judged, per function.

## Claim

```markdown
- **Behaviour**: chain of responsibility, per `design-patterns` "Chain of responsibility".
  - Handler: ...
  - Handler variant: ...
  - Chain builder: ...
  - Client: ...
```
