# Adapter

**Family**: Structure. **Owner**: the Port.

**Applies when** a part must use something whose interface it does not own, such as a library, a
service or a file format, through a role the core states.

**Use the cheaper thing when** the thing is the language's own library and no second
implementation or test double is needed.

## Roles

- **Port**: the role the core states.
- **Adapter**: the part that fills the port with the adaptee.
- **Adaptee**: the library, service or format behind it.
- **Client**: the core part that calls the port.

## Rules

- **AD1.** The adapter fills every operation of the port and offers no other public one. Check:
  mechanical, over the adapter's public members.
- **AD2.** Only the adapter imports the adaptee. Check: mechanical, over the imports of every
  other module.
- **AD3.** No type or error of the adaptee crosses the port. The adapter translates both. Check:
  mechanical, over the port's signatures and the adapter's raises.
- **AD4.** The adapter holds no rule of the domain. Check: judged, per class.

## Example

A checkout charges cards through a payment library it does not own.

```mermaid
classDiagram
    class CardPayment {
        <<interface>>
        +charge(card, amount) Receipt or Refused
    }
    class AcmePayment {
        +charge(card, amount) Receipt or Refused
    }
    class AcmeLibrary {
        <<library>>
        +createCharge(request) AcmeResponse
    }
    Checkout ..> CardPayment : calls
    CardPayment <|.. AcmePayment
    AcmePayment ..> AcmeLibrary : calls
```

The adapter offers `charge` and nothing else (AD1). One arrow reaches the library, and it leaves
from the adapter (AD2). `AcmeResponse` stops at the adapter, and the port answers in the core's
own words (AD3).

## Claim

```markdown
- **Structure**: adapter, per `design-patterns` "Adapter".
  - Port: Card Payment
  - Adapter: Acme Payment
  - Adaptee: Acme Library
  - Client: Checkout
```
