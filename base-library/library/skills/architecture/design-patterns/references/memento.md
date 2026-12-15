# Memento

**Family**: Behaviour. **Owner**: the Originator.

**Applies when** a part's state must be saved and put back later, by a part that may not read
it.

**Use the cheaper thing when** the state is one public value. Keep a copy of the value.

## Roles

- **Originator**: the part whose state is saved.
- **Memento**: the saved state.
- **Caretaker**: the part that keeps mementos and hands one back.

## Rules

- **MM1.** A memento does not change after it is made. Check: mechanical, over the memento's
  mutability.
- **MM2.** Only the originator reads what a memento holds. Check: mechanical, over attribute use
  on the memento.
- **MM3.** Restoring a memento gives the state the originator had when it was made. Check:
  judged, per method.
- **MM4.** The caretaker states how many mementos it keeps. Check: judged, per class.

## Example

A puzzle can go back to an earlier position.

```mermaid
classDiagram
    class Puzzle {
        +move(piece)
        +save() SavedPosition
        +restore(saved)
    }
    class SavedPosition {
        <<immutable>>
        -pieces
    }
    class UndoList {
        +limit = 50
        +push(saved)
        +pop() SavedPosition
    }
    Puzzle ..> SavedPosition : creates and reads
    UndoList o-- "0..50" SavedPosition
```

A saved position never changes (MM1). Its content is private, and the undo list holds it without
reading it (MM2). `restore` takes back what `save` gave (MM3). The list states its limit (MM4).

## Claim

```markdown
- **Behaviour**: memento, per `design-patterns` "Memento".
  - Originator: Puzzle
  - Memento: Saved Position
  - Caretaker: Undo List
```
