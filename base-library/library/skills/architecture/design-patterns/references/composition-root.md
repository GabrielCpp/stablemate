# Composition root

**Family**: Creation. **Owner**: the Root.

**Applies when** a program has more than one variant or adapter to choose from. Every program
with an entry point has exactly one place that could be the root.

**Use the cheaper thing when** the program has one path and no choice. Its entry point calls the
code.

## Roles

- **Root**: the one part that builds concrete parts and hands them on.
- **Built part**: each concrete variant or adapter the root builds.
- **Entry**: the part the root hands the built parts to and then calls.

## Rules

- **CR1.** Only the root imports a built part's module. Check: mechanical, over the imports of
  every other module.
- **CR2.** The entry receives every built part as an argument typed as its role, per
  `code-structure` "1.10". Check: mechanical, over the entry's signature.
- **CR3.** The root decides nothing about the domain. It maps names to parts, builds them and
  makes one call. Check: judged, per module.
- **CR4.** A table from a name to a variant lives in the root or in a module only the root
  imports, per `hexagonal-architecture` "Layout". Check: mechanical, over the table's importers.

## Example

A reminder program chooses its clock and its mail service at start.

```mermaid
classDiagram
    class Clock {
        <<interface>>
    }
    class Mailer {
        <<interface>>
    }
    class Reminders {
        +run(clock, mailer)
    }
    Clock <|.. SystemClock
    Mailer <|.. AcmeMailer
    Main ..> SystemClock : creates
    Main ..> AcmeMailer : creates
    Main ..> Reminders : calls
    Reminders ..> Clock : uses
    Reminders ..> Mailer : uses
```

Every arrow to a concrete part leaves from Main (CR1). Reminders receives both parts by their roles
(CR2). Main builds two parts and makes one call (CR3).

## Claim

```markdown
- **Creation**: composition root, per `design-patterns` "Composition root".
  - Root: Main
  - Built part: System Clock, Acme Mailer
  - Entry: Reminders
```
