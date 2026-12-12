# By kind

**Groups code by** what a part is: a value, a port, a factory, a step.

**Claim it when** one ring or one feature holds more modules than a reader takes in at once,
and the kinds depend on each other in one direction.

**Skip it when** the folder would hold one module, or the kinds import each other both ways.
A kind folder with no dependency rule is a drawer.

## Rules

- **K1.** The claim lists each folder with the words a page's claim opens with to land there.
  A page whose claims open with none of them sits beside the folders. Check: mechanical, over
  the claims.
- **K2.** Each `Structure` claim that opens with a listed word lands the page's module in that
  folder. When none does, the first `Creation` or `Behaviour` claim that opens with a listed
  word decides, so a port that is also a step is a port. Check: mechanical, over the claims.
- **K3.** The claim lists the folders in dependency order. A folder imports only from the
  folders listed before it. Check: mechanical, over imports.
- **K4.** A folder is named for a kind the design holds. The names of "Shared code has an
  owner" are refused. Check: mechanical, over the claim.

## Claim

```markdown
- **Structure**: by kind, per `code-organization` "By kind".
  - models: value types
  - ports: port
  - factories: factory, abstract factory
```
