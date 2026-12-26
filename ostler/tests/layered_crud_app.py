"""The app the `crud` sample book describes, with a way to break it once."""

import json
import uuid
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from operator import itemgetter

from ostler.layered.play.calling import Came

BAD_TITLE = "title must be 1 to 80 characters"
LOST = (404, {"error": "no such note"}, {})
NOWHERE = (404, {"error": "no such address"}, {})
DOWN = (503, {"error": "try again later"}, {})
NO_OBJECT = (400, {"error": "send one JSON object"}, {})
TOO_MUCH = (413, {"error": "send 100 kB at most"}, {})
LONGEST = 100_000


def read(body):
    """The object a body holds, or None when it holds none or anything beside it."""
    try:
        came = json.loads(body or b"")
    except ValueError:
        return None
    return came if isinstance(came, dict) else None


class CrudApp:
    def __init__(self, broken=""):
        self.rows, self.broken, self.gone = {}, broken, False

    def cut(self):
        self.gone = True
        return True

    def restore(self):
        self.gone = False

    def now(self):
        return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:23] + "Z"

    def add(self, title):
        note = {"id": str(uuid.uuid4()), "title": title, "changed_at": self.now()}
        self.rows[note["id"]] = note
        return note

    def title(self, given):
        if not isinstance(given, str):
            return None
        given = given if self.broken == "spaces" else given.strip()
        return given if 1 <= len(given) <= (81 if self.broken == "limit" else 80) else None

    def call(self, method, path, headers, body):
        parts = path.strip("/").split("/")
        if self.broken == "method" and method == "PATCH":
            return Came(405)
        doing = {("GET", 1): self.every, ("POST", 1): self.post, ("GET", 2): self.one, ("PUT", 2): self.put,
                 ("DELETE", 2): self.delete}.get((method, len(parts)))
        if parts[0] != "notes" or doing is None:
            code, told, beside = NOWHERE
        else:
            code, told, beside = self.answered(doing, parts[1:], body if method in ("POST", "PUT") else None)
        typed = {} if told is None else {"Content-Type": "text/plain" if self.broken == "type" else "application/json"}
        if self.broken == "origin" and "Origin" in headers:
            typed["Access-Control-Allow-Origin"] = "*"
        return Came(code, "" if told is None else json.dumps(told), headers={**typed, **beside})

    def answered(self, doing, rest, body):
        if body is None:
            return doing(*rest)
        if len(body) > LONGEST + (self.broken == "large"):
            return TOO_MUCH
        sent = {} if self.broken == "empty" and not body else read(body.removesuffix(b" more") if self.broken == "after" else body)
        if sent is None:
            return NO_OBJECT
        return doing(*rest, {name.lower(): value for name, value in sent.items()} if self.broken == "capitals" else sent)

    def every(self):
        if self.gone:
            return DOWN
        rows = sorted(self.rows.values(), key=itemgetter("id"))
        rows.sort(key=itemgetter("changed_at"), reverse=self.broken != "order")
        return 200, {"notes": rows[:50]}, {}

    def post(self, sent):
        title = self.title(sent.get("title"))
        if title is None:
            return 400, {"error": BAD_TITLE}, {}
        if self.gone:
            return DOWN
        note = self.add(title)
        return 201, note, {"Location": f"/notes/{note['id']}"}

    def one(self, key):
        if self.gone:
            return DOWN
        note = self.rows.get(key)
        if note is None:
            return LOST
        if self.broken in ("retitles", "untitled"):
            return 200, {name: "Another" if name == "title" else value for name, value in note.items()
                         if name != "title" or self.broken == "retitles"}, {}
        return 200, {**note, "extra": 1} if self.broken == "extra" else note, {}

    def put(self, key, sent):
        title = self.title(sent.get("title"))
        if title is None:
            return 400, {"error": BAD_TITLE}, {}
        if self.gone:
            return DOWN
        if key not in self.rows:
            return LOST
        shown = {**self.rows[key], "title": title, "changed_at": self.now()}
        if self.broken != "forgets":
            self.rows[key] = shown
        return 200, shown, {}

    def delete(self, key):
        if self.gone:
            return DOWN
        if key not in self.rows:
            return LOST
        if self.broken != "keeps":
            del self.rows[key]
        return 204, None, {}

    def printed(self) -> tuple[str, str] | None:
        return None

    def command(self, words, text="", settings=None):
        if words[:2] != ["notes", "add"] or len(words) > 3:
            return Came(2, "", "usage: notes add TITLE\n")
        title = self.title(words[2] if len(words) == 3 else "")
        if title is None:
            return Came(2, "", f"{BAD_TITLE}\n")
        return Came(1, "", "try again later\n") if self.gone else Came(0, f"{self.add(title)['id']}\n")


def served(app):
    """The app on a port of this machine, the way a stack runs it."""

    class Handler(BaseHTTPRequestHandler):
        def answer(self):
            sent = self.rfile.read(int(self.headers.get("content-length") or 0))
            came = app.call(self.command, self.path, dict(self.headers), sent)
            self.send_response(came.code)
            for name, value in {**came.headers, "Content-Length": str(len(came.out.encode()))}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(came.out.encode())

        def log_message(self, format, *args):
            return None

        do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = answer

    return ThreadingHTTPServer(("127.0.0.1", 0), Handler)
