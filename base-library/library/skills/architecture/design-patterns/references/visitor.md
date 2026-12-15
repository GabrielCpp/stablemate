# Visitor

**Family**: Behaviour. **Owner**: the Element.

**Applies when** many unrelated operations run over a fixed set of node types, and new
operations come more often than new node types.

**Use the cheaper thing when** the language matches on a closed set of types. One function with
one case each is a visitor already.

## Roles

- **Element**: the closed set of node types.
- **Visitor**: the role with one operation per node type.
- **Visitor variant**: each operation over the nodes.
- **Traversal**: the one part that decides the order nodes are visited in.

## Rules

- **VS1.** The set of node types is closed and stated. Check: mechanical, over the subclasses or
  the union of the element.
- **VS2.** Every visitor variant handles every node type. No default case swallows one. Check:
  mechanical, over the cases of each variant.
- **VS3.** A node holds no logic of an operation. Check: judged, per class.
- **VS4.** The order of the visit is decided in one place. Check: judged, per function.

## Example

A document is made of three kinds of block, and new outputs keep arriving.

```mermaid
classDiagram
    class Block {
        <<closed set>>
    }
    class BlockVisitor {
        <<interface>>
        +heading(block)
        +paragraph(block)
        +picture(block)
    }
    class DocumentWalk {
        +walk(document, visitor)
    }
    Block <|-- Heading
    Block <|-- Paragraph
    Block <|-- Picture
    BlockVisitor <|.. HtmlOutput
    BlockVisitor <|.. WordCount
    BlockVisitor ..> Block : reads
    DocumentWalk ..> Block : orders
    DocumentWalk ..> BlockVisitor : calls
```

The set under Block is complete (VS1). The visitor has one operation per kind, so an output that
skips one does not fill the role (VS2). A block lists no operation (VS3). Only the walk decides the
order (VS4).

## Claim

```markdown
- **Behaviour**: visitor, per `design-patterns` "Visitor".
  - Element: Block, as Heading, Paragraph, Picture
  - Visitor: Block Visitor
  - Visitor variant: Html Output, Word Count
  - Traversal: Document Walk
```
