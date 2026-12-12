# Factory

**Family**: Creation. **Owner**: the Factory.

**Applies when** a client needs a value whose choice or construction is a rule of its own, and
that rule has more than one variant or is chosen at run time.

**Use the cheaper thing when** the value is built one way in one place. Call its constructor.

## Roles

- **Factory**: the role with the operation that returns a product.
- **Factory variant**: one way to choose or build. A factory with one variant names none.
- **Product**: the value type the operation returns.
- **Client**: the part that calls the operation.

## Rules

- **F1.** The operation returns the product type, and the client reads nothing else from the
  factory. Check: mechanical, over the return type and the client's attribute use.
- **F2.** The client names the factory role, never a variant. Check: mechanical, over the
  client's imports.
- **F3.** What varies between two variants is logic. Two variants that differ only in literals
  are one variant with data, per `code-structure` "1.9". Check: judged, per pair of classes.
- **F4.** The factory takes what the choice depends on as arguments of the operation. It holds
  no state that changes between calls. Check: judged, per class.

## Claim

```markdown
- **Creation**: factory, per `design-patterns` "Factory".
  - Factory: ...
  - Factory variant: ...
  - Product: ...
  - Client: ...
```
