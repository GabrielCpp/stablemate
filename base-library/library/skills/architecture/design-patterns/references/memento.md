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

## Claim

```markdown
- **Behaviour**: memento, per `design-patterns` "Memento".
  - Originator: ...
  - Memento: ...
  - Caretaker: ...
```
