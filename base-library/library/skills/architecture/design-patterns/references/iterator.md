# Iterator

**Family**: Behaviour. **Owner**: the Collection.

**Applies when** a client walks the items of a collection that hides how it holds them.

**Use the cheaper thing when** the collection is a list, a map or a set of the language. Use it
as it is.

## Roles

- **Collection**: the part that holds the items.
- **Iterator**: the walk over them.
- **Client**: the part that walks.

## Rules

- **IT1.** The walk uses the iteration protocol of the language. Check: mechanical, over the
  collection's members.
- **IT2.** The client reads no member of the collection that reveals its storage. Check:
  mechanical, over the client's attribute use.
- **IT3.** A walk does not change the collection. Check: judged, per method.
- **IT4.** A collection that can be large yields its items as they are asked for. Check: judged,
  per method.

## Example

A mailbox on a server is walked message by message.

```mermaid
classDiagram
    class Mailbox {
        +iterate() MessageWalk
    }
    class MessageWalk {
        +next() Message or End
    }
    Mailbox ..> MessageWalk : creates
    Search ..> Mailbox : walks
    Search ..> MessageWalk : takes the next
```

`iterate` and `next` stand for the iteration protocol of the language, under its own names (IT1).
The mailbox shows no page and no connection (IT2). A walk offers no write (IT3). `next` fetches a
message when it is asked for (IT4).

## Claim

```markdown
- **Behaviour**: iterator, per `design-patterns` "Iterator".
  - Collection: Mailbox
  - Iterator: Message Walk
  - Client: Search
```
