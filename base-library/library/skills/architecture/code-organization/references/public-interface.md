# Public interface

**Groups code by** what outsiders may import. The interface is the one module of a package,
a feature or a component that other packages name.

**Claim it when** code is shared between packages, features or components, or a library is
published.

**Skip it when** nothing outside the package imports it.

## Rules

- **PI1.** The interface module sits at the root of what it opens, never under a ring, a kind
  or an internal folder. Check: mechanical, over the paths.
- **PI2.** An outsider imports the interface and no other module of the package. Check:
  mechanical, over imports.
- **PI3.** Every name the interface offers is listed on its design page, and the page lists no
  other. Check: mechanical, over the module's public names and the page's contract.
- **PI4.** The interface names no internal type. Check: mechanical, over its signatures.

## Claim

The page of the interface carries it.

```markdown
- **Structure**: public interface, per `code-organization` "Public interface".
```
