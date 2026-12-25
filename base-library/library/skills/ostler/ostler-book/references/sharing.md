# Sharing

What many entries share is said once, and a change to it replays only the entries it can reach differently.

A team checks the sign-in with another company, turns a feature on for some people, and gives every refusal the same shape. A book that repeats this in each entry drifts. A book that plays every entry after each small change costs hours. So a shared part has one place in the book, and the check works out what a change to it must play.

## Another company behind every call

The company is a `Place`, like a database. The book says what the app sends it, each answer seen, and what no answer means. `{token}` comes from the core that starts the move.

`places/auth0.py`

```python
auth0_address = Setting(str, sources=("AUTH0_ADDRESS",), missing=Exact("AUTH0_ADDRESS is not set."))

class Auth0(Place):
    """Knows who a token belongs to."""
    at = At(call, auth0_address, product="Auth0")
    signed_by = "nobody"
    sample = "captures/auth0-userinfo.json"
    person = Keeps(Person.id, "sub")
```

`places/ask_who.py`

```python
class AskWho(Move):
    to = Auth0
    does = "send"
    takes = {"method": "GET", "path": "/userinfo", "header": {"Authorization": "Bearer {token}"}}
    gives = {"body": Auth0.person}
    within = "5 seconds"
    answers = {200: seen("2026-12-24", "captures/auth0-userinfo.json"),
               401: seen("2026-12-24", "captures/auth0-401.txt"),
               None: "refused"}
```

One core decides who the caller is. It has three ends, and only `SignedIn` lets the caller in.

`core/check_sign_in.py`

```python
class SignedIn(Result):
    person = Person.id

class NotSignedIn(Result): pass

class SignInDown(Result): pass

class CheckSignIn(Core):
    """Runs before every entry that is open to SignedIn."""
    results = (SignedIn, NotSignedIn, SignInDown)
    def run(self, token: Session.token):
        if not token:
            return NotSignedIn()
        who = yield AskWho(token=token)
        if who.answer == 401:
            return NotSignedIn()
        if who.refused:
            return SignInDown()
        return SignedIn(person=who.person)
```

`EveryCall` puts that core before all the calls. `open_to = SignedIn` is the whole rule: the one core that can end in `SignedIn` runs first. Its two other ends are answered here, once.

`shared/every_call.py`

```python
@rule((("Bearer abc",), "abc"), (("",), ""), (("Basic abc",), ""))
def bearer(header):
    """The token after the word Bearer, or nothing."""
    return header[7:] if header.startswith("Bearer ") else ""

class EveryCall(Around):
    """What all the calls of this app share."""
    entries = "all"
    on = call
    open_to = SignedIn
    takes = {"token": From("header", name="Authorization", of=Session.token, starts="", check=bearer)}
    under = ""
    body = Body(missing=BadBody, unreadable=BadBody, after=BadBody, capitals="same", longest="no limit")
    other_method = Shows(call, status=405, header={"Allow": Exact("{methods}"), "Content-Type": Exact("application/json")}, body=says("no such method"))
    origins = Origins(("https://notes.example.com",),
                      allowed=Shows(call, header={"Access-Control-Allow-Origin": Exact("{origin}")}),
                      other=Shows(call),
                      asks=Shows(call, status=204, header={"Access-Control-Allow-Origin": Exact("{origin}"), "Access-Control-Allow-Methods": Exact("{method}")}),
                      asks_other=Shows(call, status=403))
    adds = Shows(call, header={"Cache-Control": Exact("no-store"), "Content-Type": Exact("application/json")})
    answers = {
        BadBody: Shows(call, status=400, body=says("send one JSON object")),
        NotSignedIn: Shows(call, status=401, body=says("sign in first")),
        SignInDown: Shows(call, status=503, body=says("try again later")),
        StoreDown: Shows(call, status=503, body=says("try again later")),
    }
```

