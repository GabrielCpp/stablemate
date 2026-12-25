"""The app the `notes` sample book describes, with a way to break it once."""

import base64
import http.client
import json
import urllib.error
import urllib.request
import uuid

from layered_crud_app import read
from ostler.layered.play.calling import Came

BAD_TITLE = "title must be 1 to 80 characters"
DOWN = (503, {"error": "try again later"})
NOBODY = (401, {"error": "sign in first"})
LOST = (404, {"error": "no such note"})
NOWHERE = (404, {"error": "no such address"})
NO_OBJECT = (400, {"error": "send one JSON object"})
SITE = "https://notes.example.com"


class NotesApp:
    def __init__(self, outside, broken=""):
        self.outside, self.broken, self.rows, self.gone = outside, broken, {}, False

    def cut(self):
        self.gone = True
        return True

    def restore(self):
        self.gone = False

    def who(self, token):
        """The person a token belongs to, or the refusal."""
        if self.broken == "trusts":
            return "auth0|6581f0c2a9", None
        sends = {"Authorization": f"{'Token' if self.broken == 'scheme' else 'Bearer'} {token}"}
        if self.broken == "tells":
            sends["X-Notes"] = "1"
        asked = urllib.request.Request(f"{self.outside}/outside/Auth0/userinfo", headers=sends)
        try:
            if self.broken == "twice":
                urllib.request.urlopen(asked, timeout=5).close()
            with urllib.request.urlopen(asked, timeout=5) as came:
                return json.load(came)["sub"], None
        except urllib.error.HTTPError as refused:
            return None, NOBODY if refused.code == 401 else DOWN
        except (OSError, http.client.HTTPException):
            return None, NOBODY if self.broken == "breaks" else DOWN

    def archives(self, person):
        whom = base64.urlsafe_b64encode(json.dumps({"kind": "user", "key": person}).encode()).decode()
        with urllib.request.urlopen(f"{self.outside}/sdk/evalx/dev/contexts/{whom}", timeout=5) as came:
            return json.load(came)["archive-notes"]["value"] and self.broken != "flag"

    def call(self, method, path, headers, body):
        parts = path.strip("/").split("/")
        origin = headers.get("Origin", "")
        shared = {"Access-Control-Allow-Origin": origin} if origin == SITE and self.broken != "origin" else {}
        if method == "OPTIONS":
            asked = headers["Access-Control-Request-Method"] if self.broken != "asks" else "GET, POST"
            return Came(204, headers={**shared, "Access-Control-Allow-Methods": asked}) if shared else Came(403)
        had = {1: ["POST"], 2: ["DELETE", "GET"]}.get(len(parts), []) if parts[0] == "notes" else []
        if had and method not in had:
            return Came(405, json.dumps({"error": "no such method"}), headers={"Allow": ", ".join(had), "Content-Type": "application/json"})
        doing = {("POST", 1): self.post, ("GET", 2): self.one, ("DELETE", 2): self.delete}.get((method, len(parts)))
        if parts[0] != "notes" or doing is None:
            code, told, *beside = NOWHERE
        else:
            code, told, *beside = self.signed_in(doing, parts[1:], headers, body)
        cached = {} if self.broken == "cached" else {"Cache-Control": "no-store"}
        typed = {} if told is None else {"Content-Type": "application/json"}
        return Came(code, "" if told is None else json.dumps(told), headers={**cached, **typed, **shared, **dict(*beside)})

    def signed_in(self, doing, rest, headers, body):
        given = headers.get("Authorization", "")
        if not given.startswith("Bearer "):
            return NOBODY
        person, refused = self.who(given.removeprefix("Bearer "))
        if refused or doing != self.post:
            return refused or doing(person, *rest)
        sent = read(body)
        return NO_OBJECT if sent is None else doing(person, {name.lower(): value for name, value in sent.items()})

    def add(self, person, title):
        note = {"id": str(uuid.uuid4()), "owner": person, "title": title, "archived": False}
        self.rows[note["id"]] = note
        return note

    def title(self, given):
        given = given.strip() if isinstance(given, str) else ""
        return given if 1 <= len(given) <= 80 else None

    def post(self, person, sent):
        title = self.title(sent.get("title"))
        if title is None:
            return 400, {"error": BAD_TITLE}
        if self.gone:
            return DOWN
        note = self.add(person, title)
        return 201, note, {"Location": f"/notes/{note['id']}"}

    def mine(self, person, key):
        note = self.rows.get(key)
        return note if note and note["owner"] == person and not note["archived"] else None

    def one(self, person, key):
        if self.gone:
            return (500, {"error": "lost the store"}) if self.broken == "store" else DOWN
        return (200, self.mine(person, key)) if self.mine(person, key) else LOST

    def delete(self, person, key):
        archives = self.archives(person)
        if self.gone:
            return DOWN
        note = self.mine(person, key)
        if note is None:
            return LOST
        if archives:
            note["archived"] = self.broken != "keeps"
            return 200, {"archived": True}
        del self.rows[key]
        return 204, None

    def printed(self):
        return None

    def command(self, words, text="", settings=None):
        if words[:2] != ["notes", "add"] or len(words) > 4:
            return Came(2, "", "usage: notes add PERSON TITLE\n")
        title = self.title(words[3] if len(words) == 4 else "")
        if title is None:
            return Came(2, "", f"{BAD_TITLE}\n")
        return Came(1, "", "try again later\n") if self.gone else Came(0, f"{self.add(words[2], title)['id']}\n")
