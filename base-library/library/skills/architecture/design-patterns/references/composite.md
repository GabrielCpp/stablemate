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

## Example

A folder holds files and other folders, and each has a size.

```mermaid
classDiagram
    class Item {
        <<interface>>
        +size() Number
    }
    class File {
        +size() Number
    }
    class Folder {
        +size() Number
        +add(item)
        +remove(item)
    }
    Item <|.. File
    Item <|.. Folder
    Folder o-- "many" Item
    DiskReport ..> Item : reads
```

A file and a folder fill the same role (CP1). The report points at that role and at neither kind
(CP2). A folder's size is the sum of its items' sizes (CP3). `add` and `remove` are on the folder
alone (CP4).

## Claim

```markdown
- **Structure**: composite, per `design-patterns` "Composite".
  - Component: Item
  - Leaf: File
  - Composite: Folder
  - Client: Disk Report
```
