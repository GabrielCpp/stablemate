import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from ostler.book.cli import main
from ostler.servicebook.stack import Part

MODULE = "services.acme.shop"
HEAD = "<!doctype html><meta charset=utf-8><link rel=icon href='data:,'><title></title>"
LOGO = "<svg xmlns='http://www.w3.org/2000/svg' width='80' height='40'></svg>"
NOWHERE = '''class Nowhere(Screen):
    """No page."""
    address = "anything else"; open_to = "everyone"
    layout = Column(Heading("Nothing here"))
'''
HOME = '''class Home(Screen):
    """The first page."""
    address = "/"; open_to = "everyone"
    layout = Column(Heading("Home"))
'''
LINKED = '''from .about import About
class Home(Screen):
    """The first page."""
    address = "/"; open_to = "everyone"
    layout = Column(Heading("Home"), Link("About", goes=Goes(About)))
'''
ABOUT = '''class About(Screen):
    """Who we are."""
    address = "/about"; open_to = "everyone"
    layout = Column(Heading("About us"))
'''
ASKS = '''class Home(Screen):
    """The first page."""
    address = "/"; open_to = "everyone"
    asked = Held(bool, starts=False, until="page closes")
    gone = Held(bool, starts=False, until="page closes")
    remove = Button("Delete")
    sure = Button("Delete")
    layout = Column(
        Heading("Home"), When(asked, Over("Delete it for good?", sure)), remove, When(gone, "It is gone."))
    acts = (Act(remove, "press", does=Sets(asked, to=True)), Act(sure, "press", does=(Sets(asked, to=False), Sets(gone, to=True))))
'''
BODY = "<h1>Home</h1><button onclick='{opens}'>Delete</button><p id=g hidden>It is gone.</p>"
NATIVE = BODY.format(opens="d.showModal()") + "<dialog id=d><p>{words}</p><button onclick='d.close();g.hidden=false'>Delete</button></dialog>"
BARE = BODY.format(opens="d.hidden=false") + "<div id=d hidden><p>{words}</p><button onclick='d.hidden=true;g.hidden=false'>Delete</button></div>"
SURE = "Delete it for good?"


@pytest.fixture
def serve():
    up = []

    def start(pages):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def do_GET(self):
                self.send_response(200 if self.path in pages else 404)
                self.send_header("Content-Type", "image/svg+xml" if self.path.endswith(".svg") else "text/html; charset=utf-8")
                self.end_headers()
                said = pages.get(self.path, "<h1>Nothing here</h1>")
                self.wfile.write((said if self.path.endswith(".svg") else HEAD + said).encode())

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        up.append(server)
        return f"http://127.0.0.1:{server.server_port}"

    yield start
    for server in up:
        server.shutdown()
        server.server_close()


@pytest.fixture
def ask(tmp_path, serve, monkeypatch, capsys):
    """Writes a book of small pages and gives one verb of it beside an app that serves `pages`."""
    book = tmp_path / "services" / "acme" / "shop"

    def run(verb, entries, pages, **others):
        (book / "entries").mkdir(parents=True, exist_ok=True)
        named = {re.findall(r"class (\w+)", one)[0]: one for one in (*entries, NOWHERE)}
        for name, one in named.items():
            (book / "entries" / f"{name.lower()}.py").write_text("from ostler.words import *\n" + one)
        listed = "".join(f"from .entries.{name.lower()} import {name}\n" for name in named)
        (book / "service.py").write_text(
            f'from ostler.words import *\n{listed}class Shop(Service):\n    """Shows pages."""\n    entries = ({", ".join(named)},)\n')
        at = {"web": serve(pages), **others}
        parts = {name: Part(name, "", "", address=name, serves=(MODULE,) if name == "web" else ()) for name in at}
        stack = SimpleNamespace(
            file="stack.yml", parts=parts, settings=lambda _: {}, at=at.get, addresses=lambda: at, answering=list,
            up=lambda: None, down=lambda: None)
        monkeypatch.setattr("ostler.book.cli.book_root", lambda _: str(tmp_path))
        monkeypatch.setattr("ostler.layered.commands.open_v1_stack", lambda *_, **__: stack)
        code = main([verb, MODULE])
        return code, capsys.readouterr().out

    return run


@pytest.fixture
def look(tmp_path):
    return tmp_path / "services" / "acme" / "shop" / "look"


@pytest.mark.parametrize("page", [NATIVE, BARE])
def test_what_lies_over_a_page_is_read_and_used(ask, look, page):
    code, said = ask("look", [ASKS], {"/": page.format(words=SURE)})

    assert (code, "not judged" in said) == (0, False), said
    kept = [file.read_text() for file in (look / "Home").glob("*.values")]
    assert [sum(words in one for one in kept) for words in (SURE, "It is gone.")] == [1, 1]


@pytest.mark.parametrize("page", [NATIVE, BARE])
def test_other_words_in_a_dialog_are_found(ask, page):
    code, said = ask("run", [ASKS], {"/": page.format(words="Sure?")})

    assert code == 1
    assert "Delete it for good?" in said and "Sure?" in said


def test_a_part_no_play_can_read_is_named(ask):
    source = HOME.replace('Heading("Home"))', 'Heading("Home"), Pages(by="numbers"))')
    code, said = ask("look", [source], {"/": "<h1>Home</h1>"})

    assert code == 3
    assert "not judged  Home: a page that shows Pages" in said


def test_a_picture_opened_where_a_page_should_be_is_a_mismatch(ask):
    code, said = ask("run", [HOME.replace('"/"', '"/logo.svg"')], {"/logo.svg": LOGO})

    assert code == 1
    assert "Home" in said and "/logo.svg shows no page" in said


def test_a_linked_page_is_kept_under_its_own_name_only(ask, look):
    ask("look", [ABOUT, LINKED], {"/": "<h1>Home</h1><a href=/about>About</a>", "/about": "<h1>About us</h1>"})

    kept = [str(file.relative_to(look)) for file in look.rglob("*.values") if "About us" in file.read_text()]
    assert kept == ["About/open.laptop.light.values"]


def test_a_thing_that_turns_is_measured_at_rest(ask):
    turning = "@keyframes s { to { transform: rotate(360deg) } } div { width: 32px; height: 32px; border: 4px solid; animation: s 1s linear infinite }"
    page = {"/": f"<style>{turning}</style><h1>Home</h1><div></div>"}
    ask("look", [HOME], page)

    assert [ask("look", [HOME], page)[1].splitlines()[-1] for _ in range(3)] == ["Each look is the one the book holds."] * 3


@pytest.mark.parametrize(("style", "says"), [
    ("color: oklch(0.637 0.237 25.331)", "700 #fb2c36"), ("background: rgba(0, 0, 0, .05)", "on #0000000d"),
    ("color: rgb(204, 0, 0)", "700 #cc0000"),
])
def test_a_colour_is_kept_in_one_form(ask, look, style, says):
    ask("look", [HOME], {"/": f"<style>h1 {{ {style} }}</style><h1>Home</h1>"})

    assert says in (look / "Home" / "open.laptop.light.values").read_text()


def test_a_picture_of_another_part_of_the_stack_is_kept(ask, serve):
    api = serve({"/logo.svg": LOGO})
    said = ask("look", [HOME], {"/": f"<style>body {{ background: url({api}/logo.svg) }}</style><h1>Home</h1>"}, api=api)[1]

    assert "new  look/files/logo.svg" in said and "not kept" not in said
