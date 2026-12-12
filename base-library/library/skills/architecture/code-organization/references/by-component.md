# By component

**Groups code by** the part of the system that owns it. A component is a top-level folder of
the design tree, with its own words, its own data and one way in.

**Claim it when** several teams or several deployables share one tree, and each needs to
change without reading the others.

**Skip it when** one team ships one program. [By feature](by-feature.md) costs less.

## Rules

- **C1.** The first folder of a path is the component, named as the design names it. Deeper
  feature folders of the design do not appear. Check: mechanical, over the paths.
- **C2.** A component has one [public interface](public-interface.md), and another component
  imports nothing else from it. Check: mechanical, over imports.
- **C3.** A component owns its data. No other component reads its tables or its files. Check:
  judged, per module.
- **C4.** No value type is shared by two components. Each states its own and translates at
  the interface. Check: mechanical, over the importers of each value type.

## Claim

```markdown
- **Structure**: by component, per `code-organization` "By component".
```
