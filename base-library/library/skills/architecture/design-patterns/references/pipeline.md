# Pipeline

**Family**: Behaviour. **Owner**: the Runner.

**Applies when** work is a fixed order of steps, and each step needs only what the step before
produced.

**Use the cheaper thing when** steps branch on each other's outcome. That is a [State](state.md)
machine.

## Roles

- **Runner**: the part that calls the steps in order.
- **Step**: each part the runner calls, listed in order.
- **Carried value**: the type a step takes and returns.

## Rules

- **P1.** Every step takes the carried value and returns it, or returns the next step's input.
  Check: mechanical, over the step signatures.
- **P2.** A step calls no other step. Only the runner knows the order. Check: mechanical, over
  the imports and calls of each step.
- **P3.** The runner holds no rule of a step. It calls, passes on and returns. Check: judged,
  per function.
- **P4.** A step keeps nothing from one run to the next. Check: judged, per class or function.

## Example

A photo is prepared for the web in three steps.

```mermaid
sequenceDiagram
    participant Client
    participant PreparePhoto
    participant Rotate
    participant Resize
    participant Compress
    Client->>PreparePhoto: run(photo)
    PreparePhoto->>Rotate: apply(photo)
    Rotate-->>PreparePhoto: photo
    PreparePhoto->>Resize: apply(photo)
    Resize-->>PreparePhoto: photo
    PreparePhoto->>Compress: apply(photo)
    Compress-->>PreparePhoto: photo
    PreparePhoto-->>Client: photo
```

Every step takes a photo and returns one (P1). Every call to a step leaves from the runner, and no
arrow joins two steps (P2). The runner only calls and passes on (P3). A step receives all it needs
in the call (P4).

## Claim

```markdown
- **Behaviour**: pipeline, per `design-patterns` "Pipeline".
  - Runner: Prepare Photo
  - Step: Rotate, Resize, Compress
  - Carried value: Photo
```
