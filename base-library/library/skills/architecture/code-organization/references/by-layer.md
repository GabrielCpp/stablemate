# By layer

**Groups code by** the ring a part belongs to.

**Claim it when** infrastructure must stay out of the rules, so a library or a format can be
swapped and the rules can be tested alone.

**Skip it when** the program is one script with no adapter to swap.

## Rules

- **L1.** The ring folder comes before every kind folder and every module. Check: mechanical,
  over the paths.
- **L2.** The ring comes from the word the page's own `Structure` claim opens with, per
  `hexagonal-architecture` "How a design page claims the rings". A page whose `Structure`
  claims open in two rings is one module in each. A `Creation` claim names the ring only when
  no `Structure` claim names a ring or a kind. Check: mechanical, over the claims.
- **L3.** An import points inward only, per `hexagonal-architecture` "1. Dependencies point
  inward". Check: mechanical, over imports, by the check `hexagonal-architecture` ships.

| The claim opens with | Ring |
| --- | --- |
| `command`, `composition root`, `view` | the entry ring |
| `adapter` | the adapter ring |
| anything else | the core ring |

## Claim

The system page names the three folders when it fills the rings' roles. A system that fills
none has no ring folder.

```markdown
- **Structure**: ports and adapters, per `hexagonal-architecture` "The three rings".
  - Entry ring: app
  - Core ring: core
  - Adapter ring: io
```
