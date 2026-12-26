# Words

This page lists every word a book in [three layers](three-layers.md) is written with, and a word that is not here is refused.

A writer looks here for the word that says what they see in an app. A builder looks here for what a word means, after the rules of [reading](reading.md). The check that loads a book reads the same list, so a book holds no word, argument or fact that this page does not define.

Text given to a part is the text shown. Anywhere else, text the app puts out stands in `Exact("...")`, and any other sentence is refused, because no play can check one.

## The book

| Word | What it says | What it takes |
|---|---|---|
| `Service` | The front page of a book, in `service.py`. That file imports each entry and lists it here. Its sentence says what the service does for the people who use it. | `entries`: every Entry of the book<br>`shared`: every Around of the book<br>`looks`: the `Looks` its screens are kept at<br>`without`: what the app does not have, with the reason: {'start', 'stop', 'settings' or 'logs': why}. A log that is there and that nobody compares says so here |
| `Looks` | The settings each screen is kept at, in `looks` of the Service. `ostler book look` takes one picture of each case at each of them. Left out, a laptop in a light theme. | `size`: 'phone' 390 by 844 pixels, 'tablet' 820 by 1180, 'laptop' 1280 by 800, 'wide' 1920 by 1080, or several of them<br>`theme`: 'light', 'dark' or both |

## Values

| Word | What it says | What it takes |
|---|---|---|
| `Record` | A thing the app knows, with its fields. A value of one is written with its field names, as in `Game(score=0, lives=3)`, in a core, in a rule and as the `starts` of a Held. A field left out has its `starts`, else None. An example may write it as its values in order. |  |
| `Field` | One value of a record: a type (`str`, `int`, `float`, `bool` or `bytes`, whose length is counted in bytes, or `dict`, a table of names to values, which a file holds as JSON). An amount of money is an `int` of its smallest coin, or a `str` such as '20.00', a list of allowed values, or [Record]. A record may name a field of another record as its own, as in `member = Member.id`. | `longest`: most characters or items<br>`least`: the lowest number, or the fewest characters or items<br>`most`: the highest number<br>`unique`: no two records share it<br>`optional`: may be missing<br>`starts`: value when nobody gave one<br>`shape`: the form of its text: a pattern, or one example for a time, always in the zone the example shows<br>`other`: what a value outside the list gives, stored or answered by a model: 'as it is', or a value of the list<br>`by`: the rule that works it out. Each input of it is a field of the same record, by name<br>`grows`: True when each one the app draws is greater than those before it, compared by its bytes, so a list can stand in its order. Only a 'random' value says it, for 'uuid 7', 'ulid', 'counted' and 'clock' grow by themselves<br>`drawn`: how the app makes it: 'uuid 4', 'uuid 7', 'ulid', 'counted' (one more than the last, from 1), 'clock' (the time now) or 'random'. The last two also say their `shape`. A core gets the value early by a yield of that field. When the book's own record `Bid` has `at = Field(str, drawn='clock', shape=...)`, `now = yield Bid.at` reads the clock, and that is the only way to read the time. The value itself is free wherever it shows, and its form is not |
| `Held` | A value the page or the running app remembers and no place keeps. | `starts`: first value. It may be None or a whole record<br>`until`: when it is forgotten: 'page closes', 'app stops', 'reload', or a time, which starts again each time the value is set. Going to another page closes the page, and so does another value in a `{blank}` of its address. A changed query or # part is the same page<br>`per`: one for each: 'tab', 'address', 'window', or a Field |
| `Setting` | A setting of the app. A value that dev, staging and prod each have their own of is one too: the book names it, says what it is for, and holds none of the values. Its type comes first, as in `Setting(str, sources=('GUARD_KEY',), secret=True, missing=Exact('...'))`. The first source that has a value wins. | `sources`: '--flag', 'ENVIRONMENT_NAME', 'file.toml', 'address', 'build'<br>`starts`: value when no source gives one<br>`wrong`: the Result of a bad value<br>`missing`: what the app says when no source gives one, as an Exact. It then does not start. A program with an error output says it there and ends with 1, unless an Entry says another number<br>`secret`: never shown or logged<br>`when`: only in these builds |
| `Texts` | The text shown, one key per text, one file per language. | `languages`: the languages the app has, as codes such as 'en'<br>`chosen`: where the language comes from, first to last: 'the account', what the person chose there; 'the browser', what it asks for; 'the machine'<br>`missing`: the language that stands in |
| `Listed` | A list, with its exact order. | `by`: fields or blanks of the path from first to last, each up (the smallest or the earliest first) or down, or 'as given' for the order the place gives<br>`text`: how text compares: 'bytes', 'letters' (as if every letter were small, then as bytes) or a language<br>`ties`: what settles a tie, or 'any'<br>`most`: how many<br>`of`: only these rows. A kept field, such as Notes.owner: the rows where it equals what the move takes under that name. A condition on the row itself, such as Orders.closed_at < Order.before. Or a rule, which gets the row's fields and the move's `takes` by name. A tuple when all must hold<br>`after`: a field the move takes, or a tuple of them: the values of `by` and `ties` in the last row already given. The list goes on with the row that follows, also when that last row is gone. An empty one starts at the first row |
| `Signed` | The secret a call carries, and whose it is. | `whose`: 'the app' for one shared by everyone, or 'the person'<br>`body`: the name of the secret in the body<br>`header`: the header, with {value} for the secret<br>`cookie`: the cookie that carries the secret<br>`query`: the query name that carries the secret<br>`command`: the command that already holds it |
| `Exact` | Words the app puts out, letter for letter. {name} stands for an input of the entry, a held value of the page, a field of the record, a field of a held record, or a field of the result it is shown on. |  |

