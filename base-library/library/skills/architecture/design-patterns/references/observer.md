# Observer

**Family**: Behaviour. **Owner**: the Subject.

**Applies when** a part announces that something happened, and a number of parts it does not
know react.

**Use the cheaper thing when** one known part reacts. Call it.

## Roles

- **Subject**: the part that announces.
- **Event**: the value that says what happened.
- **Observer**: each part that reacts.
- **Subscriber**: the one part that connects observers to the subject.

## Rules

- **OB1.** The subject imports no observer. Check: mechanical, over the subject's imports.
- **OB2.** An event is a value that does not change, and its name says what happened. Check:
  mechanical, over the event's mutability.
- **OB3.** One place states what the subject does when an observer fails, per `error-handling`.
  Check: judged, per function.
- **OB4.** Observers are connected in one place. Check: mechanical, over the call sites of the
  subscribe operation.
- **OB5.** An observer announces nothing on the subject it is reacting to. Check: judged, per
  class.

## Example

A shop reacts when an order is paid.

```mermaid
classDiagram
    class Orders {
        +subscribe(listener)
        +pay(order)
    }
    class OrderPaid {
        <<immutable>>
        +orderId
    }
    class PaidListener {
        <<interface>>
        +onPaid(event)
    }
    Orders ..> OrderPaid : creates
    Orders o-- "many" PaidListener
    PaidListener ..> OrderPaid : receives
    PaidListener <|.. ReceiptMail
    PaidListener <|.. StockCount
    ShopSetup ..> Orders : subscribes to
    ShopSetup ..> ReceiptMail : creates
    ShopSetup ..> StockCount : creates
```

Orders points at the listener role and at no listener (OB1). The event is fixed and its name says
what happened (OB2). Every subscription leaves from Shop Setup (OB4). No arrow goes from a listener
back to Orders (OB5).

## Claim

```markdown
- **Behaviour**: observer, per `design-patterns` "Observer".
  - Subject: Orders
  - Event: Order Paid
  - Observer: Receipt Mail, Stock Count
  - Subscriber: Shop Setup
```
