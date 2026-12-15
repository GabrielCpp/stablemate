# Abstract factory

**Family**: Creation. **Owner**: the Family.

**Applies when** two or more factories must change together, and one choice selects the set.

**Use the cheaper thing when** there is one factory. Use [Factory](factory.md) alone.

## Roles

- **Family**: the role that returns one product per operation.
- **Family variant**: one coherent set. There are at least two.
- **Product**: each role a family operation returns.
- **Client**: the part that asks the family for products and uses them.
- **Chooser**: the one part that names a family variant.

## Rules

- **AF1.** Every family operation returns a product role, never a variant's own type. Check:
  mechanical, over each operation's return type.
- **AF2.** The client receives the family as an argument typed as the role, and builds no
  product variant. Check: mechanical, over the client's imports and construction sites.
- **AF3.** Only the chooser and the family variants name a product variant or a family variant.
  Check: mechanical, over the imports of every other module.
- **AF4.** Every family variant takes the same constructor arguments, so the chooser builds any
  of them the same way. Check: mechanical, over the constructors.
- **AF5.** A family variant holds no logic beyond choosing and building its products. Check:
  judged, per class.
- **AF6.** Two family variants that return the same products are one variant. Check: mechanical,
  over the returned types.

## Example

A shop dresses its whole site for a season.

```mermaid
classDiagram
    class Season {
        <<interface>>
        +banner() Banner
        +wrapping() Wrapping
    }
    class Banner {
        <<interface>>
    }
    class Wrapping {
        <<interface>>
    }
    Season <|.. Winter
    Season <|.. Summer
    Banner <|.. SnowBanner
    Banner <|.. SunBanner
    Wrapping <|.. RedPaper
    Wrapping <|.. PlainPaper
    Winter ..> SnowBanner : creates
    Winter ..> RedPaper : creates
    Summer ..> SunBanner : creates
    Summer ..> PlainPaper : creates
    Storefront ..> Season : uses
    Storefront ..> Banner : uses
    Storefront ..> Wrapping : uses
    ShopSetup ..> Winter : creates
    ShopSetup ..> Summer : creates
```

Both operations return a role (AF1). Storefront points at roles only (AF2). Arrows to a season
leave from Shop Setup, and arrows to a product variant leave from a season (AF3). Each season
builds its own banner and paper (AF6).

## Claim

```markdown
- **Creation**: abstract factory, per `design-patterns` "Abstract factory".
  - Family: Season
  - Family variant: Winter, Summer
  - Product: Banner, Wrapping
  - Client: Storefront
  - Chooser: Shop Setup
```
