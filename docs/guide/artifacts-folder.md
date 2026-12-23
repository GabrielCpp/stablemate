# The artifacts folder

The artifacts folder is the one place agents write what you do not review beside the code. It is a
git repository on your machine. The home config's `artifacts_dir` names it. Unset, it is
`stablemate/artifacts` under your user data folder, `~/.local/share/stablemate/artifacts` on Linux.
A workflow run started in a repository whose book lives there creates it on first use, and so does
`ostler book branch`. Neither adds a remote.

Every path below is printed by a command. An agent asks the command and never builds the path by
hand.

## Layout

```
<artifacts>/
  company/<slug>.md                               company book, written by people
  teams/<team>/<slug>.md                          team book, written by people
  products/<product>/
    <slug>.md                                     product book, one page per rule
    milestones/NNNN-<slug>/milestone.md           a release contract
    milestones/NNNN-<slug>/areas/<area>/          one product area: area.md, then one file per journey, mockup, grill and artifact
    manuals/<slug>.md                             a manual: the rules a person meets and the routes through them
  services/<repo>/<name>/                         service book of one service of one repository
    decisions/<slug>.md                           why, tied to an element of that service
  services/<repo>/stack/stack.yml                 the repository's stack root
  services/third_party/<vendor>/                  shared third-party vendor book (Documentation, no app)

  epics/<epic-id>/epic.md                         untracked from here down
  epics/<epic-id>/stories/<story-id>/story.md
  epics/<epic-id>/stories/<story-id>/spec/        plan, review and QA files of one story
  backlogs/<repo>/<area>/<id>/record.md           the register
  notes/<repo>/<slug>/                            an agent's working notes
  researches/  benchmarks/  scratch/
```

Git tracks the top half. The bottom half stands in for a ticket board or a scratch pad, and the
artifacts repository ignores it.

| Document | Command that prints its place |
| --- | --- |
| milestone folder | `ostler path milestone <slug>` |
| manual | `ostler path manual <slug>` |
| working notes | `ostler path notes <slug>` |
| epic folder | `ostler path epic <slug>` |
| story file | `ostler path story <story-id>` |
| spec folder | `ostler path spec <story-id>` |
| decision | written by hand into the service book's `decisions/`, listed by `ostler book decisions <module>` |
| product, team and company pages | `ostler book pages` |
| service book | `ostler book files <module>` |

Run each command from the code repository. Run in the artifacts folder itself, `ostler` knows no
product, so it lists every product's pages and refuses to create a milestone.

## How a repository reaches its product

Two names file everything. Both come from the code repository's `agents.yml`.

```yaml
book:
  product: acme        # default: the repository's name
  team: platform       # default: none, and then no team book is read
```

- **The repository name** files what belongs to one codebase: its service books under
  `services/<repo>/`, its register under `backlogs/<repo>/` and its notes under `notes/<repo>/`.
  The name is the workspace member name, else the folder name in lower case.
- **The product name** files what several codebases share: the product pages, the milestones,
  the manuals and the system design book under `products/<product>/`.

- **Third-party vendor books** shared by several products live under `services/third_party/<vendor>/`
  with `Documentation(sites=(...))` and no `app`, referenced from any product book via
  `book="services.third_party.<vendor>"`. A vendor book specific to one product may stay under
  `services/<repo>/<vendor>/`.

A product with an API repository and a web repository gives both the same `book.product`. Each
keeps its own service books. Both read the same product pages and the same milestones.

The link goes one way. A repository names its product. Nothing under `products/<product>/` lists
its repositories. A repository with no `book.product` is a product of its own.

`book.services` lists the services of the repository, and each one has a book under that name:

```yaml
book:
  product: acme
  services: [api, web, infra]
```

You decide what counts as a service. With no list, the books found on disk are the services.

`book.pages` lists pages of the repository that state behaviour, such as a design system, so a
search reads them. `book.same_words` lists groups of words that mean the same to the product.

`ostler search` started in a repository reads the company pages, its team's pages, its
product's pages, the manuals, the system pages, the `docs/` folder and its own service books. Started in the artifacts folder,
it reads every team's pages and every repository's books. `--service services.<other>.<name>`
keeps the hits of one book. `ostler book search` is the same search over the books and the pages.

## What stays in the code repository

- The code, and its `agents.yml`.
- Run folders under `.agents/`.
- The book, for a tool that publishes its own: `book.home: repo` keeps `services/<name>/` and
  `product/` in the repository. Milestones, manuals and notes still go
  to the artifacts folder.

A repository or an artifacts folder that still holds `docs/decisions` or
`docs/milestones` is in the old layout. `ostler` refuses to read it and prints the commands that
move it.
