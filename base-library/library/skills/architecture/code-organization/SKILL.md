---
name: code-organization
description: "Where the code of a design page goes, and the splits a design may claim: by layer, by kind, by feature, by component, internal and public interface. Load when a design page must become files, when adding a module, a package or a shared folder, or when a file sits where no page puts it."
applyTo: "**/*.go,**/*.dart,**/*.kt,**/*.ts,**/*.py"
tags: [standards]
---

# Code organization

A design is grouped by feature, for the person who reads it. Code is grouped by what may
depend on what, for the compiler and the checks. This skill is the bridge. It turns each
design page into the files that hold its code, so no page has to name a file.

`ostler system-design contract <page>` runs [scripts/design_placement.py](scripts/design_placement.py) and prints
the paths. The script is the rule. The sections below and the references say what it does and
why.

`ostler system-design check <system page>` holds the whole code tree of a system to those
paths. It prints one finding per module a page places and the tree lacks, per module no page
places, and per import that reaches inside another page's package.

## The design states the organization

A split exists when the system page claims it. A design that claims no split has none, and
every module sits at the root of the package. No split is a default.

Each split has one file under `references/`. Open the file of a split before you claim it on a
page or move a file.

| Split | Groups code by | Claim it when |
| --- | --- | --- |
| [By layer](references/by-layer.md) | the ring a part belongs to | infrastructure must stay out of the rules |
| [By kind](references/by-kind.md) | what a part is: a value, a port, a factory | one ring holds more modules than a reader takes in at once |
| [By feature](references/by-feature.md) | the feature a part serves | features change alone and share little |
| [By component](references/by-component.md) | the part of the system that owns it | several teams or deployables share one tree |
| [Internal](references/internal.md) | who may import it | a package has parts no outsider may name |
| [Public interface](references/public-interface.md) | what outsiders may import | code is shared between packages |

Splits nest in one order, outermost first: component or feature, layer, kind, internal. The
module comes last.

## How a design page claims it

The system page carries each claim once, and every page beneath it inherits it.

```markdown
- **Structure**: one module per page, per `code-organization` "One page, one module".
  - Language: Python
- **Structure**: by kind, per `code-organization` "By kind".
  - models: value types
  - ports: port
```

The language decides how a title becomes a file name. The page `Price Book` under the feature
`order-lines`, with the variant `Flat Rate`, lands here:

| Language | A page | A page with variants | Internal folder |
| --- | --- | --- | --- |
| Python | `order_lines/price_book.py` | `price_book/price_book.py`, `price_book/flat_rate.py` | `_internal` |
| Go | `orderlines/price_book.go` | `pricebook/price_book.go`, `pricebook/flat_rate.go` | `internal` |
| Rust | `order_lines/price_book.rs` | `price_book.rs`, `price_book/flat_rate.rs` | none |
| TypeScript | `order-lines/price-book.ts` | `price-book/price-book.ts`, `price-book/flat-rate.ts` | `internal` |

A Go folder is a package, so its name carries no separator. A Rust role sits beside the folder
of its variants, since the module `price_book` is the file `price_book.rs`. Rust hides a part
by visibility, so an internal page gets no folder there. The script refuses any other language
by name, and the fix is a naming rule added here.

## One page, one module

**Statement.** Each design page with a contract is one module, named for the page's title.
A page with no contract, such as a feature's index, has no code.

A page states each part it has as one `Structure` claim. Each claim that names a ring or a
kind folder lands the module there, so a page that claims a view, value types and a use case
is one module in each of three folders, all under the page's name. Two claims of one folder
land one module.

**Why.** A reader who knows the page finds the module, and a check that knows the module
finds the page. A second module for one page is a part the design does not state. A ring is
a wall the code cannot share a folder across, so a concept a person sees and the rules behind
it are two modules of one page and never two pages.

A module is one file, or one package of the same name once the code outgrows a file. What
the package holds is the page's own code. The design names no file of it, and every name in it uses the words of the system. The root of the
package offers what the page's contract states. An outsider imports the root and nothing
inside it.

**Check.** Mechanical, over the tree, by `ostler system-design check <system page>`: every
path the contract gives exists as a file or a package, no other module sits beside them, and
no module outside a package imports past its root.

## A role with variants is a package

**Statement.** A page that lists variants of its role becomes a package named for the page.
The role is one module in it and each variant is a sibling module. A page that lists none is
a single module.

A page lists its variants by filling a role whose name ends in `variant`, such as
`Factory variant` or `Family variant` from `design-patterns`. On a page with several parts,
the variants sit with the part its first `Structure` claim names.

**Why.** The role's module can then import none of its variants, per
`hexagonal-architecture` "Layout", and a new variant is one new file.

**Check.** Mechanical, over the package: one module per listed variant, and the role's
module imports none.

## Shared code has an owner

**Statement.** Code two parts use is one of two things. It is a
[public interface](references/public-interface.md) the design states, or it is
[internal](references/internal.md) to one package. A folder named `utils`, `helpers`, `shared`,
`common` or `misc` is refused by name.

**Why.** Such a folder says where code is and not what it is for, so everything lands there
and everything depends on it.

**Check.** Mechanical, over the folder names of the tree and of every claim.
