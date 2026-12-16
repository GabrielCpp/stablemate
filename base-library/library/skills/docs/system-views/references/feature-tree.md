# A feature tree

A feature tree answers four questions for every feature of a product: why it exists, what it
is, who uses it, and how a person uses it. It is a set of views, one per feature, linked from
one root page. A person new to the product starts at the root and follows links down. Each page
pins the screens and endpoints it describes, so `ostler book pages --stale` lists a page the day
its part of the app changes.

The tree lives in the product book, under `products/<product>/features/`. The root is
`index.md`. Each area is a folder with its own `index.md`, and each feature is one page in its
area's folder.

## The page

```
date: 2026-12-15
sources: the books of the product and the texts of the app, read 2026-12-15
pins: services.shop.web:CartPage, services.shop.api:AddToCart

A cart holds what a person means to buy before they pay.

Part of [Orders](index.md).

## Why

## What

## Who

## How

## Not known
```

- **The statement** is the first line of the body. It defines the feature in one sentence, in
  the product's words. A parent page lists each child with its statement.
- **Why** says what a person would lack without the feature. It links its source: a decision
  of a book, a product page, or a text the app shows. A reason the books state nowhere starts
  with "Inferred" and names what it was inferred from. A reason nobody can find says "Not
  known". A source the page cannot link, such as a document outside the books, is named with
  "Stated in".
- **What** says what the feature is in the person's words: what it holds and how it relates to
  the other features. It links the page of each feature it names.
- **Who** names each kind of person who meets the feature and what they do with it.
- **How** gives the steps a person takes, each with the label the screen shows in double
  quotes.
- **Not known** holds each question about intent that only the owner can answer. The script
  gathers every one into a list on the root page.

The script writes the "Part of" line, each parent's list of children and the root's list of
questions. Write the rest by hand.

## Building the tree

1. **Read what the product says of itself.** `ostler book pages --level product` lists the
   product pages, and the app's own texts hold its landing page, its terms and its account
   types. The root page draws from them: what the product is, the words a person must know,
   every kind of person it serves, and the path one piece of work takes across the areas.
2. **List the surface.** The screens and endpoints of the product's books are what the tree
   must cover. Write the root page, then run `check` with a `--book` for each book of the
   product. It lists every screen and endpoint no page pins yet.
3. **Group the surface into areas, then features.** An area is a thing a person works with,
   such as a project or a price list. A feature is one thing a person does with it. Name each
   page by what the person does, never by a screen's class.
4. **Write each page from the books.** `ostler book explain <module> <Class>` gives the labels,
   the rules and the decisions of each element. `ostler book decisions <module>` gives the
   reasons. Read code only for a fact no book prints. A claim you have from a summary or a name
   is a guess until you have read it in a book or the code. Check it, or mark it "Inferred".
5. **Link and check.** Run `index`, then `check`. It fails on a page missing a part, a Why with
   no source, a dead link, a page no link reaches, an out of date list of pages, and a screen or
   endpoint no page pins. Fix the pages until it passes.
6. **Stamp.** Run `ostler book pages --stamp <slug>` for each page, then `ostler book pages
   --check`.
7. **Hand the tree to a cold reader.** Start a subagent on the smallest model with no other
   context. Give it the root page's path, tell it to follow links inside the tree only, and ask
   the owner's own questions: what a thing is, who needs it, why it exists. Ask it to list each
   term it could not place, each sentence that was hard to follow and any two pages that
   disagree. Fix every finding in the pages. A reader that misread shows where a person will
   misread too.
8. **Make the prose read well.** Join each fact to its reason, so a page reads as connected
   sentences and not a list of facts. Then run `same`. It fails when the rewrite lost a link, a
   screen label, a part, a pin or an "Inferred", "Not known" or "Stated in" mark that the last
   commit held. Commit before the rewrite, so the commit is what it compares against.

Report each line of the root's questions list to the owner in one batch. When two books
disagree about a feature, the page says what each one states and the report names the
conflict. Settle neither side.

## Keeping the tree true

`ostler book pages --stale` lists each page whose pins changed. Refresh it as any stale view.
A new screen or endpoint makes `check` fail until a page pins it. Write that page, or add the
pin to the page whose feature it belongs to, then run `index` and `check` again.

The commands run from the root of the artifacts folder:

```bash
python3 <this skill's dir>/scripts/feature_tree.py index products/<product>/features
python3 <this skill's dir>/scripts/feature_tree.py check products/<product>/features --book services/<repo>/web --book services/<repo>/api
python3 <this skill's dir>/scripts/feature_tree.py same products/<product>/features
```