## What comes out

| Word | What it says | What it takes |
|---|---|---|
| `Place` | Where something is kept, or a thing outside that the app drives. Set `at`; `copy_of`, `read_by`, `kept_for`, `refreshed` when it is a copy. `sample` is a real file or answer, which gives the shape and the type of all it holds. `others` says whether what it does not name is `kept` or `dropped` on a write. `signed_by` is a Signed, or 'nobody'. A path goes down one name at each dot, `0` is the first item of a list, and `*` is every item. The keys of a move's `takes` read the same way. `absent` says whether a write to one that is not there makes it (`made`, with its folders) or is `skipped`. `damaged` says whether a write over one it cannot read is done (`replaced`) or not (`left`, which answers `damaged`, refused). A read of a list with one it cannot read answers `damaged` for the whole list, unless `damaged` is `skipped`, which passes over that one. Left out, `others` is `kept`, `damaged` is `left`, and a file's `absent` is `made`. For a row the move decides. Reading or lending one that is not there gives the answer `nothing`. `None` stands for an answer nobody knows, and `nothing` for a thing that is not there. `free` works as on an Entry. The `at` of a place on `call` is the first part of the address, a Setting, and the `path` of a move comes after it. `sends` is each request a company sends this app: {a name: (the address of the entry, seen or assumed with a capture of the whole request)}. |  |
| `Keeps` | Where one field stands in a place: a name, a path of names with dots, 'one line each' or 'whole file'. | `written`: a rule from the value to what is stored, or two rules, the second for the way back<br>`lost`: what the way there and back drops, each with its reason<br>`locked`: what the page lets nobody edit, because the way back cannot hold it<br>`unique`: the place refuses a second row with the same value<br>`longest`: most characters the place holds<br>`on_write`: what the place changes by itself<br>`old`: shapes written before, with the rule that brings each to today's |
| `At` | Where a place is. `At(store)` is all the app remembers by itself, and names no table, column or path, because each app built from the book chooses them. `At(store, product='Acme Identity', shared_with='the web app')` is one that another app uses too, so a builder keeps that product and its form. `At(store, 'each browser')` and `At(store, 'each device')` are one for each of these. A {blank} in its name makes one place for each value, and the move fills it from its `takes`. | `facts`: facts of its surface. In a file's path, `~` is the home folder of the person who runs the app |
| `seen` | The answer was captured from the real thing. It takes the date and the file that holds the capture. |  |
| `refused` | The place said no. It takes how sure the book is, and `reason`: the path of the reason in the answer, or the text that stands for it. `otherwise` is the text when that path holds nothing. |  |
| `assumed` | Nobody saw it. The reason to believe it. |  |
| `asked` | Nobody knows. The question to answer first. It may stand wherever a value belongs, and so may assumed. |  |
| `Move` | One thing done to a place. Set `to`, `does`, what it `takes` and `gives` by fact, its `answers`, `changes` for the fields it writes, and `within`. `rows` says which rows: the unique field that picks one, or a Listed for several. One row gives its fields by name, and several give `rows`. `only_if` is a condition between a field of the row and a field the move takes, as in `Lots.high < Offer.cents`, or a rule that gets the row's fields and the move's `takes` by name. The place looks at it in the same step as the write. A write that finds no such row answers `nothing`, and one that repeats a unique value answers `taken`. An answer not listed counts as `None`, no answer at all. |  |

## What is decided

