# Unit of work

**Family**: Behaviour. **Owner**: the Unit.

**Applies when** several writes must all happen or none of them.

**Use the cheaper thing when** there is one write. The store makes it whole.

## Roles

- **Unit**: the part that opens, commits and abandons the set of writes.
- **Participant**: each repository or store that writes inside it.
- **Client**: the part that opens a unit and does the work.

## Rules

- **UW1.** The client opens and closes a unit in one function, with the scope construct of the
  language. Check: mechanical, over the open and close sites.
- **UW2.** A failure inside the unit leaves nothing written. Check: judged, per function.
- **UW3.** No unit stays open across a call to an outside service. Check: judged, per function.
- **UW4.** A participant writes through the unit it is given and opens none of its own. Check:
  mechanical, over the participants' signatures.

## Example

Money moves between two accounts, and the move is logged.

```mermaid
sequenceDiagram
    participant Transfer
    participant LedgerUnit
    participant Accounts
    participant MoveLog
    Transfer->>LedgerUnit: open
    Transfer->>Accounts: withdraw(unit, from, amount)
    Transfer->>Accounts: deposit(unit, to, amount)
    Transfer->>MoveLog: add(unit, move)
    alt every write succeeded
        Transfer->>LedgerUnit: commit
    else a write failed
        Transfer->>LedgerUnit: abandon
    end
```

Transfer opens the unit and closes it on both paths (UW1). A failed write ends in `abandon`, which
leaves nothing written (UW2). No call between open and close leaves for an outside service (UW3).
Every write carries the unit it belongs to (UW4).

## Claim

```markdown
- **Behaviour**: unit of work, per `design-patterns` "Unit of work".
  - Unit: Ledger Unit
  - Participant: Accounts, Move Log
  - Client: Transfer
```