The lines from `under` to `origins` say how each call is read, and what a page of another site gets. No entry repeats them, and each is easy to miss, because a framework answers it and no line of the app shows it. Read them from what the running app does. [Reading](reading.md#rules-for-what-every-entry-shares) has the rule of each.

`StoreDown` is not an end of the sign-in. Any core may end in it, and each call then gives the same answer. An entry that needs another answer writes its own, and its own wins.

## A behaviour turned on and off

A flag is a value read from outside, so it is a `Place` and a `Move`. The move lists the two answers, and `None: "off"` says the flag counts as off when its service is silent.

`places/flags.py`

```python
class Flags(Place):
    """The switches the team turns without a release."""
    at = At(library, "launchdarkly-server-sdk")
    signed_by = "nobody"
    sample = "captures/flags.json"
```

`places/archive_flag.py`

```python
class ArchiveFlag(Move):
    to = Flags
    does = "call"
    takes = {"key": "archive-notes", "person": Person.id, "otherwise": False}
    within = "1 second"
    answers = {"on": seen("2026-12-24", "captures/flags.json"),
               "off": seen("2026-12-24", "captures/flags.json"),
               None: "off"}
```

The core reads the flag and takes one of two ways. Both ways are in the book, so both are built and played.

`core/remove_note.py`

```python
class Archived(Result): pass

class Erased(Result): pass

class RemoveNote(Core):
    """Archives the note when the flag is on, and erases it when it is off."""
    results = (Archived, Erased, NoNote, StoreDown)
    def run(self, id: Note.id, person: Person.id):
        flag = yield ArchiveFlag(person=person)
        if flag.answer == "on":
            done = yield ArchiveRow(id=id, owner=person, archived=True)
        else:
            done = yield EraseRow(id=id, owner=person)
        if done.refused:
            return StoreDown()
        if done.answer == "nothing":
            return NoNote()
        return Archived() if flag.answer == "on" else Erased()
```

The entry answers each end. `Archived` gives 200 with a body, and `Erased` gives 204 with none.

`entries/delete_note.py`

```python
class DeleteNote(Entry):
    on = call; address = "DELETE /notes/{id}"
    takes = by_id
    runs = RemoveNote
    answers = {Archived: Shows(call, status=200, body={"archived": True}),
               Erased: Shows(call, status=204),
               NoNote: no_note}
```

Taking the flag away later is a change to the book: the move goes, one of the two ways goes, and one end goes.

`ostler book explain MODULE PostNote` prints both ways, because a caller meets both:

```text
POST /notes  ->  GET /notes/{id}
    by Note.id from Created: Found, Note.title as sent; another person gets NoNote
POST /notes  ->  DELETE /notes/{id}, with Flags on
    by Note.id from Created: Archived; then GET /notes/{id} gives NoNote; another person gets NoNote
POST /notes  ->  DELETE /notes/{id}, with Flags off
    by Note.id from Created: Erased; then GET /notes/{id} gives NoNote; another person gets NoNote
POST /notes  ->  notes add PERSON TITLE
    Created; then GET /notes/{id} gives Found; another person gets Created
notes add PERSON TITLE  ->  GET /notes/{id}
    by Note.id from Created: Found, Note.title as sent; another person gets NoNote
notes add PERSON TITLE  ->  POST /notes
    Created; then GET /notes/{id} gives Found; another person gets Created
notes add PERSON TITLE  ->  DELETE /notes/{id}, with Flags on
    by Note.id from Created: Archived; then GET /notes/{id} gives NoNote; another person gets NoNote
notes add PERSON TITLE  ->  DELETE /notes/{id}, with Flags off
    by Note.id from Created: Erased; then GET /notes/{id} gives NoNote; another person gets NoNote
```

## A link to another company

A person who signs in leaves the app, does something on the company's own page, and is sent back. The book holds both links. It says who the link goes to, the path there, each value it carries, and what comes back.

`places/sign_in_company.py`

```python
company_address = Setting(str, sources=("SIGN_IN_ADDRESS",), missing=Exact("SIGN_IN_ADDRESS is not set."))

client_secret = Setting(str, sources=("SIGN_IN_SECRET",), secret=True, missing=Exact("SIGN_IN_SECRET is not set."))

class SignInCompany(Place):
    """Auth0. It asks for the password, so the app never sees one. Dev, staging and prod each have their own."""
    at = At(call, company_address, product="Auth0")
    sends = {"signed in": ("/signed-in", seen("2026-12-24", "captures/signed-in.txt")),
             "gave up": ("/signed-in", seen("2026-12-24", "captures/gave-up.txt"))}
    signed_by = Signed(client_secret, whose="the app", body="client_secret")
    sample = "captures/token.json"
    person = Keeps(Person.id, "sub")
```

The company is a `Place`, and its address is a `Setting`. A developer's copy, staging and production each have their own address and their own client id, and the book names the two settings without a value. The rest of the link is the same everywhere, so it stands in the book.

`entries/sign_in.py`

```python
class SignIn(Entry):
    """The link behind every Sign in button."""
    on = call; address = "GET /sign-in"; open_to = "everyone"
    runs = StartSignIn
    answers = {SentToCompany: Shows(call, status=303, cookie={"sign-in": {"value": SentToCompany.state, "lasts": "10 minutes", "scripts": False, "sites": "links"}},
        redirect=Leads(SignInCompany, path="/authorize", query={
            "response_type": "code", "scope": "openid", "client_id": client_id,
            "redirect_uri": Leads(ComesBack, base=own_address),
            "state": SentToCompany.state}))}
```

`Leads(ComesBack, base=own_address)` is the address the company sends the person to. It names an entry of this book, so a renamed entry cannot leave the link behind. `sends` lists what the company can send to that address: a person who signed in, and one who gave up. Each has a capture. A play picks one, so both ways back are tried without the real company. `state` goes out and comes back, and the entry compares the two.

`entries/comes_back.py`

```python
class ComesBack(Entry):
    """The company sends the person here, with a code when they signed in and with none when they gave up."""
    on = call; address = "GET /signed-in"; open_to = "everyone"
    takes = {"code": From("query", of=SignInTry.code, starts=""),
             "state": From("query", of=SignInTry.state, starts=""),
             "sent": From("cookie", name="sign-in", of=SignInTry.state, starts="")}
    runs = FinishSignIn
    answers = {SignedIn: Shows(call, status=303, cookie={"session": {"value": SignedIn.id, "lasts": "30 days", "scripts": False, "sites": "links"}}, redirect=Exact("/")),
               NotSignedIn: Shows(call, status=303, redirect=Exact("/?sign-in=failed")),
               TryLater: Shows(call, status=503, body=Exact("Try again later."))}
```

## What a change plays again

`ostler book affected MODULE --app ROOT --story ID` compares the book before and after a story, and follows what each entry rests on. A change that every entry meets in the same way needs one entry to prove it, because the shared part is one part. That holds because an entry says all that is its own: an entry that overrides the shared answer rests on its own line.

A flag that counts as on when its service is silent plays the one call that reads it:

```text
services.acme.notes: partial
- DeleteNote: the book: ArchiveFlag changed, used by RemoveNote
```

A new status for `SignInDown` changes every call in the same way, so one stands for all:

```text
services.acme.notes: partial
- GetNote: the book: EveryCall changed
```

A changed sentence of explanation plays nothing:

```text
services.acme.notes: none
```

What one entry cannot prove is that the new app shares the part at all. The first play of a new app is therefore the whole book. Later changes play what `affected` names.

## When the code changes and the book does not

A developer rewrites the shared code that shapes every refusal, and no line of the book moves. The book cannot see this change, so the play helps. Each play notes which files of the app each entry ran. The list then follows three rules:

1. A changed file that half of the entries or fewer ran plays those entries.
2. A changed file that more than half of them ran plays one entry of each kind, with all its ends. Two entries are of one kind when they have the same surface, the same door and the same shared answers.
3. A changed file that no entry ran, such as a library or a setting, plays the whole book. So does a release, and so does handing the book to someone who will rebuild the app. Nothing plays on a calendar. Each green mark carries the date its call was last played, so a reader sees how old it is.

Here the shared file changed, and then the file of one call:

```text
play AddByCommand: never played
  play OtherWords: never played
  play GetNote: app/refusals changed, stands for 3 of its kind
  play AnythingElse: app/refusals changed, stands for 1 of its kind
  4 of 6 entries
```

```text
play AddByCommand: never played
  play OtherWords: never played
  play DeleteNote: app/remove_note changed
  3 of 6 entries
```

The notes stay with the result of the play. The book itself still names no file of the app. One break can pass rule 2: one that shows only with the values of a single entry. The play before the release meets it.
