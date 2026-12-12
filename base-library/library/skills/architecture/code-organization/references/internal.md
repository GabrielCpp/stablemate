# Internal

**Groups code by** who may import it. An internal part belongs to one package and no outsider
names it.

**Claim it when** a package has parts it must be free to change, and two of its own modules
use them.

**Skip it when** one module uses the part. Keep it in that module, private by name.

## Rules

- **I1.** An internal page lands in the internal folder of its package: `_internal` in Python,
  `internal` in Go and TypeScript. A Rust page stays where it is and its items are `pub(crate)`
  or narrower. Check: mechanical, over the paths, and over visibility in Rust.
- **I2.** Only a module of the enclosing package imports from the internal folder. Check:
  mechanical, over imports.
- **I3.** No public signature of the package names an internal type. Check: mechanical, over
  the signatures of the package's public modules.

## Claim

The page of the part carries it.

```markdown
- **Structure**: internal, per `code-organization` "Internal".
```