| Word | What it says | What it takes |
|---|---|---|
| `rule` | A decision over values, as a function whose examples are run. Each example is ((inputs), result), and a rule on an event gets each event fact and each input of the core under its own name. Any other name is refused. | `exact`: files of more examples |
| `Result` | One way a core can end. Its fields are what it tells. A field taken from a record, such as `title = Ticket.title`, becomes what the page shows for that field of that record, in every part of the page. The record is picked by the `unique` field the Result gives, or else by the one the core was given. |  |
| `Core` | What the app decides. `results` lists every end, `run` yields moves and returns a Result. Each input of `run` names the field it is, as in `run(self, id: Note.id)`. |  |
| `Together` | Moves that are all kept or none. When one is refused or the app stops, what the others wrote is taken back, a file included. Nobody else reads a half of it. A write in it is to a row, or to a file outside `cloud`. A read may stand there too. |  |
| `Alone` | Only one at a time under this name. Gives late when the turn did not come. The turn is let go when the block ends, or when the copy that holds it has crashed or been killed. Time alone never takes it. | `within`: longest wait for the turn. It does not bound the work done in it<br>`across`: 'app', 'machine' or 'every copy'<br>`waiting`: how many may wait. One more is late at once |
| `AfterAnswer` | Goes on after the answer left. | `within`: longest time for the work done after the answer |
| `ForEach` | One core or move for each item. | `at_most`: how many at once<br>`order`: 'as listed' or 'any'<br>`on_refusal`: 'stop' or 'go on' |
| `Wait` | Lets time pass. Two times mean one drawn between them. |  |
| `Between` | A number drawn between two ends, each as likely. As a wait it is in seconds, and may be a fraction. | `whole`: only whole numbers |
| `Seeded` | Random numbers that come out the same each time from one start. `by` names the published generator. A rule gets them as a list, in the order it uses them. | `by`: the generator, such as 'MT19937', with its published number to a value between 0 and 1<br>`most`: how many the rule may use |
| `Until` | Looks again until it is true. Gives late when time ran out. | `every`: time between two looks<br>`within`: longest time in all |
| `Again` | Tries a move again until an answer is not worth another try, and gives the last answer. | `times`: how many tries in all, the first one counted, or 'until it works'<br>`after`: the wait between two tries: one time, a tuple with one time for each gap whose last one serves every gap after it, a Between drawn anew for each gap, or a rule that gets the number of tries made<br>`on`: the answers worth another try. Every refusal when left out<br>`spread`: a share of the time drawn at random |
| `Stop` | Stops something that runs: a Runs, a started program, a line. | `gently`: signal and time before it is forced |
| `Pieces` | The pieces of a running move, or of an Again around one, whose answer comes when the first piece does, each through a rule that also gets what the last one left. | `through`: the rule each piece goes through. It gets the piece and what it gave for the one before<br>`starts`: what the rule gets first<br>`silence`: longest time without a piece<br>`within`: longest time in all |

## What goes in

