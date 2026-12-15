---
name: design-patterns
description: "The design patterns a design page may claim, one reference per pattern with its roles and its rules: creation, structure and behaviour. Load when a design page or a change names a pattern, when code picks a variant by name, builds its own collaborators, wraps a part, inherits from a base, or runs steps in a fixed order."
applyTo: "**/*.go,**/*.dart,**/*.kt,**/*.ts,**/*.py"
tags: [standards]
---

# Design patterns and their roles

A pattern is a set of **roles**. It is present when every role is filled by a named part, and
absent when one is missing. A design page that claims a pattern fills its roles, so a reader
and a check both find the whole pattern on one page.

Each pattern has one file under `references/`. Open the file of a pattern before you claim it
on a page or write its code. Where a part lives is the business of `code-organization` and
`hexagonal-architecture`. This skill says who creates what, who wraps whom, who chooses, and
who may know whom.

## Choosing

Start from the cheaper thing. Every reference names what to use when the pattern is not needed,
and a pattern claimed without its "applies when" is a finding against the design. A pattern no
reference names is claimed only after its file is added here.

**Creation**

| Pattern | Reach for it when |
| --- | --- |
| [Abstract factory](references/abstract-factory.md) | two or more factories must change together, and one choice selects the set |
| [Factory](references/factory.md) | a client needs a value whose choice or construction is a rule of its own, and that rule has more than one variant or is chosen at run time |
| [Builder](references/builder.md) | a value takes several steps or optional parts to build, and it is invalid until the last one is set |
| [Singleton](references/singleton.md) | the outside world holds exactly one of a resource, such as a device or a process-wide lock, and a second instance would be wrong |
| [Prototype](references/prototype.md) | new values are made by copying a configured exemplar and changing a little |
| [Composition root](references/composition-root.md) | a program has more than one variant or adapter to choose from. Every program with an entry point has exactly one place that could be the root |
| [Registry](references/registry.md) | variants are found by name at run time, and a new one is added without an edit to the part that chooses |

**Structure**

| Pattern | Reach for it when |
| --- | --- |
| [Adapter](references/adapter.md) | a part must use something whose interface it does not own, such as a library, a service or a file format, through a role the core states |
| [Facade](references/facade.md) | several clients need the same few operations over a subsystem of many parts |
| [Decorator](references/decorator.md) | behaviour is added around a role's operations, it is optional, and several additions stack, such as a cache, a log or a limit |
| [Proxy](references/proxy.md) | a stand-in must decide whether, when or where a call reaches one part: on first use, across a network, or after a permission check |
| [Composite](references/composite.md) | parts form a tree, and a client treats a group the same as a single item |
| [Bridge](references/bridge.md) | a part varies along two dimensions that change for different reasons, and a class per combination would multiply |
| [Flyweight](references/flyweight.md) | a measurement shows that many equal values cost too much memory, and the values never change |
| [Repository](references/repository.md) | the core loads and saves records of one kind and must not know how they are stored |

**Behaviour**

| Pattern | Reach for it when |
| --- | --- |
| [Strategy](references/strategy.md) | one operation has several interchangeable algorithms, and the choice is made at run time or by configuration |
| [Template method](references/template-method.md) | a framework owns the order of an algorithm, and a variant supplies some of its steps by inheriting from the framework's base |
| [State](references/state.md) | a part behaves differently by the mode it is in, and it moves between modes on events or outcomes |
| [Command](references/command.md) | a request must outlive the call that made it: it is queued, logged, retried or undone |
| [Observer](references/observer.md) | a part announces that something happened, and a number of parts it does not know react |
| [Chain of responsibility](references/chain-of-responsibility.md) | a request goes past several handlers until one takes it, and the set or the order of handlers changes |
| [Iterator](references/iterator.md) | a client walks the items of a collection that hides how it holds them |
| [Visitor](references/visitor.md) | many unrelated operations run over a fixed set of node types, and new operations come more often than new node types |
| [Mediator](references/mediator.md) | several parts must coordinate, and each would otherwise know all the others |
| [Memento](references/memento.md) | a part's state must be saved and put back later, by a part that may not read it |
| [Interpreter](references/interpreter.md) | rules change more often than code ships, so they are written as data in a small language and evaluated |
| [Pipeline](references/pipeline.md) | work is a fixed order of steps, and each step needs only what the step before produced |
| [Unit of work](references/unit-of-work.md) | several writes must all happen or none of them |
## What a reference holds

- **Family and owner.** The family is the word the claim opens with on a page. The owner is the
  first role, and its page carries the claim.
- **Applies when**, and **use the cheaper thing when**.
- **Roles.** Each one is filled by a page title or a name from a page's contract.
- **Rules.** Each has a stable id, a statement and a check.
- **Example.** One small case as a UML diagram in Mermaid, with the rules it shows. An arrow with
  `creates` is a construction site, and a missing arrow is a missing import. It shows structure.
  The language skills say how the code is written.
- **Claim.** The lines a page writes, filled for the example. Each value is a name and not a
  sentence.

## How a design page claims a pattern

The page that owns the pattern carries the claim in its `Shape` section. Each role gets one
line, and each value is the title of a design page or a name from that page's contract.

```markdown
- **Creation**: abstract factory, per `design-patterns` "Abstract factory".
  - Family: Flavor
  - Family variant: Classic, Treasure, Gauntlet
  - Product: Monster Factory, Loot Factory, Site Factory
  - Client: Population
  - Chooser: Generate Command
```

A part that fills a role in a pattern owned elsewhere says so in one line and repeats no role.

```markdown
- **Creation**: client of the abstract factory [Flavor](../flavor/flavor.md).
```

A claim is complete when every role of the pattern has a value and every value resolves to a
page. A role left out is a finding against the design, before any code exists.

## How a rule is read

The check of a rule names its tier and its unit.

- **mechanical**: imports, names, signatures and construction sites decide it. The unit is
  where a script looks.
- **judged**: a reader answers yes or no with a reason. The unit is what the reader is shown:
  one function, one method, one class, one pair of classes or one module.

## Scope boundary

The ring a part belongs to is in `hexagonal-architecture`. The folder it lands in is in
`code-organization`. The choice between a function and a class, the width of a role and which
typed value to use are in `code-structure`.
