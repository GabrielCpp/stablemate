# Builder

**Family**: Creation. **Owner**: the Builder.

**Applies when** a value takes several steps or optional parts to build, and it is invalid until
the last one is set.

**Use the cheaper thing when** a constructor with named arguments and defaults says it all.

## Roles

- **Builder**: the part that collects the pieces and builds the product.
- **Product**: the finished value.
- **Client**: the part that feeds the builder and takes the product.

## Rules

- **B1.** One operation returns the product, and the product does not change after it. Check:
  mechanical, over the return type and the product's mutability.
- **B2.** The builder refuses to build while a required piece is missing, and names the piece.
  Check: judged, per class.
- **B3.** The builder shows no product before the build operation. Check: mechanical, over the
  builder's public attributes.
- **B4.** One builder builds one product. A second product starts from a new builder. Check:
  judged, per class.

## Claim

```markdown
- **Creation**: builder, per `design-patterns` "Builder".
  - Builder: ...
  - Product: ...
  - Client: ...
```