| Word | What it says | What it takes |
|---|---|---|
| `Act` | One event and what it does. Its source is a part, `page`, `clock`, `app`, a Place or a Core that ended. The first Act of an entry that fits wins. | `key`: which key, signal or hook, for a key that goes down and for one let go. Keys are named 'Enter', 'Escape', 'Space', 'Tab', 'Left', 'Right', 'Up', 'Down', 'Delete', 'Backspace', a letter as printed on it, or several joined, 'Control+S'. A key that only finishes composing a character is not one<br>`when`: a condition on held values, on `window`, or a rule whose inputs carry the names of the event's facts, such as `dx`<br>`after`: how long<br>`every`: a time, or a rate such as '60 per second'<br>`at`: a time of day, '03:10', or a day and a time, 'Monday 08:00' or 'day 1 08:00' of the month<br>`zone`: such as 'America/Toronto', or 'the device'<br>`batch`: events within this time of the first count as one<br>`missed`: 'run once', 'skip' or 'run each' when the app was not there<br>`retry`: an Again when it fails<br>`does`: one or more things to do<br>`on`: {Result: what to do then}, with the same acts as `does`, a `Runs` too<br>`default`: 'kept' or 'stopped': what the surface would do by itself |
| `From` | Where an input comes from: 'path', 'query', 'header', 'body', 'cookie', 'argument', 'input', 'environment', 'message', 'held'. | `name`: its name there, when it is not the name used here. A dot goes one name down in a body or a message, as in 'tool_input.command'. Standard input is one JSON object when each `input` has a `name`, and with none it is the whole text<br>`of`: the field it is. The check ties it to every place that gives or takes that field<br>`wrong`: the Result of a bad value, and of a missing one when nothing else is said. Its answer may name the input, and shows it as it came<br>`missing`: the Result when nobody gave one, where it differs from `wrong`<br>`starts`: value when nobody gave one<br>`check`: a rule from what came to the value. An address, a header or a command line always gives it text. None means it is wrong. The limits of the field are looked at after it |
| `Leads` | The address of another entry, or of a Place outside the app, given out as a value. `with_` fills each blank of that address with a field. | `with_`: {blank: field}<br>`path`: of an address outside the app: what follows the first part<br>`query`: {name: value} of an address outside the app<br>`base`: the first part of the app's own address, a Setting, when the link is opened outside the app: in a mail, or by a company that sends the person back |
| `Shows` | What an entry gives back or shows, by the facts of its surface. |  |
| `Entry` | One way in. Set `on` to its surface, `address` (what the caller names, or the Place whose messages or changes start it), `open_to`, `takes`, `runs`, and `answers` with a Shows for each Result, or a tuple of Shows when an end also says something elsewhere, such as a line on standard error. `says_nothing_on` lists each Result nobody is told of. `free` names what may differ between two runs or two apps, as in `free = {"seconds": "it counts from when the page loaded"}`. Each name is a blank, a field, a header or a part that this one holds, and its value says why nobody who meets it would care. `unplayed` says why no play can meet an end, as in `unplayed = {CardStolen: 'only the bank can refuse a card so'}`, or one text for the whole entry. `acts` lists what it does at a time or on an event, as in `Act(clock, "at", ...)`. `at_most` is how many run at once in one copy of the app, such as '10 at once', and the next one waits. `within` is the longest time for one answer. An entry that decides nothing sets `gives`, one Shows, in place of `runs` and `answers`. The address 'anything else' is what no other entry of the surface has. On a command it may take one argument, which is all that was typed after the program. Where the commands of the book start with different words, it is the whole line. `open_to` is 'everyone', or the Result that lets a caller in: the core that ends in it runs first, and each of its other ends is answered too. |  |
| `Screen` | An Entry on a page, with `layout`, `acts` and `head`. |  |
| `Around` | What a group of entries shares. Set `entries`: 'all', a tuple of them, or the start of their addresses. Set `open_to`, `takes` (what the core of `open_to` reads), `answers`, `adds` (a Shows whose facts are put on every answer, or a tuple with a Shows on `command` for the line each of them prints, where {method}, {path}, {address} with its query, {pattern} with its blanks open and {status} name the call), `on`, `unplayed` and `frame` (a layout with Inside()). For a call it also sets `under` (what stands before each address, such as '/api', or '' for nothing), `body` (a Body), `again` (which value counts when a name of the query or an option is given twice: 'first', 'last' or a Result), `other_method` (the Shows for an address asked with a method it does not have, or 'anything else' when that entry answers. {methods} is the methods it has, by letter, and {methods_and_head} counts HEAD where there is a GET) and `origins` (an Origins). For a command it also sets `options` (an Options). The answers of `other_method` and of the `asks` of an Origins say every header themselves. What an entry says itself wins. |  |
| `Body` | How the body of a call is read, before any value is taken from it. An Around says it once in `body`, and an entry with another reading says its own. It is read after the caller is let in. | `missing`: the Result when there is no body, or 'empty' when that counts as an object with nothing in it<br>`unreadable`: the Result when the body is no JSON object<br>`after`: the Result when more text follows the object, or 'ignored'<br>`capitals`: 'same' when `Title` is read as `title`, or 'other' when it is another name<br>`longest`: the most bytes, or 'no limit'<br>`too_large`: the Result when it is longer |
| `Options` | How the options of a command line are read. An Around on `command` says it once in `options`, and an entry with another reading says its own. | `unknown`: the Result of an option nobody knows, 'ignored', or 'anything else' when the entry of that address answers<br>`equals`: 'read' when `--name=value` is the same as `--name value`, else the Result, or 'anything else' |
| `Origins` | What a page of another site gets when it calls the app. First the sites that are let in: 'any', a tuple of addresses, or a Setting that lists them with commas. An Around says it in `origins`, and says 'not looked at' when the app answers each caller the same. | `allowed`: the Shows that is put on each answer to a site that is let in. {origin} is its address<br>`other`: the same for any other site. With a `status` it is the whole answer<br>`asks`: the whole answer when the browser of a site that is let in asks first which methods it may use, with OPTIONS. {method} is the one it asks for<br>`asks_other`: the same for any other site |
| `Window` | The app's own window at start. A Screen says it in `opens_as`. | `first`: its size inside the frame, such as '900 x 640'<br>`least`: the smallest one<br>`place`: where it opens: 'middle', or left and top<br>`title`: the page's title<br>`most`: 'work area' or a size<br>`closes`: what closing does<br>`remembers`: 'size', 'place' or both. The computer keeps it for the next start, and `first` and `place` then count only the first time<br>`again`: what a second start of the app does: 'front', which shows the window that is open as it stands and runs nothing, or 'new window' |

## What an act does

