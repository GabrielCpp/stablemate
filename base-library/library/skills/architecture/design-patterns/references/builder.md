# Builder

**Family**: Creation. **Owner**: the Builder.

**Applies when** a value takes several steps or optional parts to build, and it is invalid until
the last one is set.

**Use the cheaper thing when** a constructor with named arguments and defaults says it all.

## Roles

- **Builder**: the part that collects the pieces and builds the product.
- **Product**: the finished value.
- **Client**: the part that feeds the builder and takes the product.

## Rules

- **B1.** One operation returns the product, and the product does not change after it. Check:
  mechanical, over the return type and the product's mutability.
- **B2.** The builder refuses to build while a required piece is missing, and names the piece.
  Check: judged, per class.
- **B3.** The builder shows no product before the build operation. Check: mechanical, over the
  builder's public attributes.
- **B4.** One builder builds one product. A second product starts from a new builder. Check:
  judged, per class.

## Example

A trip is planned stop by stop, and it needs a start and an end.

```mermaid
classDiagram
    class TripBuilder {
        +startAt(place)
        +addStop(place)
        +endAt(place)
        +build() Trip or Missing
    }
    class Trip {
        <<immutable>>
        +stops
    }
    TripPlanner ..> TripBuilder : feeds
    TripBuilder ..> Trip : creates
    TripPlanner ..> Trip : takes
```

Only `build` returns a trip, and the trip never changes (B1). `Missing` names the piece that is
absent (B2). The builder shows no half-built trip (B3).

## Claim

```markdown
- **Creation**: builder, per `design-patterns` "Builder".
  - Builder: Trip Builder
  - Product: Trip
  - Client: Trip Planner
```
