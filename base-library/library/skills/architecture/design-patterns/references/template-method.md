# Template method

**Family**: Behaviour. **Owner**: the Template.

**Applies when** a framework owns the order of an algorithm, and a variant supplies some of its
steps by inheriting from the framework's base.

**Use the cheaper thing when** you own both sides. Pass the varying steps in, as a
[Strategy](strategy.md). Composition is the default and inheritance needs this reason.

## Roles

- **Template**: the base that owns the skeleton operation.
- **Hook**: each step a variant may supply.
- **Variant**: each subclass.

## Rules

- **TM1.** No variant overrides the skeleton operation. Check: mechanical, over the methods of
  every variant.
- **TM2.** A variant overrides hooks and nothing else. Check: mechanical, over the methods of
  every variant.
- **TM3.** Each hook is abstract, or its default does nothing and says so. Check: mechanical,
  over the template's hook bodies.
- **TM4.** A variant calls no hook itself. The skeleton does. Check: judged, per class.
- **TM5.** A variant inherits from the template directly. No variant inherits from a variant.
  Check: mechanical, over the bases of every variant.

## Claim

```markdown
- **Behaviour**: template method, per `design-patterns` "Template method".
  - Template: ...
  - Hook: ...
  - Variant: ...
```
