"""The app the `ticket` sample book describes, with a way to break it once. Its page asks its own server for the ticket."""

import http.client
import json
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

PAGE = r"""<!doctype html><meta charset="utf-8"><title></title><body><main id="all"></main><script>
const key = decodeURIComponent(location.pathname.split("/")[2] || ""), broken = BROKEN;
const all = document.getElementById("all");
let state = "waiting", ticket = null, editing = false, typed = "", end = null, saving = false;
const make = (tag, text, more = {}) => Object.assign(document.createElement(tag), {textContent: text}, more);
const say = (role, text) => { const p = make("p", text); p.setAttribute("role", role); return p; };
function draw(focus) {
  all.replaceChildren();
  if (state === "nowhere") return all.append(make("h1", "There is no such page."));
  if (state === "waiting") return broken === "quiet" || all.append(say("status", "Loading " + key));
  if (state === "none") return all.append(say("alert", "There is no ticket " + key + "."));
  if (state === "down") return all.append(say(broken === "silent" ? "none" : "alert", "The tracker cannot be reached."));
  const edit = make("button", broken === "words" ? "Rename" : "Edit title", {onclick: open});
  const label = make("label", "Title "), box = make("input", "", {value: typed, disabled: saving && broken !== "open"});
  label.append(box);
  box.oninput = () => { typed = box.value; if (end) { end = null; draw("box"); } };
  box.onkeydown = (e) => { if (e.key === "Enter") { if (broken !== "twice") e.preventDefault(); save(); } if (e.key === "Escape" && broken !== "escape") { end = null; editing = false; draw("edit"); } };
  all.append(...(editing ? [label] : [make("h1", ticket.title), edit]), make("span", ticket.status));
  if (end === "required") all.append(say("alert", "A title is required."));
  if (saving) all.append(say("status", "Saving"));
  if (end && end.reason) all.append(say("alert", "Title not saved: " + (broken === "reason" ? "error" : end.reason)));
  if (end === "unsure") all.append(make("p", "Saved, but could not be read again."));
  all.append(make("h2", "Comments"));
  const shown = broken === "row" ? ticket.comments.slice(1) : ticket.comments;
  const list = make("ul", "");
  for (const one of shown) { const li = make("li", ""); li.append(make("b", one.author), make("p", one.text)); list.append(li); }
  all.append(shown.length ? list : make("p", "No comments yet."));
  if (focus === "box") box.focus();
  if (focus === "select") { box.focus(); if (broken !== "select") box.select(); }
  if (focus === "edit" && broken !== "focus") edit.focus();
}
function open() { end = null; typed = ticket.title; editing = true; draw("select"); }
async function save() {
  if (saving) return;
  const title = broken === "trim" ? typed.trim() : typed.replace(/^[^\S\ufeff]+|[^\S\ufeff]+$/g, "");
  if (!title && broken !== "blank") { end = "required"; return draw("box"); }
  if (title === ticket.title) { editing = false; return draw("edit"); }
  saving = true; end = null; draw();
  const came = await (await fetch("/api/tickets/" + key, {method: "PUT", body: JSON.stringify({title})})).json();
  saving = false;
  if (came.reason) { end = came; return draw("box"); }
  ticket.title = broken === "stale" ? ticket.title : came.title; end = came.unsure ? "unsure" : null; editing = false; draw("edit");
}
async function start() {
  if (!location.pathname.startsWith("/tickets/")) { state = "nowhere"; return draw(); }
  draw();
  const came = await (await fetch("/api/tickets/" + key)).json();
  state = came.state; ticket = came.ticket; draw();
}
start();
</script>"""


class Server(ThreadingHTTPServer):
    outside = ""
    broken = ""


class Handler(BaseHTTPRequestHandler):
    server: Any

    def log_message(self, format, *args):
        pass

    def ask(self, method, key, body=None) -> tuple[int | None, Any]:
        sends = {"Authorization": "Bearer s3cret", "Content-Type": "application/json"}
        asked = urllib.request.Request(f"{self.server.outside}/outside/TrackerTicket/issue/{key}", body, sends, method=method)
        try:
            with urllib.request.urlopen(asked, timeout=30) as came:
                return came.status, json.loads(came.read() or b"null")
        except urllib.error.HTTPError as refused:
            return refused.code, json.loads(refused.read() or b"null")
        except (OSError, http.client.HTTPException):
            return None, None

    def do_GET(self):
        if not self.path.startswith("/api/"):
            return self.send(PAGE.replace("BROKEN", json.dumps(self.server.broken)), "text/html; charset=utf-8")
        code, told = self.ask("GET", self.path.rpartition("/")[2])
        if code != 200:
            return self.send(json.dumps({"state": "none" if code == 404 else "down"}))
        fields = told["fields"]
        ticket = {"title": fields["summary"], "status": fields["status"]["name"], "comments": [
            {"author": one["author"]["displayName"], "text": one["body"]} for one in fields["comment"]["comments"]]}
        return self.send(json.dumps({"state": "found", "ticket": ticket}))

    def do_PUT(self):
        key = self.path.rpartition("/")[2]
        title = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["title"]
        sent = json.dumps({"fields": {"summary": title}}).encode()
        code, told = (204, {}) if self.server.broken == "unsent" else self.ask("PUT", key, sent)
        if code != 204:
            reason = told["errorMessages"][0] if code else "the tracker did not answer"
            return self.send(json.dumps({"reason": reason}))
        code, told = self.ask("GET", key)
        return self.send(json.dumps({"title": told["fields"]["summary"]} if code == 200 else {"title": title, "unsure": True}))

    def send(self, text, kind="application/json"):
        data = text.encode()
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def started(outside, broken=""):
    server = Server(("127.0.0.1", 0), Handler)
    server.outside, server.broken = outside, broken
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
