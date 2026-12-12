# By feature

**Groups code by** the feature a part serves. The design tree's feature folders become the
code's folders.

**Claim it when** features change alone, share little, and a person who works on one should
open one folder.

**Skip it when** most parts serve several features. The shared part then has no home, and a
split by layer or by kind reads better.

## Rules

- **FT1.** The feature folders of a page come first in its path, named as the design names
  them. Check: mechanical, over the paths.
- **FT2.** A feature imports another feature only through a module the design states as that
  feature's [public interface](public-interface.md). Check: mechanical, over imports.
- **FT3.** No two features import each other. Check: mechanical, over the import graph.
- **FT4.** A ring or a kind claimed with it sits inside the feature folder. Check: mechanical,
  over the paths.

## Claim

```markdown
- **Structure**: by feature, per `code-organization` "By feature".
```
