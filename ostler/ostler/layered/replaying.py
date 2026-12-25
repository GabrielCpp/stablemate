import ast
import copy
from typing import Any, cast

from ostler import words
from ostler.layered import folder
from ostler.layered.endings import finish


def assigned(node: ast.Assign) -> str:
    return cast(ast.Name, node.targets[0]).id


def pieces(path):
    """Each element's text, and for a record, a result or a place, each field's text."""
    out: dict[str, ast.stmt] = {}
    for file in folder.files(path):
        if file.name == "service.py":
            continue
        for node in ast.parse(file.read_text()).body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
                out[node.name] = node
            elif isinstance(node, ast.Assign):
                out[assigned(node)] = node
    for name, node in list(out.items()):
        out.update(field_pieces(name, node))
    return out


def field_pieces(name: str, node: ast.stmt) -> dict[str, ast.stmt]:
    if not (
        isinstance(node, ast.ClassDef)
        and node.bases
        and getattr(node.bases[0], "id", "") in ("Record", "Result", "Place")
    ):
        return {}
    return {f"{name}.{assigned(line)}": line for line in node.body if isinstance(line, ast.Assign)}


def text(node):
    """The meaning of a piece, without its docstring."""
    if isinstance(node, (ast.ClassDef, ast.FunctionDef)) and ast.get_docstring(node):
        node = copy.copy(node)
        node.body = node.body[1:]
    return ast.dump(node)


def uses(node):
    """The names a piece mentions, alone or as name.field."""
    names = {x.id for x in ast.walk(node) if isinstance(x, ast.Name)}
    return names | {
        f"{x.value.id}.{x.attr}"
        for x in ast.walk(node)
        if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name)
    }


def entry_classes(ns: dict[str, Any]) -> list[Any]:
    return [e for e in words.sub_of(ns, words.Entry) if e is not words.Screen]


class Graph:
    """Who uses each piece of the new book, the shared parts included."""

    def __init__(self, ns: dict[str, Any], parts: dict[str, ast.stmt]):
        self.ns = ns
        self.names = {e.__name__: e for e in entry_classes(ns)}
        self.order = {name: i for i, name in enumerate(ns)}
        ordered = dict(sorted(parts.items(), key=lambda x: self.order.get(x[0].split(".")[0], 0)))
        self.parts = ordered
        self.use = {name: uses(node) for name, node in ordered.items()}
        self.add_shared()

    def add_shared(self) -> None:
        """Ties each Around to the entries it covers, and to the cores of its gate."""
        entries = list(self.names.values())
        for name, around in self.ns.items():
            if not (isinstance(around, type) and issubclass(around, words.Around) and name in self.parts):
                continue
            for entry in entries:
                if words.covers(around, entry):
                    self.use[entry.__name__] = self.use[entry.__name__] | {name}
            gated = {x for e in entries for x in words.gates(self.ns, e) if words.covers(around, e)}
            for core, _ in gated:
                self.use[name] = self.use[name] | {core.__name__}

    def users(self, piece: str) -> list[str]:
        return [
            name
            for name, used in self.use.items()
            if name != piece
            and piece in used
            and not name.startswith(piece + ".")
            and not ("." in name and name.split(".")[0] in self.parts and piece in self.use[name.split(".")[0]])
        ]

    def reach(self, piece: str, seen: tuple[str, ...] = ()) -> list[str]:
        """The first entry found going up from a piece, through those that use it."""
        if piece in self.names:
            return [piece]
        for user in sorted(self.users(piece), key=lambda name: (name not in self.names, self.order.get(name, 0))):
            if user not in seen and (got := self.reach(user, (*seen, piece))):
                return got
        return []

    def kind(self, piece: str, user: str) -> str:
        """What one play of a change stands for: the surface for a shared part, else the user."""
        value = self.ns.get(piece)
        if user in self.names and isinstance(value, type) and issubclass(value, words.Around):
            return self.names[user].on.name
        return user

    def blame(self, piece: str, out: dict[str, list[str]]) -> None:
        """Puts a changed piece under each entry to be played for it."""
        if piece in self.names:
            out.setdefault(piece, []).append("it changed: every end")
            return
        done = set()
        for user in self.users(piece):
            kind = self.kind(piece, user)
            if kind in done:
                continue
            done.add(kind)
            for entry in self.reach(user):
                why = f"{piece} changed" + ("" if user == entry else f", used by {user}")
                out.setdefault(entry, []).append(why)
        if not done:
            out.setdefault("nothing", []).append(f"{piece} changed, and nothing uses it")


def plan(old, new):
    """What changed between two books, and the entries to play for it."""
    before, after, ns = pieces(old), pieces(new), folder.load(new)
    finish(ns)
    changed = [name for name in after if name not in before or text(before[name]) != text(after[name])]
    changed = [name for name in changed if not any(c.startswith(name + ".") for c in changed)]
    graph = Graph(ns, after)
    out: dict[str, list[str]] = {}
    for piece in changed:
        graph.blame(piece, out)
    return changed, out, len(graph.names)


def by_code(ran, book, files):
    """The entries to play for changed code files, by which entries ran each file."""
    ns = folder.load(book)
    finish(ns)
    names = {e.__name__: e for e in entry_classes(ns)}
    shared = [v for v in ns.values() if isinstance(v, type) and issubclass(v, words.Around) and v is not words.Around]

    def kind(name):
        entry = names[name]
        covered = tuple(a.__name__ for a in shared if words.covers(a, entry))
        return entry.on.name, str(getattr(entry, "open_to", None)), covered

    out, unmet = {n: ["never played"] for n in names if n not in ran}, []
    for file in files:
        met = [n for n in names if file in ran.get(n, ())]
        if not met:
            unmet.append(file)
        if 2 * len(met) > len(names):
            first = {}
            for name in met:
                first.setdefault(kind(name), name)
            for group, name in first.items():
                count = sum(kind(other) == group for other in met)
                out.setdefault(name, []).append(f"{file} changed, stands for {count} of its kind")
        else:
            for name in met:
                out.setdefault(name, []).append(f"{file} changed")
    return out, unmet, len(names)
