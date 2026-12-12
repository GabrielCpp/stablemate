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

## Claim

```markdown
- **Behaviour**: unit of work, per `design-patterns` "Unit of work".
  - Unit: ...
  - Participant: ...
  - Client: ...
```
