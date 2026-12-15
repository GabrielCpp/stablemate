# Template method

**Family**: Behaviour. **Owner**: the Template.

**Applies when** a framework owns the order of an algorithm, and a variant supplies some of its
steps by inheriting from the framework's base.

**Use the cheaper thing when** you own both sides. Pass the varying steps in, as a
[Strategy](strategy.md). Composition is the default and inheritance needs this reason.

## Roles

- **Template**: the base that owns the skeleton operation.
- **Hook**: each step a variant may supply.
- **Variant**: each subclass.

## Rules

- **TM1.** No variant overrides the skeleton operation. Check: mechanical, over the methods of
  every variant.
- **TM2.** A variant overrides hooks and nothing else. Check: mechanical, over the methods of
  every variant.
- **TM3.** Each hook is abstract, or its default does nothing and says so. Check: mechanical,
  over the template's hook bodies.
- **TM4.** A variant calls no hook itself. The skeleton does. Check: judged, per class.
- **TM5.** A variant inherits from the template directly. No variant inherits from a variant.
  Check: mechanical, over the bases of every variant.

## Example

A test framework runs every check in the same order.

```mermaid
classDiagram
    class Check {
        <<abstract>>
        +run()
        #prepare()
        #verify()* Result
        #cleanUp()
    }
    class DiskCheck {
        #prepare()
        #verify() Result
        #cleanUp()
    }
    class NetworkCheck {
        #verify() Result
    }
    Check <|-- DiskCheck
    Check <|-- NetworkCheck
```

`run` calls the three hooks in order, and no variant lists it (TM1). A variant lists hooks and
nothing else (TM2). `verify` is abstract, and the other two do nothing by default (TM3). Both
variants inherit from Check directly (TM5).

## Claim

```markdown
- **Behaviour**: template method, per `design-patterns` "Template method".
  - Template: Check
  - Hook: `prepare`, `verify`, `cleanUp`
  - Variant: Disk Check, Network Check
```
