# Interpreter

**Family**: Behaviour. **Owner**: the Expression.

**Applies when** rules change more often than code ships, so they are written as data in a small
language and evaluated.

**Use the cheaper thing when** the rules change with the code. Write them as functions.

## Roles

- **Expression**: the closed set of node types of the language.
- **Parser**: the part that turns text or data into expressions.
- **Evaluator**: the part that computes an answer from expressions.
- **Context**: the values an evaluation may read.

## Rules

- **IN1.** The set of expression types is closed and stated. Check: mechanical, over the
  subclasses or the union of the expression.
- **IN2.** The parser and the evaluator are separate parts, and the evaluator imports no parser.
  Check: mechanical, over the evaluator's imports.
- **IN3.** An evaluation reads the context and changes nothing. Check: judged, per method.
- **IN4.** An invalid program is refused when it is parsed, with the place of the fault. Check:
  judged, per function.

## Example

A shop writes its discount rules as text, such as `total * 0.1 + 5`.

```mermaid
classDiagram
    class Formula {
        <<closed set>>
    }
    class FormulaParser {
        +parse(text) Formula or Fault
    }
    class FormulaEvaluator {
        +evaluate(formula, basket) Number
    }
    class Basket {
        <<interface>>
        +valueOf(name) Number
    }
    Formula <|-- Literal
    Formula <|-- Name
    Formula <|-- Sum
    Formula <|-- Product
    Sum o-- "2" Formula
    Product o-- "2" Formula
    FormulaParser ..> Formula : creates
    FormulaEvaluator ..> Formula : reads
    FormulaEvaluator ..> Basket : reads
```

The set under Formula is the whole language (IN1). No arrow joins the evaluator and the parser
(IN2). The basket offers a read and nothing else (IN3). The fault leaves from `parse` and carries
the position in the text (IN4).

## Claim

```markdown
- **Behaviour**: interpreter, per `design-patterns` "Interpreter".
  - Expression: Formula, as Literal, Name, Sum, Product
  - Parser: Formula Parser
  - Evaluator: Formula Evaluator
  - Context: Basket
```
