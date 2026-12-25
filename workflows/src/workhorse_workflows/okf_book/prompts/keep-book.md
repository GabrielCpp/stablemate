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

1. `ostler book check {{ module }} --app {{ app }}` prints nothing to fix.
2. A reader who did not write the book finds no hole in it, or {{ readers }} readers have read it
   and you closed what the last one found. Start one subagent with only these lines:

   > Audit a service book. Load {{ skill_command("ostler") }} and follow its `references/book-audit.md` guide.
   > The app: `{{ app }}/`. The book: `{{ book_root }}/{{ folder }}/`, module `{{ module }}`.
   > Read {{ scope }}.
   > Write your findings to `{{ audits }}/N.json`, where N is one more than the last file there.

   Each reader is a new subagent. Where you can start none, follow that skill yourself.
3. `ostler book run {{ module }}`, started from `{{ app }}/`, exits 0. Where the app cannot run on
   this machine at all, say why under `unplayable`.

The run repeats these three after your turn and commits the book, so leave the commit to it.
Write only in the book's folder and in the stack's.

{{ result_schema }}
