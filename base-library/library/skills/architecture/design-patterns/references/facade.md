# Facade

**Family**: Structure. **Owner**: the Facade.

**Applies when** several clients need the same few operations over a subsystem of many parts.

**Use the cheaper thing when** one client needs one part. It calls that part.

## Roles

- **Facade**: the part that offers the few operations.
- **Subsystem part**: each part the facade calls.
- **Client**: each part that calls the facade.

## Rules

- **FC1.** A client imports the facade and no subsystem part. Check: mechanical, over the
  clients' imports.
- **FC2.** The facade adds no rule. It orders calls and passes results. Check: judged, per
  method.
- **FC3.** Every operation of the facade has a client. Check: mechanical, over the callers of
  each operation.

## Example

Two screens book a stay, which touches rooms, payment and mail.

```mermaid
classDiagram
    class Booking {
        +book(guest, dates) Confirmation
        +cancel(confirmation)
    }
    WebDesk ..> Booking : book
    PhoneDesk ..> Booking : book, cancel
    Booking ..> Rooms : calls
    Booking ..> Payments : calls
    Booking ..> Letters : calls
```

No arrow goes from a desk to a part behind the facade (FC1). Booking orders the three calls and
passes the results on (FC2). Each operation appears on an arrow from a desk (FC3).

## Claim

```markdown
- **Structure**: facade, per `design-patterns` "Facade".
  - Facade: Booking
  - Subsystem part: Rooms, Payments, Letters
  - Client: Web Desk, Phone Desk
```
