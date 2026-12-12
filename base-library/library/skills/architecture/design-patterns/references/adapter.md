# Adapter

**Family**: Structure. **Owner**: the Port.

**Applies when** a part must use something whose interface it does not own, such as a library, a
service or a file format, through a role the core states.

**Use the cheaper thing when** the thing is the language's own library and no second
implementation or test double is needed.

## Roles

- **Port**: the role the core states.
- **Adapter**: the part that fills the port with the adaptee.
- **Adaptee**: the library, service or format behind it.
- **Client**: the core part that calls the port.

## Rules

- **AD1.** The adapter fills every operation of the port and offers no other public one. Check:
  mechanical, over the adapter's public members.
- **AD2.** Only the adapter imports the adaptee. Check: mechanical, over the imports of every
  other module.
- **AD3.** No type or error of the adaptee crosses the port. The adapter translates both. Check:
  mechanical, over the port's signatures and the adapter's raises.
- **AD4.** The adapter holds no rule of the domain. Check: judged, per class.

## Claim

```markdown
- **Structure**: adapter, per `design-patterns` "Adapter".
  - Port: ...
  - Adapter: ...
  - Adaptee: ...
  - Client: ...
```
