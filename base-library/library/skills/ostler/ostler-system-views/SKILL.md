---
name: ostler-system-views
description: "Writing and refreshing a view, a page that shows how several services of a product work together, drawn from their books: an architecture diagram, the flow of calls and events on one path, a usage handbook, a system document for a customer or an auditor. Load when asked for a system diagram, a doc that crosses services or a document to hand outside the project, or when `ostler book pages --stale` lists a view."
tags: [standards, docs]
---

# System views

A view is a page that shows how services work together: an architecture diagram, the flow of
one path across services, a handbook of how the system is used. Every node, edge and sentence of
a view rests on an element of a service book, and the view names those elements in a `pins:`
line. The books are replayed against the live apps, so a view is as true as its pins. The day a
pinned element says something else, `ostler book pages --stale` lists the view.

A view is a page of the product book, `products/<product>/<slug>.md` in the artifacts folder, or
`product/<slug>.md` beside `services/` in a repository that keeps its book. The [[ostler-book]]
skill owns the page format and the books themselves.

```
date: 2026-11-30
pins: services.shop.web:CheckoutPage, services.shop.api:PlaceOrder, services.shop.infra:Orders

How an order is placed.
```

## Writing a view

1. **Name the subject** in one sentence of the product's words, as a path someone or something
   takes: "how a report is compiled and delivered". The first body line of the page is that
   sentence.
2. **Gather from the books.** Read a book before any code, and read code for nothing a view
   states.
   - `ostler book search <term>` with each word of the subject finds the elements it touches, in
     every book of the product.
   - `ostler book system <module> --json` prints, for the product that book belongs to, every
     front door, runtime and resource, each request a page or a resource sends with the endpoint
     that answers it, and under `open` each request no book answers.
   - `ostler book explain <module> <Class>` prints one element whole. Its `asks:` and
     `asked by:` lines are edges to other books, and so is each neighbour it needs or reaches.

   Follow every edge out of every element on the path. Gathering is done when each edge is
   followed to a record, an outside system or an `open` line, or is named in the page as left
   out.
3. **Draw what the books state.** A node is an element or a book. An edge is a request, a
   route, an event, a grant or a call to a neighbour that some element states. A request under
   `open` is drawn as open, with the host it reaches. Write diagrams as Mermaid in a fenced
   block.
   - An architecture diagram takes its nodes from the runtimes, front doors and resources, and
     its edges from routes, `reaches` and grants.
   - A flow takes one journey and draws it as a sequence: the screen, the door, the endpoint
     that answers, each neighbour that endpoint calls, each event it sends.
   - A handbook is prose: the steps a user takes, from the journeys and screens, each step
     naming the screen it happens on.
4. **Pin** each element a node, an edge or a sentence was read from, as `<book module>:<Class>`,
   on the `pins:` line. A pin covers what `ostler book explain` prints of its element, and
   nothing else. A pinned screen covers its requests and the endpoints that answer them. A
   pinned endpoint covers the screens that ask it. A pinned runtime or resource covers its name,
   its grants and what it reaches. Read the `explain` of each pin: a fact the page shows that no
   pin prints is pinned through the element that prints it, or left out. Pinning is done when
   every node, edge and step of the page traces to a line some pin prints.
5. **Stamp** with `ostler book pages --stamp <slug>`. It keeps what each pin says today in
   `<slug>.pins` beside the page, a file the command owns and the page's commit carries. It
   refuses a pin no book has and a pin in a book that does not load, and then keeps nothing.
6. The view is done when `ostler book pages --stale` exits 0 and `ostler book pages --check`
   prints nothing for it.

## A view handed to a reader outside the project

A customer, an auditor or another team reads the body of the page where their documents live,
such as a wiki that keeps markdown. Write such a view for that reader:

- The body uses the product's words. It holds no class name, no host name and no project id.
  Those stay on the `pins:` line.
- A sentence states what a pin prints. A fact no book states is a question for the product's
  owner, kept out of the page.
- A topic the reader expects and no book covers is named in the body as not covered.
- A flow is a numbered list of steps, and each table states in words what a diagram shows, so
  the body reads whole where the diagram is not drawn.

Hand over the body alone, everything under the header's blank line, after
`ostler book pages --stale` exits 0. The handover is done when a reader who was given only that
body and the reader's own question finds the answer in it.

## Refreshing a stale view

`ostler book pages --stale` prints one block per stale view, `STALE <page>` and one line per
pin, and exits 1 when a view is stale. `ostler book land` prints the same blocks after a book
lands and never refuses on them. A repository that keeps its own book has no landing, so run
`--stale` there after each book change. Each line of a block is one pin:

| Line | Do |
| --- | --- |
| `says something else:` with the changed lines under it | Change each node, edge or sentence that rests on a changed line. A changed line the page shows nowhere changes nothing in the page. |
| `is gone` | Find where it went with `ostler book search`. Pin the element that replaced it, or remove what rested on it. |
| `was never stamped` | Read the element with `explain` and check the page against it. |
| `is in a book that does not load:` with the error | Repair the book first, following [[ostler-book]]. The view is judged once its books load. |

Stamp once every line is read against the page. A stamp says the page was compared with what its
pins say now, so it comes last. The refresh is done when `ostler book pages --stale` exits 0.
