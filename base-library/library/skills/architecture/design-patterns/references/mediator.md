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

## Example

Planes share one runway, and none of them talks to another.

```mermaid
classDiagram
    class Tower {
        <<interface>>
        +requestLanding(plane) Cleared or Wait
        +leftRunway(plane)
    }
    Tower <|.. AirportTower
    Airliner ..> Tower : asks
    Glider ..> Tower : asks
    Helicopter ..> Tower : asks
```

No arrow joins two aircraft (MD1). Each one knows the tower by its role (MD2). The tower decides
who lands next, and how to land stays with the aircraft (MD3).

## Claim

```markdown
- **Behaviour**: mediator, per `design-patterns` "Mediator".
  - Mediator: Tower
  - Colleague: Airliner, Glider, Helicopter
```