| Word | What it says | What it takes |
|---|---|---|
| `Runs` | Runs a core with its inputs. A core that started runs to its end when the person goes to another page. When the app itself closes it stops there, and the moves already done stay. `overlap` says which counts when one is still running. | `overlap`: 'newest' forgets the end of the first. 'first' ignores the second. 'both, as asked' runs them one after the other. 'both, as answered' runs them side by side. A core that writes starts only when the one before has ended, so with 'newest' each one still runs. 'newest' on a Loads also drops a read asked for before a save<br>`keeps`: shortest time the waiting state stays<br>`over`: times already waited<br>`with_`: inputs |
| `Loads` | Runs that start when the entry opens. `load.result.name` is a list or a value its last end brought. | `overlap`: 'newest' forgets the end of the first. 'first' ignores the second. 'both, as asked' runs them one after the other. 'both, as answered' runs them side by side. A core that writes starts only when the one before has ended, so with 'newest' each one still runs. 'newest' on a Loads also drops a read asked for before a save<br>`keeps`: shortest time the waiting state stays<br>`over`: times already waited<br>`with_`: inputs<br>`per`: one for each item of a list, by this field. It starts when the item is drawn<br>`again`: when it is loaded once more: 'returns', 'online', a time, or a Core whose end makes it old. A tuple when there are several. An act that names the Loads in `does` or `on` also loads it once more. |
| `Sets` | Gives a held value or a field another value, or a rule of the event's facts. | `to`: the value, or a rule, which gets the values it names from the page and the event, or a field of the Result an `on` answers, such as Moved.game. Left out, a yes or no turns over and any other value becomes what the event brings. On a part of a row, a value kept per row is that row's<br>`back`: the time after which the value goes back to what it was |
| `Goes` | Goes to an entry, with each blank of its address filled in `with_`, or to a Place outside the app, with its `path` and `query`. A page written further down in the book is named by its address, as in Goes('/history'), so two pages can lead to each other. | `with_`: {blank: field}<br>`history`: 'add' (when left out), 'replace' or 'clear'<br>`in_`: 'here', 'new tab', 'new window' or 'another app'<br>`back_to`: 'here', to come back with what was held<br>`part`: the part the address points to, opened and scrolled to<br>`opener`: the new tab can reach this one<br>`referrer`: the new tab learns where it came from<br>`path`: of an address outside the app: what follows the first part<br>`query`: {name: value} of an address outside the app<br>`base`: the first part of the app's own address, a Setting, when the link is opened outside the app: in a mail, or by a company that sends the person back |
| `Clears` | Given a core, forgets its last end, so each part shown for that end goes away. The field values it brought stay on the page. Given a held value, puts it back to its `starts`. |  |
| `Focus` | Puts the focus on a part. | `select`: in a text box: 'all', 'start', 'end' or 'as it was'<br>`when`: only when the focus is still there |
| `Scroll` | Scrolls to a part. | `to`: 'top', 'middle' or 'nearest'<br>`smooth`: moves there little by little. Left out, it jumps |
| `Restart` | Starts or starts over a timer named by its Act. |  |
| `Emit` | Shows or does a fact of the surface once: a sound, a shake, a line out. It stands in an Act, or in a core that yields it before its end. In a call or a line that stays open, `stream` gives the name of the piece and what it holds. |  |

## Layout

| Word | What it says | What it takes |
|---|---|---|
| `Column` | One under the other. | `otherwise`: what stands there when the condition is false<br>`empty`: what stands there when the list is there and has no item. A list that nothing has brought yet is not there<br>`least`: smallest width of an item<br>`share`: how the room is divided<br>`shut_by`: events that close it |
| `Row` | Side by side. |  |
| `Grid` | As many columns as fit. |  |
| `When` | Stands there only when the condition holds. |  |
| `Each` | One for each item of a list. |  |
| `Pages` | One part of a list at a time. | `most`: how many rows show at a time, after sorting. It limits no read. When the move takes `after`, asking past the loaded rows runs the Loads after the last one and adds what comes. `by='numbers'` is then refused<br>`by`: how the next ones come: 'numbers', 'older and newer', 'a button' or 'at the end', when the last one comes into view |
| `ByKind` | One part per kind of a stored definition. |  |
| `Over` | Lies over the page: a dialog, a menu. While it is open, nothing behind it can be used. |  |
| `Inside` | Where the entry's own layout goes in a frame. |  |
| `Space` | Takes the room left over in a Row or a Column, which pushes what follows to the edge. |  |

Every word of the layout takes what `Column` takes, and what any part takes.

## Parts of a page

| Word | What it says | What it takes |
|---|---|---|
| `Heading` | A title. |  |
| `Text` | Words or a field. |  |
| `Paragraph` | Running words, in blocks. |  |
| `Badge` | A field as a small mark. |  |
| `Picture` | A picture: a file of the book, or a field that holds one. |  |
| `Icon` | A small picture from a file of the book, by name. |  |
| `Button` | A control that is pressed. |  |
| `Link` | A control that leads somewhere. It can be opened in a new tab. |  |
| `TextBox` | One line of text. |  |
| `TextArea` | Many lines. |  |
| `Check` | On or off. |  |
| `Pick` | One or many of some options. |  |
| `Slider` | A number set by dragging or with the arrow keys. | `least`: the lowest number<br>`most`: the highest<br>`step`: how far one key press goes |
| `FileBox` | Chooses a file to send. |  |
| `Alert` | Something is wrong. Announced at once. |  |
| `Status` | Something goes on. Announced when quiet. |  |
| `Note` | Something to know. Not announced. |  |
| `Progress` | How far a running move is. |  |
| `Table` | Rows of a list, with a heading over each column. `columns` is {heading: the part each row shows there}. |  |
| `Line` | A row of a list or a table. |  |
| `Group` | Parts that go together, one under the other. |  |
| `Tip` | Shown while the pointer or focus is on a part. |  |
| `Player` | Sound or video. | `source`: the file or address it plays, when it is not the first argument<br>`controls`: 'shown' or 'hidden'<br>`loads`: 'nothing', 'length' or 'all' before play<br>`speed`: 1 for normal<br>`loop`: starts again at its end<br>`inline`: plays in the page on a phone, not full screen |
| `Editor` | A document being edited. `holds` lists its blocks and marks, `keys` is a rule table from document, selection and key to document and selection. | `holds`: the kinds of block and mark it can hold<br>`keys`: the rule that says what each key does to the document<br>`undo`: what one undo takes back: 'one key', 'one word', or all typed without a stop of a time<br>`pasted`: a rule |
| `Drawn` | A chart, a diagram or a picture made from data. The rule gives each mark as (id, left, top, width, height), in pixels from the top left. | `marks`: the rule<br>`near`: how far a mark may be off |

