# Bridge

**Family**: Structure. **Owner**: the Abstraction.

**Applies when** a part varies along two dimensions that change for different reasons, and a
class per combination would multiply.

**Use the cheaper thing when** one dimension varies. That is a [Strategy](strategy.md).

## Roles

- **Abstraction**: the role clients call.
- **Refined abstraction**: each variant of the first dimension.
- **Implementor**: the role the abstraction is built on.
- **Implementor variant**: each variant of the second dimension.

## Rules

- **BR1.** The abstraction takes its implementor as an argument typed as the role. Check:
  mechanical, over the abstraction's constructor.
- **BR2.** No class stands for one variant of each dimension at once. Check: mechanical, over
  the bases of every class.
- **BR3.** The implementor offers primitive operations, and the abstraction composes them.
  Check: judged, per class.
- **BR4.** A new variant on one side needs no edit on the other. Check: judged, per pair of
  classes.

## Example

Alerts differ by urgency, and they leave by different channels.

```mermaid
classDiagram
    class Alert {
        +raise(message)
    }
    class Channel {
        <<interface>>
        +send(text)
    }
    Alert o-- Channel
    Alert <|-- ReminderAlert
    Alert <|-- UrgentAlert
    Channel <|.. EmailChannel
    Channel <|.. TextChannel
```

An alert holds a channel by its role (BR1). No box is an urgent email, because each box belongs to
one side (BR2). `send` is the primitive, and an urgent alert may call it several times (BR3). A
new channel adds one box on the right (BR4).

## Claim

```markdown
- **Structure**: bridge, per `design-patterns` "Bridge".
  - Abstraction: Alert
  - Refined abstraction: Reminder Alert, Urgent Alert
  - Implementor: Channel
  - Implementor variant: Email Channel, Text Channel
```
