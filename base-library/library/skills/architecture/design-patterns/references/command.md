# Command

**Family**: Behaviour. **Owner**: the Command.

**Applies when** a request must outlive the call that made it: it is queued, logged, retried or
undone.

**Use the cheaper thing when** the request runs now and is forgotten. Call the function.

## Roles

- **Command**: the role with the run operation.
- **Command variant**: each kind of request.
- **Invoker**: the part that holds commands and runs them.
- **Receiver**: the part a command acts on.

## Rules

- **CM1.** A command is a value that carries all it needs to run, and it does not change. Check:
  mechanical, over the command's mutability.
- **CM2.** The invoker calls the run operation and names no variant. Check: mechanical, over the
  invoker's imports and calls.
- **CM3.** A command with an undo restores exactly what its run changed. Check: judged, per
  class.
- **CM4.** A command names its receiver by role. Check: mechanical, over the command's fields.

## Example

A drawing program can undo each edit.

```mermaid
classDiagram
    class Edit {
        <<interface>>
        +run()
        +undo()
    }
    class MoveShape {
        <<immutable>>
        +shape
        +offset
    }
    class AddShape {
        <<immutable>>
        +shape
    }
    class Canvas {
        <<interface>>
    }
    History o-- "many" Edit
    Edit <|.. MoveShape
    Edit <|.. AddShape
    MoveShape ..> Canvas : acts on
    AddShape ..> Canvas : acts on
```

Each edit carries all it needs and never changes (CM1). History points at the role and at no
variant (CM2). `undo` sits beside `run`, so one class holds both directions (CM3). An edit knows
the canvas by its role (CM4).

## Claim

```markdown
- **Behaviour**: command, per `design-patterns` "Command".
  - Command: Edit
  - Command variant: Move Shape, Add Shape
  - Invoker: History
  - Receiver: Canvas
```
