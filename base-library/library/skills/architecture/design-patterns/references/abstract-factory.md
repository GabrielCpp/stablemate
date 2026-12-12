# Abstract factory

**Family**: Creation. **Owner**: the Family.

**Applies when** two or more factories must change together, and one choice selects the set.

**Use the cheaper thing when** there is one factory. Use [Factory](factory.md) alone.

## Roles

- **Family**: the role that returns one product per operation.
- **Family variant**: one coherent set. There are at least two.
- **Product**: each role a family operation returns.
- **Client**: the part that asks the family for products and uses them.
- **Chooser**: the one part that names a family variant.

## Rules

- **AF1.** Every family operation returns a product role, never a variant's own type. Check:
  mechanical, over each operation's return type.
- **AF2.** The client receives the family as an argument typed as the role, and builds no
  product variant. Check: mechanical, over the client's imports and construction sites.
- **AF3.** Only the chooser and the family variants name a product variant or a family variant.
  Check: mechanical, over the imports of every other module.
- **AF4.** Every family variant takes the same constructor arguments, so the chooser builds any
  of them the same way. Check: mechanical, over the constructors.
- **AF5.** A family variant holds no logic beyond choosing and building its products. Check:
  judged, per class.
- **AF6.** Two family variants that return the same products are one variant. Check: mechanical,
  over the returned types.

## Claim

```markdown
- **Creation**: abstract factory, per `design-patterns` "Abstract factory".
  - Family: ...
  - Family variant: ...
  - Product: ...
  - Client: ...
  - Chooser: ...
```
