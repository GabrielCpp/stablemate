# Repository

**Family**: Structure. **Owner**: the Repository.

**Applies when** the core loads and saves records of one kind and must not know how they are
stored.

**Use the cheaper thing when** the data is read once at start-up. A function that returns the
values is a port already.

## Roles

- **Repository**: the port with the load and save operations.
- **Record**: the domain value it holds.
- **Store adapter**: each part that fills the repository over one storage.
- **Client**: the core part that calls it.

## Rules

- **RP1.** Every operation takes and returns records, never a row, a query or a cursor. Check:
  mechanical, over the repository's signatures.
- **RP2.** One repository serves one kind of record. Check: judged, per class.
- **RP3.** Finding nothing has one stated answer, per `error-handling`. Check: mechanical, over
  the return types of the read operations.
- **RP4.** An operation that returns many records takes a bound. Check: mechanical, over the
  signatures of the operations that return many.
- **RP5.** Only a store adapter imports the storage library. Check: mechanical, over the imports
  of every other module.

## Example

A library keeps its members in a database.

```mermaid
classDiagram
    class Members {
        <<interface>>
        +get(id) Member or NotFound
        +recent(limit) List~Member~
        +save(member)
    }
    class Member {
        +id
        +name
    }
    class SqlMembers {
        <<store adapter>>
    }
    class SqlLibrary {
        <<library>>
    }
    Members <|.. SqlMembers
    Members ..> Member : returns
    SqlMembers ..> Member : creates
    SqlMembers ..> SqlLibrary : calls
    Enrolment ..> Members : uses
    Enrolment ..> Member : uses
```

Every operation takes or returns a Member (RP1), and no other kind of record (RP2). `NotFound` is
the one answer for nothing (RP3). `recent` takes a limit (RP4). One arrow reaches the storage
library, and it leaves from the adapter (RP5).

## Claim

```markdown
- **Structure**: repository, per `design-patterns` "Repository".
  - Repository: Members
  - Record: Member
  - Store adapter: Sql Members
  - Client: Enrolment
```
