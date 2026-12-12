# Mediator

**Family**: Behaviour. **Owner**: the Mediator.

**Applies when** several parts must coordinate, and each would otherwise know all the others.

**Use the cheaper thing when** two parts talk. One calls the other.

## Roles

- **Mediator**: the part that coordinates.
- **Colleague**: each part that talks through it.

## Rules

- **MD1.** A colleague imports the mediator role and no other colleague. Check: mechanical, over
  the colleagues' imports.
- **MD2.** A colleague receives the mediator as an argument typed as the role. Check:
  mechanical, over the colleagues' constructors.
- **MD3.** The mediator holds coordination and no rule that belongs to one colleague. Check:
  judged, per class.

## Claim

```markdown
- **Behaviour**: mediator, per `design-patterns` "Mediator".
  - Mediator: ...
  - Colleague: ...
```
