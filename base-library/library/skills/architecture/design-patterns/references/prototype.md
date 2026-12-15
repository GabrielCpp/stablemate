# Prototype

**Family**: Creation. **Owner**: the Prototype.

**Applies when** new values are made by copying a configured exemplar and changing a little.

**Use the cheaper thing when** the language copies a value with changes in one call, such as a
dataclass `replace`.

## Roles

- **Prototype**: the role with the copy operation.
- **Exemplar**: each configured value that is copied.
- **Client**: the part that asks for a copy.

## Rules

- **PT1.** The copy has the type of the exemplar and shares no mutable part with it. Check:
  judged, per method.
- **PT2.** The client names the prototype role, never the concrete type. Check: mechanical, over
  the client's imports.
- **PT3.** An exemplar does not change once a client can copy it. Check: judged, per class.

## Example

A level editor places copies of monsters that a designer tuned.

```mermaid
classDiagram
    class Placeable {
        <<interface>>
        +copyAt(position) Placeable
    }
    class Monster {
        +health
        +position
        +copyAt(position) Placeable
    }
    class TunedOgre {
        <<instance of Monster>>
    }
    class TunedBat {
        <<instance of Monster>>
    }
    Placeable <|.. Monster
    Monster <.. TunedOgre
    Monster <.. TunedBat
    LevelEditor ..> Placeable : copies
```

`copyAt` gives a new monster that shares no mutable part with the first (PT1). The editor points at
the role and not at Monster (PT2). The tuned ogre and bat are fixed before the editor opens (PT3).

## Claim

```markdown
- **Creation**: prototype, per `design-patterns` "Prototype".
  - Prototype: Placeable
  - Exemplar: Tuned Ogre, Tuned Bat
  - Client: Level Editor
```
