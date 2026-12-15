# State

**Family**: Behaviour. **Owner**: the Machine.

**Applies when** a part behaves differently by the mode it is in, and it moves between modes on
events or outcomes.

**Use the cheaper thing when** there are two modes and one switch. A boolean and one branch say
it.

## Roles

- **Machine**: the part that is in one state at a time.
- **State**: each mode, listed with what it does.
- **Transition**: each move from one state to another, with what causes it.

## Rules

- **SM1.** Each state the design lists is one named unit of code, and the code has no other.
  Check: mechanical, over the states found in the machine.
- **SM2.** Every transition ends in a listed state or in the end of the machine. Check:
  mechanical, over the targets of every transition.
- **SM3.** A state names its next state. Nothing outside the machine sets it. Check: mechanical,
  over writes to the current state.
- **SM4.** No code outside the machine branches on which state it is in. Check: mechanical, over
  comparisons against a state.
- **SM5.** Every state can reach the end of the machine. Check: mechanical, over the graph of
  transitions.

## Example

A download can be paused and resumed, and it can fail.

```mermaid
stateDiagram-v2
    [*] --> Waiting
    Waiting --> Fetching : slot free
    Waiting --> Cancelled : cancel
    Fetching --> Paused : pause
    Fetching --> Done : last byte
    Fetching --> Failed : connection lost
    Paused --> Fetching : resume
    Paused --> Cancelled : cancel
    Done --> [*]
    Failed --> [*]
    Cancelled --> [*]
```

Each box is one unit of code (SM1). Each arrow ends on a box or on the end (SM2), and the box it
leaves from names the next one (SM3). A caller sends `pause` and never asks which box is current
(SM4). Every box has a path to the end (SM5).

## Claim

```markdown
- **Behaviour**: state, per `design-patterns` "State".
  - Machine: Download
  - State: Waiting, Fetching, Paused, Done, Failed, Cancelled
  - Transition: slot free, pause, resume, last byte, connection lost, cancel
```
