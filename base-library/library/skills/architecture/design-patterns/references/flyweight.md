# Flyweight

**Family**: Structure. **Owner**: the Flyweight.

**Applies when** a measurement shows that many equal values cost too much memory, and the values
never change.

**Use the cheaper thing when** no measurement asks for it. Plain values are easier to read.

## Roles

- **Flyweight**: the shared, unchanging value.
- **Pool**: the part that hands out one instance per distinct value.
- **Client**: the part that asks the pool.

## Rules

- **FW1.** A flyweight cannot change after it is built. Check: mechanical, over the value's
  mutability.
- **FW2.** A client takes a flyweight from the pool and never constructs one. Check: mechanical,
  over the construction sites.
- **FW3.** What differs from one use to the next is passed to the operation and never stored on
  the flyweight. Check: judged, per class.

## Example

A map draws a million trees of twelve species.

```mermaid
classDiagram
    class SpeciesPool {
        +species(name) Species
    }
    class Species {
        <<immutable>>
        +picture
        +draw(position, height)
    }
    SpeciesPool o-- "12" Species
    ForestMap ..> SpeciesPool : asks
    ForestMap ..> Species : draws
```

A species never changes (FW1). The map asks the pool and creates no species (FW2). Position and
height differ per tree, so they arrive with `draw` and are not fields (FW3).

## Claim

```markdown
- **Structure**: flyweight, per `design-patterns` "Flyweight".
  - Flyweight: Species
  - Pool: Species Pool
  - Client: Forest Map
```