Any part also takes:

- `role`: what it is for a screen reader.
- `name`: what a screen reader says.
- `says`: what is announced when it appears, and whether it interrupts.
- `id`: a name other programs rely on.
- `text`: the words it shows.
- `look`: the case of the look.
- `width`: a size, a share, or a rule.
- `height`: a size, a share, or a rule.
- `top`: distance from the top of what holds it.
- `left`: distance from the left of what holds it.
- `wraps`: yes, no, or cut with a mark.
- `columns`: a number or a rule from the width.
- `gap`: room between its parts.
- `scrolls`: which way it scrolls inside itself.
- `sticks`: the edge it stays at.
- `layer`: what it covers.
- `holds_focus`: focus cannot leave it.
- `sound`: a file of the book that is played, as in `Emit(page, sound='ring.ogg')`.
- `shakes`: a vibration: 'short', 'long' or 'twice', as in `Emit(page, shakes='short')`.
- `motion`: from, to, how long and the curve.
- `title`: the page's title.
- `icon`: a picture file of the book.
- `preview`: what a link to the page shows elsewhere.
- `crawlers`: what a search engine may read.
- `busy`: a screen reader hears that it is working.
- `current`: the one of its group that is shown now.
- `hint`: words in an empty box.
- `kind`: what a box takes: text, email, password, number, date. For a file box, the types of file it takes, such as 'image/png, image/jpeg'.
- `required`: a screen reader says it is needed.
- `status`: the page's own answer number.
- `scripts`: outside scripts it loads.
- `language`: the language of the words, as a code or a Texts.
- `written`: a rule from the value to its text.
- `starts`: first content.
- `off`: when it cannot be used. It then hears no event, and keeps the focus.
- `drops_focus`: it gives up the focus when it is off.
- `when`: it stands there only when this holds.
- `checks`: a rule run while typing.
- `options`: the values to choose from.
- `many`: more than one can be chosen.
- `goes`: a Goes, which makes it a link.

## Proof

| Word | What it says | What it takes |
|---|---|---|
| `World` | A state a play starts from, and what is then done from it. | `machine`: facts of the machine, each a name and a value with a comma between: 'language fr', 'clock 2026-01-31T09:30:00Z', 'full disk', 'no home folder'<br>`fill`: {the Entry of a command: how many times it is run, by which rule of the number}. The rule gives what the command `takes`. It is the only way data comes into an app that is played<br>`place`: {Place: the answer its stand-in gives, or the name in the `sends` of that Place that it sends back}. None is an answer nobody knows, such as a lost connection<br>`build`: settings of the build that is played<br>`first`: the steps, in order. Each is a tuple of the source, the event and what is given, as in (Studio.title, 'type', 'A boat') |
| `Engine` | What another company's thing does that nobody can write down, such as a model. A new app uses this same engine and version. | `version`: the exact version. Another version is another engine<br>`score`: the file of the book that says how answers are judged: which samples, by whom, on what question<br>`pass_`: the score that passes |

## Surfaces

A surface is where an app meets a person, another program or a machine. An entry and a move each name one. The surface says which events it hears, what it can show and what a move may do there.

### On: page

