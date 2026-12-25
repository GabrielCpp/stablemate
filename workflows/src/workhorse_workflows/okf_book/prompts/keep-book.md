# okf-book — keep the book of one service

Leave behind the finished service book of `{{ service }}`: it says everything the app does today,
someone who holds only the book could write the app again, and the commands named below find
nothing to say. You own this book from its first line to its last.

- The app: `{{ app }}/`. Its code is true wherever the book or an older page says otherwise.
- The book: `{{ book_root }}/{{ folder }}/`, module `{{ module }}`.
- The stack that plays it: `{{ book_root }}/{{ stack }}/`, shared with the repository's other books.
{%- if old_book %}
- An older book of this service, kept as notes: `{{ old_book }}/`. Its decisions are still in the
  book's folder. Leave the notes as they are.
{%- endif %}

The format, and the steps to write a first book, to move an older one and to catch up with
commits, are in the `ostler` skill's `references/book.md` guide. Load it first:
{{ skill_command("ostler") }}

This is what stands against the book now:

{{ red }}

The book is finished when, in this order:

1. The behaviours of the app are listed from its code alone, one file for each area under
   `{{ behaviours }}/`.
{%- if whole %} Do this before you write a line. Split the app into areas of one session's
   reading each, so that every source file is in one. The area `shared` is what every entry
   meets: the door, how a body, a query and a command line are read, headers, other methods,
   pages of other sites, the start, the settings, the log lines and the stop.
{%- else %} An area here is a part of the app that changed since the book was read, with the
   behaviours of the changed files.
{%- endif %} Start one subagent for each area, side by side, with only these lines:

   > List the behaviours of one area of an app. Load {{ skill_command("ostler") }} and follow
   > the part "List the behaviours" of its `references/book-audit.md` guide.
   > The app: `{{ app }}/`. The area: AREA, which is FILES.
   > Write the list to `{{ behaviours }}/AREA.json`.

2. `ostler book check {{ module }} --app {{ app }}` prints nothing to fix.
{%- if whole %} Write what the area `shared` lists first, and play it with one entry before you
   write any feature. When you hand parts of the book to helpers, `shared` has one owner, and
   the others leave its files alone.
{%- endif %}
3. A reader who did not write the book finds no hole in each area. Start one subagent for each
   area, side by side, with only these lines:

   > Audit a service book. Load {{ skill_command("ostler") }} and follow its `references/book-audit.md` guide.
   > The app: `{{ app }}/`. The book: `{{ book_root }}/{{ folder }}/`, module `{{ module }}`.
   > The area and its behaviours: `{{ behaviours }}/AREA.json`.
   > Write your findings to `{{ audits }}/AREA/N.json`, where N is one more than the last file there.

   Close each hole, then send a new reader to that area. Go on until a new reader finds none.
   Where you can start no subagent, follow the skill yourself.
4. `ostler book run {{ module }}`, started from `{{ app }}/`, exits 0. Where the app cannot run on
   this machine at all, say why under `unplayable`.

{% if whole %}
Give the stack a part that counts the lines the app runs, and one that runs the app's own code for
the rules of the book, where the language has the tools. The play then lists the code no step ran.
That code is one more area, `unrun`: have it listed and read like the others.
{% endif %}
When the operator answers that a behaviour stays out of the book, write that as a decision, with
the operator's words. The readers then take it as settled.

The run checks all four after your turn and commits the book, so leave the commit to it.
Write only in the book's folder and in the stack's.

{{ result_schema }}
