# Strategy

**Family**: Behaviour. **Owner**: the Strategy.

**Applies when** one operation has several interchangeable algorithms, and the choice is made at
run time or by configuration.

**Use the cheaper thing when** the algorithm is one function with no state. Pass the function.

A strategy does the work. A [Factory](factory.md) returns the thing that will.

## Roles

- **Strategy**: the role with the one operation.
- **Strategy variant**: each algorithm.
- **Context**: the part that holds a strategy and calls it.
- **Chooser**: the one part that names a variant.

## Rules

- **ST1.** The context holds the strategy as an argument typed as the role. Check: mechanical,
  over the context's constructor or signature.
- **ST2.** The context names no variant. Check: mechanical, over the context's imports.
- **ST3.** What varies between two variants is logic. Two variants that differ only in literals
  are one variant with data, per `code-structure` "1.9". Check: judged, per pair of classes.
- **ST4.** The strategy role has one operation. A second one is a second role. Check:
  mechanical, over the role's members.

## Example

A game opponent picks its move in one of several ways.

```mermaid
classDiagram
    class MoveChoice {
        <<interface>>
        +choose(board) Move
    }
    class Opponent {
        +Opponent(choice)
        +play(board)
    }
    Opponent o-- MoveChoice
    MoveChoice <|.. SearchAhead
    MoveChoice <|.. CopyPlayer
    GameSetup ..> SearchAhead : creates
    GameSetup ..> CopyPlayer : creates
    GameSetup ..> Opponent : creates
```

The opponent receives its choice by the role (ST1) and points at no variant (ST2). Searching ahead
and copying the player are two algorithms, not two settings (ST3). The role has one operation
(ST4).

## Claim

```markdown
- **Behaviour**: strategy, per `design-patterns` "Strategy".
  - Strategy: Move Choice
  - Strategy variant: Search Ahead, Copy Player
  - Context: Opponent
  - Chooser: Game Setup
```
