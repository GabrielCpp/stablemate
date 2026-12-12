# Composite

**Family**: Structure. **Owner**: the Component.

**Applies when** parts form a tree, and a client treats a group the same as a single item.

**Use the cheaper thing when** the nesting has one level. A list holds it.

## Roles

- **Component**: the role a leaf and a group both fill.
- **Leaf**: each kind of single item.
- **Composite**: the group that holds components.
- **Client**: the part that calls the component.

## Rules

- **CP1.** Every leaf and the composite fill the component role. Check: mechanical, over their
  bases.
- **CP2.** The client calls component operations and never tests whether it holds a leaf or a
  group. Check: mechanical, over type tests in the client.
- **CP3.** The composite forwards to its children and combines their answers. It holds no rule
  of a leaf. Check: judged, per method.
- **CP4.** Operations that add or remove a child belong to the composite alone. Check:
  mechanical, over the component role's members.

## Claim

```markdown
- **Structure**: composite, per `design-patterns` "Composite".
  - Component: ...
  - Leaf: ...
  - Composite: ...
  - Client: ...
```
