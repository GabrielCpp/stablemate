---
name: system-views
description: "Writing and refreshing a view, a page that documents how several services of a product work together, drawn from their books: an architecture diagram, the flow of calls and events on one path, a usage handbook, a system document, or a feature tree that states why, what, who and how for every feature of a product. The request names the subject and the reader, the team or someone outside the project. Load when asked to document or draw a system or a flow that crosses services, for any reader, when asked where the intent of a feature is written or to cover a whole app feature by feature, or when `ostler book pages --stale` lists a view."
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

A request to explain every feature of a product, its why, what, who and how, is a feature tree: many views linked from one root. [references/feature-tree.md](references/feature-tree.md) holds its page and its steps. [scripts/feature_tree.py](scripts/feature_tree.py) writes the tree's links, fails when a screen or an endpoint has no page, and fails when a rewrite drops a fact.

## Writing a view

1. **Name the subject and the reader.** The subject is one sentence of the product's words, a
   path someone or something takes: "how a report is compiled and delivered". The first body
   line of the page is that sentence. The reader is who the request says the page is for: the
   team that builds the product, or someone outside the project. A request that names no reader
   is for the team. [The reader](#the-reader) says what each one changes.
2. **Gather from the books.** Read a book before any code, and read code for nothing a view
   states.
   - `ostler book search <term>` with each word of the subject finds the elements it touches, in
     every book of the product.
   - `ostler book system <module> --json` prints, for the product that book belongs to, every
     front door, runtime and resource, each request a page or a resource sends with the endpoint
     that answers it, and under `open` each request no book answers. A request listed with
     several endpoints is answered by the one whose method and path match it.
   - `ostler book explain <module> <Class>` prints one element whole. Its `asks:` and
     `asked by:` lines are edges to other books, and so is each neighbour it needs or reaches.

   Follow every edge out of every element on the path. Gathering is done when each edge is
   followed to a record, an outside system or an `open` line, or is named in the page as left
   out.
3. **Draw what the books state.** A node is an element or a book. An edge is a request, a
   route, an event, a grant or a call to a neighbour that some element states. A request under
   `open` is drawn as open, with the host it reaches. So is a call an element states to a
   system no book models, such as a mail provider. Write diagrams as Mermaid in a fenced
   block. The request decides the kind, and a page may hold more than one: a question about
   who may read a record gets the flow and a table of who may do what.
   - An architecture diagram takes its nodes from the runtimes, front doors and resources, and
     its edges from routes, `reaches` and grants.
   - A flow takes one path and draws it as a sequence: the screen, the door, the endpoint
     that answers, each neighbour that endpoint calls, each event it sends. A path no single
     journey covers is joined from the journeys it crosses and the `asks:` lines of its
     screens.
   - A handbook is prose: the steps a user takes, from the journeys and screens, each step
     naming the screen it happens on.
4. **Pin** each element a node, an edge or a sentence was read from, as `<book module>:<Class>`,
   on the `pins:` line. Any element `explain` prints can be pinned, a journey and a rule
   included. A pin covers what `ostler book explain` prints of its element, and nothing else.
   That includes the line of each decision printed under it, and not a fact only the
   decision's file states. A pinned screen covers its requests and the endpoints that answer them. A
   pinned endpoint covers the screens that ask it. A pinned runtime or resource covers its name,
   its grants and what it reaches. Read the `explain` of each pin: a fact the page shows that no
   pin prints is pinned through the element that prints it, or left out. Pinning is done when
   every node, edge and step of the page traces to a line some pin prints.
5. **Stamp** with `ostler book pages --stamp <slug>`. It keeps what each pin says today in
   `<slug>.pins` beside the page, a file the command owns and the page's commit carries. It
   refuses a pin no book has and a pin in a book that does not load, and then keeps nothing.
   The stamp keeps the pins and not the body. A later edit that adds a fact adds its pin and a
   new stamp, and an edit that only rewords needs neither.
6. The view is done when `ostler book pages --stale` prints no block for it and
   `ostler book pages --check` prints nothing for it. The command exits 1 while any other view
   is stale.

## The reader

The reader changes the words of the body and nothing under them. The gathering, the pins and the
stamp are the same for every reader, and a sentence states what a pin prints. One subject may
have a page for each reader.

| | The team that builds the product | A customer, an auditor or another team |
| --- | --- | --- |
| Slug | The subject: `how-an-order-is-placed`. | The subject and the reader: `how-an-order-is-placed-for-it-review`. |
| Names | Each service, endpoint, event and store as its book names it, so the reader finds it in the code. | The product's words. No class name, no host name, no project id and no account name. Those stay on the `pins:` line. A provider, its product and a region are the reader's words and stay. |
| A fact no book states | Named in the page as open or as left out. | A question for the product's owner. It goes in the report and stays out of the page. |
| A topic the reader expects and no book covers | Left out. | Named in the body as not covered. |
| A flow | A Mermaid sequence that names each call. | A numbered list of steps. Each table states in words what a diagram shows, so the body reads whole where the diagram is not drawn. |

A page read outside the artifacts folder, such as in a wiki that keeps markdown, is handed over
as its body alone, everything under the header's blank line, once `ostler book pages --stale`
prints no block for it. The handover is done when a reader who was given only that body and the reader's own
question finds the answer in it.

Report the page's path, what `--stale` printed, and each question no book answers.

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
pins say now, so it comes last. The refresh is done when `ostler book pages --stale` prints no
block for the view.
