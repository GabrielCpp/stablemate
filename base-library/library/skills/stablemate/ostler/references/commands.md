# The commands on a service book

Every command takes a book's module, such as `services.acme.notes`. `--app` names the checkout of the app's code, and is the current folder when left out. Exit 2 means the command was refused, with the reason on one line.

| Command | What it answers | Exit |
| --- | --- | --- |
| `ostler book check [module] [--app ROOT]` | Each thing the book leaves unsaid or says wrong. With `--app`, also each line of `SOURCES` whose code moved. With no module, every book of the repository. | 0 when it prints no finding, else 1 |
| `ostler book run <module> [--only NAME]... [--copy NAME] [--out DIR]` | Plays the entries on a copy of the stack that starts empty and is taken down after. With `--only`, the other entries only fill the app. | 0 green, 1 not green, 3 could not judge |
| `ostler book look <module> [--only PAGE]... [--copy NAME]` | Takes a picture and the measures of each case of each web page into `look/`, and names each file that is new or changed. | 0 taken, 1 a page is not what the book says, 3 could not judge |
| `ostler book missing <module> --app ROOT [--under FOLDER]...` | Each committed source file no line of `SOURCES` names, reaches or leaves out. | 0 when there is none |
| `ostler book stale <module> --app ROOT [--since COMMIT] [--story ID]` | Each file of the book whose code moved since it was read, and each new source file. `--since` and `--story` keep to what that work changed. | 0 when current |
| `ostler book stamp <module> [FILE or NAME]... --app ROOT [--audited]` | Marks the lines named, or every line with `--audited`, at the committed code of today. | 0 |
| `ostler book affected [module] --app ROOT --since COMMIT [--out DIR]` | The entries a change asks to play, and each changed symbol no line reaches. Writes `<name>-affected.json`. | 0 |
| `ostler book explain <module> <Name>` | One item: its file, what it uses, what uses it, its code, its decisions. For a page, what each control leads to and what is met after a save. For an entry, the calls that hand it a value or take one from it. | 0 |
| `ostler book decisions <module> [--story ID]` | Each decision with its story. | 0 |
| `ostler book search <term> [--service <module>] [--kind KIND]` | Items, decisions and pages that hold the term, over every book. | 0 |
| `ostler book pages [--level company\|team\|product] [--check]` | The pages above the services. | 0 |
| `ostler book branch` and `ostler book land` | Open and land the book branch of the current code branch. | 0 |

## What a play does

`run` checks the book first and stops when it is not clean. Then it fills the empty app with the book's own commands, tries each entry with fitting, missing, wrong and too long inputs, uses it in the odd ways callers do, takes away the store and each other company in turn, and compares every answer, page and effect with the book. At the end it tells the app to stop and holds its whole log against the lines the book states. A page is met through a browser, and the shortest way to each of its acts and ends is played.

The odd ways are these. A call goes out with no body, a broken one, text after it, names in capitals and a body one byte too long, with a query name twice, with another method, and from a page of another site. A command gets an unknown option, `--name=value` and an option twice. The book says what each gives in [what every entry shares](reading.md#rules-for-what-every-entry-shares).

The report has these lists:

- **Wrong**: the app does something else than the book says.
- **Gap**: the app gives something the book does not state, such as a header or a log line.
- **Never tried**: an end that no step met. **Not judged**: a thing the play could not hold against the book.
- **No play**: one of those two that carries a reason.
- **Not run**: the lines of the app no step ran, when the [stack](surroundings.md) has a part with `coverage`. They leave a play green. Read each one, and write or try the behaviour it holds. `--out` keeps the whole list in `<name>-not-run.txt`.

A play of the whole book is green when the first four are empty. Reach each untried end with a part of the stack, a stand-in or a captured answer. When nothing on this machine can, say why in the entry: `unplayed = {QuotaSpent: "the company resets it once a month"}`, or one text for the whole entry. A reader holds each reason against the app. A reason whose end a play then meets is a finding. A play with `--only` lists untried ends and stays green.

A finding says which entry, with which steps, what the book says and what the app did. Find out which side is wrong by [which side is true](../SKILL.md#which-side-is-true) before changing either.

Screens of a phone, a desktop window and a game are checked and not played. `look` does not take them. Put their pictures in `look/<Screen>/` yourself, from the running app. Their book rests on reading the code, so an [audit](../SKILL.md#write-a-first-book) counts double there.

## What `look` keeps

`look` plays the web pages and takes each set of parts a page can show, once. It writes these files:

```text
look/files/logo.svg                                      each picture, font and sound the pages load
look/TicketPage/open.laptop.light.png                    the page as it opens
look/TicketPage/press-button-edit-title.laptop.light.png after the steps in its name
look/TicketPage/press-button-edit-title.laptop.light.values
```

A `.values` file gives each drawn part one line, from the top of the page. Lengths are in pixels:

```text
"Edit title"  at 8,80 size 63x21  Arial 13.3333px 400 #000000  on #efefef  border 2px #000000
```

The words after the size are the font, its size, its weight and its colour. `on` is the background. A colour with 8 digits lets what lies behind it show. `round` is the radius of a corner. `heading 2` is the rank of a title, as a screen reader says it. `spaced` is the room added between letters. `shadow` gives a shadow's colour, its move right and down, its blur and its spread. `blurs what is behind by` is the strength of the blur.

No file shows what stands only under the pointer or while a change runs. Write those values in the decision that explains the look: colours, shadows, how long a change takes and its curve.

`looks = Looks(size=("phone", "laptop"), theme=("light", "dark"))` in the Service names the sizes and themes. Name each one the app adapts to. Without it, a page is kept on a laptop in light.

A page is kept from the steps that begin on it. A page a link leads to is kept under its own name, from its own steps.

`run` compares no picture. It reports a gap for a web page that has no look. To see how a changed or a rebuilt app looks beside the book, run `look` on it and read the files it names. A picture that holds a clock or a drawn id changes at each take.

- `not judged` names a page the play could not finish, and the exit is 3. Its other cases are kept.
- `not kept` names a file that no part of the stack gives, such as another company's.
- `left over` names, for a page the play finished, a look no case makes any more, for you to delete.

## SOURCES

```text
under  api/
leave  api/testdata/**  samples for the tests
core/read_note.py        api/notes.go::Read         5c1e09aa
entries/get_note.py      api/routes.go::getNote     91f2d47b
```

- `under FOLDER` keeps the book to one folder of the repository. Without it, the book answers for every source file.
- `leave PATTERN REASON` takes files out that no person or program meets, such as tests and build scripts.
- Any other line is a file of the book, the code it says, and a mark. You write the first two and `stamp` writes the mark. A file of the book may have several lines. `service.py` and `plays/` need none.
- A mark covers the named symbol and what it calls, up to a symbol another line names. A shared helper with its own line then moves one line when it changes. A file that a named symbol reaches needs no line of its own.
- Only committed code is read.