- **Hears.** `press` (a click, a tap, or Enter or Space on the part. Gives left and top, the point inside the part in pixels); `press twice` (two presses within 0.5 seconds); `press long` (held for `after`); `press other` (the right button); `type` (the text changed); `key` (one key or chord goes down, named in `key`: one character as it is typed, or Enter, Escape, Tab, Space, Backspace, Delete, Insert, Home, End, PageUp, PageDown, Left, Right, Up, Down or F1 to F12, after Control+, Shift+, Alt+ or Meta+ when they are held. Meta is Command on a Mac); `let go` (the key named in `key`, or a press on the part, comes up again); `pause` (no change for `after`); `enter` (the pointer comes over it); `leave` (the pointer goes away); `focus` (the part gets the focus. On `page`: the window comes to the front); `blur` (the part loses it. On `page`: another window comes to the front); `drag` (gives dx, dy, speed while it moves); `drop` (gives dx, dy, speed and what it was dropped on); `wheel` (gives dx, dy); `pinch` (gives scale); `scroll` (gives top, left); `select` (the text selection changed); `choose` (an option or a file was chosen); `opens` (the page is shown); `leaves` (the person goes to another page); `closes` (the tab or window closes); `hides` (the page is no longer in view); `returns` (it is in view again); `resize` (the window changed size); `offline` (the device lost its network); `online` (the network came back); `ready` (the fonts, styles and pictures named in `of` are loaded); `files fail` (the app's own files did not load); `plays` (sound or video started); `pauses` (sound or video stopped before its end); `ends` (sound or video reached its end); `back` (the back button or gesture); `address part` (the part after # in the address changed); `appears` (a part came into view); `disappears` (a part went out of view).
- **Shows.** `role` (what it is for a screen reader); `name` (what a screen reader says); `says` (what is announced when it appears, and whether it interrupts); `id` (a name other programs rely on); `text` (the words it shows); `look` (the case of the look); `width` (a size, a share, or a rule); `height` (a size, a share, or a rule); `top` (distance from the top of what holds it); `left` (distance from the left of what holds it); `wraps` (yes, no, or cut with a mark); `columns` (a number or a rule from the width); `gap` (room between its parts); `scrolls` (which way it scrolls inside itself); `sticks` (the edge it stays at); `layer` (what it covers); `holds focus` (focus cannot leave it); `sound` (a file of the book that is played, as in `Emit(page, sound='ring.ogg')`); `shakes` (a vibration: 'short', 'long' or 'twice', as in `Emit(page, shakes='short')`); `motion` (from, to, how long and the curve); `title` (the page's title); `icon` (a picture file of the book); `preview` (what a link to the page shows elsewhere); `crawlers` (what a search engine may read); `busy` (a screen reader hears that it is working); `current` (the one of its group that is shown now); `hint` (words in an empty box); `kind` (what a box takes: text, email, password, number, date. For a file box, the types of file it takes, such as 'image/png, image/jpeg'); `required` (a screen reader says it is needed); `status` (the page's own answer number); `scripts` (outside scripts it loads); `language` (the language of the words, as a code or a Texts).
- **Moves.** `go` (to an entry or an address: history, in_, back_to); `reload` (the page starts over from its address); `focus` (a part); `scroll` (to a part: to, smooth); `copy` (to the clipboard); `paste` (gives what the clipboard holds); `share` (the device's own sheet); `print` (the device's own print sheet); `pick file` (kinds, many); `pick photo` (the device's own photo picker. Gives the photo or nothing); `ask permission` (gives allowed or refused); `notify` (a notification of the device: `title`, `text`, `goes` for the link a press opens, and `after` for a wait that the device keeps with the app closed); `play` (from, speed); `pause` (stops sound or video where it is); `vibrate` (for how long); `close window` (as its own close button does. Written `Emit(page, close_window=True)`).
- **Cannot.** smell and touch.

### On: call

- **Hears.** `request` (method and path, in the entry's address).
- **Shows.** `status` (the answer's number); `header` (by name); `body` (what the answer holds, by name); `stream` (pieces as they come); `cookie` ({name: {value, lasts, scripts, sites}}. `lasts` is a time, or 'browser closes'. `scripts` is True when code in the page may read it. `sites` is 'own' when only pages of this app send it, 'links' when a link from elsewhere sends it too, or 'any'. An empty value with `lasts` '0 seconds' takes it away); `redirect` (the address the caller is sent to); `cached` (for how long and by whom); `range` (part of a file); `trusts` (whose certificates: 'machine' or 'bundled').
- **Moves.** `send` (takes method, path, header, query, body, cookie. Gives status, header, body); `send stream` (the answer comes in pieces); `forward` (keeps and drops name headers).
- **A place there says.** `product` (whose thing it is: a company's product by name, or the app of the workspace that answers).

### On: command

- **Hears.** `run` (the words typed, in the entry's address); `input` (all of standard input, or with `name=` one name of the JSON object it holds); `signal` (interrupt, terminate, hang up or a resize, in `key`).
- **Shows.** `out` (a line of standard output); `err` (a line of standard error. Each program has one, also a server or a worker); `exit` (the exit number, 0 when left out. A job inside a running server has none); `asks` (a question on the terminal); `colour` (when the output has colour); `progress` (a line written over itself while work goes on).
- **Moves.** `run` (takes arguments, input, environment, folder. Gives out, err, exit); `start` (the same, and goes on running); `signal` (sends a signal to a started program, named in `key`); `wait` (gives exit); `read` (the lines so far); `write` (to its input); `replace` (becomes that program).

### On: file

- **Hears.** `changes` (content, a new file or a removed one, below the path).
- **Shows.** `content` (what the file holds); `kind` (file, folder or link); `leads to` (where a link goes); `mode` (who may read, write and run it); `owner` (the user and group it belongs to); `modified` (when it last changed); `type` (the kind it is handed out as, such as 'image/jpeg'); `cached` (how long a reader may keep a copy); `encoding` (how letters become bytes. 'utf-8' when left out); `line end` ('lf' or 'crlf'. 'lf' when left out).
- **Moves.** `read` (gives content. Answers `nothing` when no file is there); `write` (whole: a reader never sees half); `append` (adds at the end); `delete` (empty folders above it: kept or removed); `move` (gives it another path, in one step a reader never sees half of); `list` (in which order); `link` (makes a link to another path); `set` (mode, owner or time); `lock` (nobody else holds the file until it is let go); `lend` (gives an address that opens the file, for the time in `lasts`).

### On: store

- **Hears.** `adds` (a row, in the same write); `changes` (a row, in the same write); `deletes` (a row, in the same write).
- **Shows.** `rows` (the rows that stand there).
- **Moves.** `read` (which rows, in which order, how many); `add` (answers `taken` when a unique value is there already); `change` (which rows, only if. Answers `nothing` when no row fits); `delete` (which rows. Answers `nothing` when no row fits); `add or change` (a new row, or the one with the same key changed); `lend` (gives an address that opens the one it names, for the time in `lasts`).
- **A place there says.** `keeps` (how long a message or a row stays); `type` (the kind a lent one is handed out as, such as 'image/jpeg'); `cached` (how long a reader may keep a copy of a lent one).

### On: line

- **Hears.** `opens` (the other side is connected); `message` (one message, by kind); `closes` (with its reason); `silent` (nothing for `after`); `slow` (the other side does not keep up, in `at`).
- **Shows.** `message` (one message out, by kind); `close` (with its reason); `beat` (a sign of life, every); `settles` (what becomes of a message a queue gave: 'taken', 'again' or 'set aside').
- **Moves.** `open` (connects to the other side); `send` (one message); `close` (ends the connection, with a reason); `again` (open once more, from the last message seen).
- **A place there says.** `keeps` (how long a message or a row stays); `hides` (how long a message given out is hidden before it is given again); `tries` (how many times it is given); `then` (the Place it goes to after the last try); `to` ('one' reader of each message, or 'all' of them. Left out, one); `order` ('as sent', 'as sent for one key' or 'none').

### On: other screen

- **Hears.** `appears` (a window or a part); `goes` (a window or a part is no longer there).
- **Moves.** `see` (gives a picture); `find` (a part by role, name or picture. Gives place, text, hidden); `press` (at a part or a point); `point` (put the pointer there and press nothing); `drag` (press, move along `path`, let go); `wheel` (turns the wheel over a point); `type` (letters, one after the other at `pace`); `key` (one key or chord); `raise` (bring a window to the front); `start app` (starts the program); `stop app` (ends the program).

### On: clock

- **Hears.** `frame` (before each picture is drawn. Gives ms, the time since the last one); `every` (`every`, a time or a rate such as '60 per second'. Gives ms, the time between two of them); `at` (`at` in `zone`. Its message is the moment the start was due, also when the app starts it late).
- **Shows.** `says` (what a scheduler lists for it).

### On: cloud

- **Moves.** `stand` (make it, or change it, until it has the facts its place names); `remove` (takes it away, with what `on_remove` says); `look` (gives its facts).
- **A place there says.** `product` (whose thing it is: a company's product by name, or the app of the workspace that answers); `keeps` (how long a message or a row stays); `hides` (how long a message given out is hidden before it is given again); `tries` (how many times it is given); `then` (the Place it goes to after the last try); `to` ('one' reader of each message, or 'all' of them. Left out, one); `order` ('as sent', 'as sent for one key' or 'none'); `name` (its name there); `region` (where in the world it stands); `key` (the fields that name one row); `grows` ('with use', or from and to how many); `on_remove` ('kept' or 'removed with it'); `allows` ({who: what they may do}); `runs` (the Entry or the program it starts); `with` ({name: value} it hands the program); `size` (how large one copy is); `copies` (how many run at once); `opens` (the address people reach it at); `secret` (a value kept by its name only); `each` (a schedule); `version` (the version of the product it is).

### On: library

- **Hears.** `called` (the name and inputs, in the entry's address).
- **Shows.** `returns` (the value given back); `raises` (the words of the error); `error` (the name of the error a caller catches); `changes` (an input it changes); `yields` (values one by one); `calls back` (a function of the caller it calls, and with what); `warns` (a warning the caller sees).
- **Moves.** `call` (a function of another library).

### On: host

- **Hears.** `loads` (the host starts the plugin); `unloads` (the host lets the plugin go); `hook` (the host's own event, named in `key`. An entry on the host writes the function it gives and its inputs as the address, as in `onTurnStarts(unit, left)`).
- **Shows.** `changes` (what the host's event becomes); `stops` (the host goes no further).
- **Moves.** `call` (a function of the host).

### On: machine

- **Hears.** `starts` (the app starts); `stops` (the app is told to stop); `sleeps` (the machine goes to sleep); `wakes` (the machine is awake again).
- **Shows.** `listens` (the address and port, or the socket file).
- **Moves.** `secret read` (gives a secret from the machine's own keeper); `secret write` (puts a secret in the machine's own keeper); `open with` (another program); `container start` (image, ports, volumes, environment); `container stop` (stops a container, gently then by force); `remote run` (host and command); `update` (fetch, check, put in place, restart, or put back).
