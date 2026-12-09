"""`python -m ostler.book <command> <service module> ...`

A request on the command line is a Python expression over the service's words:
its endpoints and fixtures, plus `today`, `date` and `timedelta`. For example
`--given "AddTodo(todo('Buy milk', due_on=today + timedelta(days=2)))"`."""

from __future__ import annotations

import argparse
import dataclasses
import ast
import builtins
import importlib
import io
import os
import random
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from ostler._vendor.stablemate_core import books
from ostler._vendor.stablemate_core.config import ConfigError
from ostler.book.affected import cmd_affected as affected
from ostler.book.home import cmd_branch, cmd_land
from ostler.book.move import cmd_move
from ostler.book.backstage import CannotArrange
from ostler.book.cellselect import cells_to_play, cmd_cells, wanted_scenes
from ostler.book.cells import Played, play, refused_by_state
from ostler.book.parity import Parity, declared_section, parity_lines, play as play_parity, wanted_flags
from ostler.book.change import story_window
from ostler.book.check import broken, cmd_check
from ostler.book.contracts import STREAMING, unplayed_lines
from ostler.book.decisioncover import gap_lines, gaps
from ostler.book.gocover import endpoint_findings, endpoint_lines
from ostler.book.decisionunits import ParserMissing
from ostler.book.decisions import cmd_decisions, load as load_decisions
from ostler.book.defects import declared, never_met, met, section, tally
from ostler.book.denied import denied
from ostler.book.environment import Environment, credentials
from ostler.book.errors import Unhealthy, book_module
from ostler.book.explore import attempts, moves
from ostler.book.files import cmd_files
from ostler.book.flaguses import flag_sections, unnamed_flags
from ostler.book.exploration import BASELINE, REFUSED, Cell, Played as Explored, Walk, never_refused, play as play_cells, seed, unreached
from ostler.book.graph import dot, render
from ostler.book.pages import add_parser as add_pages_parser, cmd_pages
from ostler.book.index import book_root, cmd_index, cmd_search_book, flat_books, moved_hint, services_of
from ostler.book.http import Endpoint, identity_lines, named_shapes
from ostler.book.inputs import Tried, fields_tried, play as play_inputs
from ostler.book.journey import JourneyResult
from ostler.book.landing import Leaving
from ostler.book.links import add_parser as add_system_parser, cmd_system
from ostler.book.listing import account, claims_by, read_by
from ostler.book.matrix import matrix
from ostler.book.model import Model
from ostler.book.owners import Owners
from ostler.book.signin import Signin
from ostler.book.resets import Resets
from ostler.book.calling import NEEDS, Calling
from ostler.book.gating import Gating
from ostler.book.scope import Scope
from ostler.book.played import never_played, record as record_plays, skipped_names, stated_by
from ostler.book.planner import plan
from ostler.book.platformplay import play_platform
from ostler.book.progress import Progress, verdict_lines
from ostler.book.register import Settled, load as load_register, path as register_path, save as save_register, settle
from ostler.book.runner import Deliveries, attempt, blocked, walk
from ostler.book.runstandin import RunStandIn
from ostler.book.state import Impossible
from ostler.book.reach import described
from ostler.book.search import KINDS, actions_of, cmd_explain, cmd_search
from ostler.book.witness import WitnessReport, witnessed
from ostler.book.service import Service
from ostler.book.stack import Stack
from ostler.book.publishes import unemitted, untapped
from ostler.book.sources import head_of, missing_files, no_code, stale
from ostler.book.surface import Surface
from ostler.book.touching import aims, touches


OUT_HELP = "where the reports go; omitted, a fresh folder under the system temp directory is used and named in the output"


def default_out(args: argparse.Namespace) -> bool:
    """Give a command that has `--out` and was not given one a fresh temp folder; true when it did."""
    if getattr(args, "out", False) is not None:
        return False
    args.out = tempfile.mkdtemp(prefix=f"ostler-book-{args.service.rsplit('.', 1)[-1]}-")
    return True


def load(name: str) -> Service[Any]:
    root = book_root(os.getcwd())
    book_dir = os.path.join(root, *name.split("."))
    if not os.path.isdir(book_dir):
        parts = name.split(".")
        flat = parts[2] if len(parts) >= 3 and parts[2] in flat_books(root) else None
        hint = f"; {moved_hint(flat, books.service_package(Path(os.getcwd())))}" if flat else ""
        raise SystemExit(f"no book {name!r} under {root}{hint}")
    if not os.path.isfile(os.path.join(book_dir, "service.py")):
        children = [child for child in services_of(root) if child.startswith(f"{name}.")]
        if children:
            raise SystemExit(f"ostler book: {name!r} has no service.py. Did you mean one of its books: {', '.join(children)}?")
        raise SystemExit(f"ostler book: no service.py exists under {book_dir}")
    service = book_module(f"{name}.service", root).service
    service.declared()
    return service


def build_parser(embedded: bool = False) -> argparse.ArgumentParser:
    """The command line of the book runtime. `embedded` is the form `ostler` mounts under its own `book` command, which
    has no help of its own and names its verb apart from the host's."""
    parser = argparse.ArgumentParser(prog="ostler book", add_help=not embedded)
    sub = parser.add_subparsers(dest="book_command" if embedded else "command", required=not embedded)
    run = sub.add_parser("run", help="walk every journey on the service's surface, against its model")
    run.add_argument("service")
    run.add_argument("--journey", action="append")
    run.add_argument("--out", default=None, help=OUT_HELP)
    run.add_argument("--no-stack", action="store_true")
    run.add_argument("--cells", metavar="FILE", help="play only the scenes of the cells a `cells` listing names, and no journey or input class")
    run.add_argument("--fresh-data", action="store_true", help="reload the application's data through the book's stack `fresh` command before any call is played")
    run.add_argument("--parity", action="store_true",
                     help="play each cell of --cells that reads a flag with the flag off and on, and judge what the flag changes")
    run.add_argument("--order", choices=("declared", "reversed", "shuffled"), default="declared",
                     help="the order the journeys are taken in on the one long-lived account")
    run.add_argument("--seed", type=int, default=0, help="the seed of a shuffled order")
    run.add_argument("--partial", action="store_true", help="a run of some journeys only: unseen answers and unmet defects do not fail it")
    run.add_argument("--only", action="append", default=[], metavar="CALL",
                     help="play only the journeys that call these endpoints, or these interactions in a screen book, or arrange "
                          "these outside happenings, their declared cells and their input classes; repeatable or comma-separated")
    run.add_argument("--skip-journey", action="append", default=[], metavar="TITLE",
                     help="with --only, leave out the journey of this title even when it calls a named call; repeatable")
    run.add_argument("--register", action="store_true",
                     help="add the underspecified findings the register lacks to the service's UNDERSPECIFIED.md, and do not fail on them")
    run.add_argument("--register-outside", action="append", default=[], metavar="CALL",
                     help="add only the findings of endpoints and interactions outside these calls to the register; "
                          "repeatable or comma-separated")
    explorer = sub.add_parser("explore", help="walk the model's state graph, then play every state, action and input class once")
    explorer.add_argument("service")
    explorer.add_argument("--depth", type=int, default=4)
    explorer.add_argument("--out", default=None, help=OUT_HELP)
    explorer.add_argument("--no-stack", action="store_true")
    explorer.add_argument("--seed-only", action="store_true", help="walk and list the cells without touching the app")
    explorer.add_argument("--only", action="append", default=[], metavar="CALL",
                          help="play the cells of these endpoints or interactions only, repeatable or comma-separated; "
                               "the walk stays whole")
    live = sub.add_parser("walk", help="arrange one matrix scene on the live service, then take one action there")
    live.add_argument("service")
    live.add_argument("--record", help="the record whose matrix is meant; omitted, the service's first")
    live.add_argument("--scene", required=True, help="a scene named in that matrix")
    live.add_argument("--action", help="an action named in that matrix; omitted, only the scene is arranged")
    live.add_argument("--out", default=None, help=OUT_HELP)
    live.add_argument("--no-stack", action="store_true")
    for p in (run, explorer, live):
        p.add_argument("--print-exec", action="store_true", help="print the saddlebag command that would supply the secrets, and stop")
        p.add_argument("--copy", default="", metavar="NAME",
                       help="the stack copy to reach (default: $STABLEMATE_LEASE, else the one the book names, else `shared`)")
    find = sub.add_parser("search", help="find a term among the endpoints, rules, actions, journeys, screens and scenes")
    find.add_argument("term", help="the text to find; the old form `search <service> <term>` still works")
    find.add_argument("extra", nargs="?", help=argparse.SUPPRESS)
    find.add_argument("--service", help="search this book only; omitted, every book of the repository you are in, or every book under the book root when started in the artifacts folder or in a repository that keeps its book")
    find.add_argument("--kind", choices=KINDS)
    add_pages_parser(sub)
    add_system_parser(sub)
    explain = sub.add_parser("explain", help="everything the book says of one endpoint, action, screen, journey or component")
    explain.add_argument("service")
    explain.add_argument("name", help="a class name, or Screen.attribute for a component of a screen")
    indexer = sub.add_parser("index", help="rebuild the service's search index in the user cache, which search reads without importing the service")
    indexer.add_argument("service")
    checker = sub.add_parser("check", help="build everything the book declares, with no stack, and name what is broken")
    checker.add_argument("service")
    checker.add_argument("--app", help="the app's root; every source pointer must exist under it")
    for p in (run, explorer, live, checker):
        p.add_argument("--env", help="the environment to reach, by name; omitted, the service's default")
    for name, text in (("stale", "list the elements whose source changed since the verified commit"),
                       ("verified", "record the app's HEAD as the commit the book is verified against")):
        p = sub.add_parser(name, help=text)
        p.add_argument("service")
        p.add_argument("--app", required=True, help="the app's root")
        if name == "stale":
            p.add_argument("--since", help="judge against this commit instead of the verified one; a book with no verified commit still answers")
            p.add_argument("--story", help="read only the commits whose trailer is 'Story: <id>'; --since then bounds them")
        else:
            p.add_argument("--story", help="judge only the commits whose trailer is 'Story: <id>'; refuse for them, and write nothing while other commits leave code no element names")
    what = sub.add_parser("affected", help="list the calls and journeys to play for the code changed since a commit, uncommitted work included")
    what.add_argument("service")
    what.add_argument("--app", required=True, help="the app's root")
    what.add_argument("--since", help="judge against this commit instead of the verified one")
    what.add_argument("--story", help="read only the commits whose trailer is 'Story: <id>', with the uncommitted work")
    what.add_argument("--out", default=None, help=OUT_HELP)
    picked = sub.add_parser("cells", help="list the input combinations of the decisions a change touched and the scenes that reach each")
    picked.add_argument("service")
    picked.add_argument("--app", required=True, help="the app's root")
    picked.add_argument("--since", help="the commit to judge the change against; required without --story")
    picked.add_argument("--story", help="read only the commits whose trailer is 'Story: <id>', with the uncommitted work")
    picked.add_argument("--cap-cells", type=int, default=32, help="the most combinations to take of one decision before pairing its values instead")
    opened = sub.add_parser("branch", help="open the book branch of the current code branch in the artifacts repository and print the book root")
    opened.add_argument("--branch", help="the branch to open; omitted, the code repository's current branch")
    landed = sub.add_parser("land", help="land the book branch of the current code branch on the artifacts base, then remove its worktree and branch")
    landed.add_argument("--branch", help="the branch to land; omitted, the code repository's current branch")
    moving = sub.add_parser("move", help="move flat books of the artifacts folder into their repository's folder and rewrite the module names that point at them")
    moving.add_argument("names", nargs="*", metavar="NAME", help="the books, or files, under services/ (or under --from) to move")
    moving.add_argument("--repo", help="the repository's folder to move them into; omitted, the repository of the working directory")
    moving.add_argument("--from", dest="source", metavar="FOLDER", help="move from this folder, such as a code repository's services/; with no NAME, everything in it")
    moving.add_argument("--to", metavar="FOLDER", help="the artifacts checkout to write into; omitted, the one you are started in, else the artifacts folder")
    moving.add_argument("--dry-run", action="store_true", help="print what would move and which files would be rewritten, and change nothing")
    absent = sub.add_parser("missing", help="list the tracked source files of the app that no element names and no ignore pattern covers")
    absent.add_argument("service")
    absent.add_argument("--app", required=True, help="the app's root")
    absent.add_argument("--under", action="append", default=[], help="a folder of the app to answer for instead of the service's roots; repeatable")
    absent.add_argument("--files", action="store_true", help="list each left-out file under its pattern instead of counting them")
    owned = sub.add_parser("files", help="list the files the book needs to load: its own folder and what it imports from outside it, under the book root")
    owned.add_argument("service")
    owned.add_argument("--outside", action="store_true", help="list only the files outside the book's own folder")
    listing = sub.add_parser("decisions", help="list the decisions the service settled")
    listing.add_argument("service")
    listing.add_argument("--story")
    listing.add_argument("--element")
    listing.add_argument("--unexplained", action="store_true", help="list the endpoints, records, screens and interactions no decision names")
    listing.add_argument("--kind", choices=("endpoint", "record", "screen", "interaction"), help="with --unexplained, keep one kind")
    graph = sub.add_parser("graph", help="draw each record's state graph and table from the matrix, as dot and svg")
    graph.add_argument("service")
    graph.add_argument("--record", help="one record; omitted, every matrix")
    graph.add_argument("--out", default=None, help=OUT_HELP)
    for name in ("endpoints", "screens", "matrix", "denied", "plan"):
        p = sub.add_parser(name)
        p.add_argument("service")
        if name == "screens":
            p.add_argument("--lang", default=None)
        if name in ("denied", "plan"):
            p.add_argument("--given", action="append", default=[], help="a request to perform first, as an expression")
        if name == "plan":
            p.add_argument("--goal", required=True, help="an expression over `state` that holds where the user wants to be")
            p.add_argument("--text", action="append", default=[], help="a text the planner may put in a string field")
            p.add_argument("--depth", type=int, default=8)
            p.add_argument("--only", help="comma separated step kinds the plan may use, by class name prefix, e.g. add,remove")
    return parser


def main(argv: list[str] | None = None) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(line_buffering=True)
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "decisions" and args.unexplained and (args.story or args.element):
        parser.error("--unexplained cannot be combined with --story or --element")
    if args.command in ("run", "explore") and args.only and not any(n.strip() for item in args.only for n in item.split(",")):
        parser.error("--only is empty: name the calls to play, or leave --only out to play the whole book")
    if args.command == "cells" and not args.since and not args.story:
        parser.error("cells needs --since or --story to name the change")
    if args.command == "run" and args.cells and (args.journey or args.only):
        parser.error("--cells plays the cells of a file: leave --journey and --only out")
    if args.command == "run" and args.parity and not args.cells:
        parser.error("--parity plays the flag cells of a --cells file: give --cells")
    if args.command == "run" and args.skip_journey and not args.only:
        parser.error("--skip-journey narrows what --only selects: name the calls with --only")
    if args.command == "move":
        return cmd_move(args, Path(os.getcwd()))
    try:
        root = book_root(os.getcwd())
    except ConfigError as refused:
        print(f"error: {refused}", file=sys.stderr)
        return 2
    sys.path.insert(0, root)
    if args.command == "branch":
        return cmd_branch(args, Path(os.getcwd()))
    if args.command == "land":
        return cmd_land(args, Path(os.getcwd()))
    if args.command == "files":
        return cmd_files(args, root)
    if args.command == "pages":
        return cmd_pages(args, root)
    if args.command == "search":
        if args.extra is not None:
            if not args.term.startswith("services."):
                parser.error(f"search takes a term and --service, or the old `<service> <term>`; {args.term!r} is not a service")
            args.service, args.term = args.term, args.extra
        else:
            return cmd_search_book(args)
    service = load(args.service)
    if args.command in ("run", "explore", "walk", "check"):
        args.environment = service.environment(args.env)
        args.environment.leased = getattr(args, "copy", "")
    if args.command in ("run", "explore", "walk") and not getattr(args, "seed_only", False):
        stop = credentials(args.environment, sys.argv[1:] if argv is None else argv, args.print_exec)
        if stop is not None:
            return stop
    chosen = False if service.documentation is not None and args.command in ("stale", "affected", "missing", "verified") else default_out(args)
    try:
        return COMMANDS[args.command](service, args)
    finally:
        if chosen:
            print(f"reports: {args.out}")


def cmd_endpoints(service: Service[Any], args: argparse.Namespace) -> int:
    for name, shape in named_shapes(service.endpoints).items():
        print(name)
        print(shape.describe_fields())
        print()
    for endpoint in service.endpoints:
        print(endpoint.describe())
        print()
    lines = identity_lines(service.endpoints)
    if lines:
        print("\n".join(lines))
    return 0


def cmd_screens(service: Service[Any], args: argparse.Namespace) -> int:
    lang = args.lang or service.language
    if lang not in service.languages:
        raise SystemExit(f"{service.name} declares the languages {', '.join(service.languages)}, not {lang!r}")
    for screen in service.screens:
        print(described(service, screen, lang))
        print()
    if service.interactions:
        print("interactions:")
        for interaction in service.interactions:
            print("  " + interaction.describe())
    return 0


def cmd_matrix(service: Service[Any], args: argparse.Namespace) -> int:
    print("\n\n".join(matrix(service.new_model, axes) for axes in service.matrices))
    return 0


def cmd_graph(service: Service[Any], args: argparse.Namespace) -> int:
    chosen = [a for a in service.matrices if args.record is None or a.record == args.record]
    if not chosen:
        axes_of(service, args.record)
    os.makedirs(args.out, exist_ok=True)
    for axes in chosen:
        path = os.path.join(args.out, f"{service.name}-{axes.record}.dot")
        source = dot(service.new_model, axes)
        with open(path, "w") as f:
            f.write(source + "\n")
        svg = render(source, path)
        print(path + (f" and {svg}" if svg else " (no `dot` on this machine, so no svg)"))
    return 0


def axes_of(service: Service[Any], record: str | None):
    for axes in service.matrices:
        if record is None or axes.record == record:
            return axes
    raise SystemExit(f"no matrix for {record!r}; the records are " + ", ".join(a.record for a in service.matrices))


def made_ready(service: Service[Any], args: argparse.Namespace) -> tuple[Surface, Stack] | int:
    """The surface and the stack, begun and healthy, or the exit code where the place cannot be judged or
    lets the run arrange nothing."""
    surface = _surface(service, args.environment)
    stack = service.stack(os.path.join(args.out, "logs"))
    if getattr(args, "fresh_data", False):
        args.data_line, code = reloaded(stack, args.environment)
        print(args.data_line)
        if code:
            return code
    try:
        why = begin(surface, stack, args)
    except Unhealthy as sick:
        print(f"could not judge: {sick}")
        return 3
    if why:
        show_skips(args.environment, [why])
        return 0
    Owners.begin(args.environment, _surface, fresh, service.person)
    Deliveries.begin(service.delivery(args.environment))
    Gating.begin(service, args.environment)
    Calling.begin(service, args.environment)
    Leaving.begin()
    return surface, stack


def reloaded(stack: Stack, environment: Environment) -> tuple[str, int]:
    """The `data:` line of a reload, with the output tail of a failed one, and the exit code a red play gives, or 0 where
    the play goes on. The stack's `fresh` command reloads when the book states one, else the copy ostler manages is reset."""
    if stack.fresh is not None:
        ended, took, shown = stack.fresh.run()
        if ended == "ok":
            return f"data: reloaded by {' '.join(stack.fresh.command)} in {took:.0f}s", 0
        return "\n".join((f"data: reload failed ({ended})", shown)).rstrip(), 1
    copy = environment.copy()
    result = environment.reset()
    if result is None:
        return ("data: not reloaded, the book states no way to reload it and runs on no copy ostler manages: "
                "state fresh=Fresh(...) on its Stack"), 1
    code, took, shown = result
    if code == 0:
        return f"data: reloaded by resetting the copy {copy} in {took:.0f}s", 0
    return "\n".join((f"data: reload failed ({code})", shown)).rstrip(), 1


def stopped(surface: Surface, stack: Stack, args: argparse.Namespace) -> None:
    """Ends what `made_ready` began: the owners' surfaces, the surface and the stack."""
    Owners.close()
    Scope.close()
    surface.stop()
    if not args.no_stack:
        stack.stop()


def cmd_walk(service: Service[Any], args: argparse.Namespace) -> int:
    axes = axes_of(service, args.record)
    scene = axes.scene(args.scene)
    if args.action and args.action not in axes.actions:
        print(f"no action named {args.action!r}; the actions are " + ", ".join(axes.actions))
        return 2
    begun = made_ready(service, args)
    if isinstance(begun, int):
        return begun
    surface, stack = begun
    try:
        _speak(service, surface)
        try:
            surface.reset()
        except CannotArrange as cannot:
            show_skips(args.environment, [cannot.reason])
            return 0
        today = _today(surface)
        model = service.new_model(today)
        Owners.world(surface)
        print(f"{scene.name}: {scene.when}")
        taken = []
        for step in scene.reached_by(today):
            taken.append(attempt(step, model, surface))
            if not taken[-1].ok or taken[-1].skipped:
                break
        if args.action and all(t.ok and not t.skipped for t in taken):
            action = axes.actions[args.action](model)
            if action is None or isinstance(action, Impossible):
                print(f"{args.action}: impossible in this scene, {getattr(action, 'why', 'the model builds no such step')}")
            else:
                taken.append(attempt(action, model, surface))
        for step in taken:
            outcome = f"  → {step.app}" if step.app is not None else ""
            print(f"  {'SKIP' if step.skipped else 'ok  ' if step.ok else 'FAIL'}  {step.text}{outcome}" + (f"\n        {step.trace}" if step.trace else "")
                  + (f"\n        {step.note}" if step.note else ""))
        print(f"now: {axes.told_apart(model)}")
        print(model.describe())
    finally:
        stopped(surface, stack, args)
    show_skips(args.environment, [t.skipped for t in taken if t.skipped])
    return 0 if all(t.ok for t in taken) else 1


BUILTINS = {name: getattr(builtins, name) for name in ("len", "any", "all", "sum", "sorted", "min", "max")}


def words(service: Service[Any], model: Model) -> dict[str, object]:
    return {**service.words, "today": model.today, "date": date, "timedelta": timedelta}


def scope(service: Service[Any], model: Model, names: dict[str, object]) -> dict[str, object]:
    return {"__builtins__": BUILTINS, **words(service, model), **names}


def _given(service: Service[Any], givens: list[str]) -> tuple[Model, dict[str, object]]:
    """The model after the requests, and the names the givens bound: `p = project('X')`
    binds `p`, any other expression is a request to perform."""
    model = service.new_model(date.today())
    names: dict[str, object] = {}
    for expression in givens:
        tree = ast.parse(expression.strip(), mode="exec")
        env = scope(service, model, names)
        if len(tree.body) == 1 and isinstance(tree.body[0], ast.Assign) and len(tree.body[0].targets) == 1 \
                and isinstance(tree.body[0].targets[0], ast.Name):
            names[tree.body[0].targets[0].id] = eval(compile(ast.Expression(tree.body[0].value), "<given>", "eval"), env)
        else:
            model.apply(eval(expression, env))
    return model, names


def cmd_denied(service: Service[Any], args: argparse.Namespace) -> int:
    model, _ = _given(service, args.given)
    print("From this state:")
    print(model.describe())
    print()
    if not service.endpoints:
        print("the service declares no endpoint to derive attempts from")
        return 2
    for denial in denied(model, attempts(service.endpoints, model, cast=service.cast)):
        print(denial)
    return 0


def cmd_plan(service: Service[Any], args: argparse.Namespace) -> int:
    model, names = _given(service, args.given)
    print("From:")
    print(model.describe())
    print(f"Wanted: {args.goal}")
    allowed = moves(service.endpoints, tuple(args.text), service.cast)
    if args.only:
        kinds = tuple(k.strip().lower() for k in args.only.split(","))
        narrowed = allowed

        def only_those(state: Model) -> list[Endpoint]:
            return [m for m in narrowed(state) if type(m).__name__.lower().startswith(kinds)]

        allowed = only_those

    def goal(state: Model) -> bool:
        return bool(eval(args.goal, {**scope(service, state, names), "state": state}))

    path = plan(model, goal, allowed, args.depth)
    if path is None:
        print(f"No way there within {args.depth} moves.")
        return 1
    print(f"{len(path)} moves:")
    for n, move in enumerate(path, 1):
        model.apply(move)
        print(f"  {n}. {move}  → " + ", ".join(str(r) for r in model.rows()))
    return 0


def cmd_run(service: Service[Any], args: argparse.Namespace) -> int:
    if args.journey and not args.partial:
        print("a run of some journeys leaves the rest unseen: add --partial")
        return 2
    if broken(service, args.service):
        return 1
    names = named(service, args.only)
    named(service, args.register_outside)
    begun = made_ready(service, args)
    if isinstance(begun, int):
        return begun
    surface, stack = begun
    record_to = getattr(surface, "record_to", None)
    if callable(record_to):
        record_to(os.path.join(args.out, "videos"))
        os.makedirs(os.path.join(args.out, "videos"), exist_ok=True)
    results: list[JourneyResult] = []
    skipped = frozenset(args.skip_journey)
    journeys = [j for j in service.journeys
                if not args.cells and (not args.journey or j.title() in args.journey) and j.title() not in skipped
                and (not names or touches(service, j, names))]
    if names:
        print(f"only what calls {', '.join(sorted(names))}: {len(journeys)} of {len(service.journeys)} journeys")
    if args.order == "reversed":
        journeys.reverse()
    elif args.order == "shuffled":
        random.Random(args.seed).shuffle(journeys)
    order = args.order + (f" (seed {args.seed})" if args.order == "shuffled" else "")
    print(f"order: {order}")
    resets = Resets()
    progress = Progress()
    began = time.time()
    try:
        sick = unhealthy(service, surface, resets)
        if sick:
            print(f"could not judge: {sick}")
            return 3
        model, why = renewed(service, surface, resets, unused=True)
        for at, journey in enumerate(journeys, 1):
            started = time.time()
            lap = progress.now()
            _speak(service, surface, journey.lang)
            if journey.alone or model is None:
                model, why = renewed(service, surface, resets, unused=True)
            resets.clean = False
            Signin.recording(surface, journey.title(), Owners.pending)
            result = walk(journey, model, surface) if model is not None else blocked(journey, surface, why)
            finish = getattr(surface, "finish", None)
            if callable(finish):
                result.video = str(finish())
            results.append(result)
            progress.journey(at, len(journeys), journey.title(), result.verdict, lap)
            print(f"{result.verdict}  {journey.title()}  ({len(result.steps)} steps, {time.time() - started:.1f}s)"
                  + ("  [alone]" if journey.alone else ""))
            for step in result.steps:
                if not step.ok:
                    print(f"      at: {step.text}\n      {step.note}" + video_note(result.video, step.at, step.shot))
                elif step.skipped:
                    print(f"      {step.note}")
            if not result.ok:
                for defect in result.defects:
                    if defect.does is not None:
                        print(f"      a known defect made a wrong change earlier in this journey: {defect.status} {defect.message}; "
                              "if the app no longer makes it, delete its declaration")
            if journey.alone or not result.ok or result.skipped:
                model, why = renewed(service, surface, resets, unused=True)
        journeys_took = time.time() - began
        played = Played()
        parity = None
        if not args.journey and service.matrices:
            _speak(service, surface)
            print(f"journeys took {journeys_took:.0f}s; playing the cells")
            began = time.time()
            lap = progress.phase("cells")
            chosen_scenes = cells_to_play(wanted_scenes(args.cells)) if args.cells else None
            played = play(service.matrices, surface, lambda: fresh(service, surface, resets),
                          keep=chosen_scenes or (lambda axes, scene, name: not names or aims(service, axes, scene, name, names)))
            if args.parity and chosen_scenes is not None:
                parity = play_parity(service, surface, lambda: fresh(service, surface, resets), wanted_flags(args.cells), chosen_scenes)
            progress.done("cells", lap)
            cells_took = time.time() - began
        else:
            cells_took = 0.0
        tried = Tried()
        inputs_took = 0.0
        if not args.journey and not args.cells and (service.endpoints or service.interactions):
            print("playing the input classes")
            began = time.time()
            lap = progress.phase("input classes")
            resets.ensure(surface)
            tried = play_inputs(service, surface, lambda: fresh(service, surface, resets), only=names, today=_today(surface))
            progress.done("input classes", lap)
            inputs_took = time.time() - began
        platform = play_platform(service, surface, args.environment, names, bool(args.journey) or bool(args.cells), progress)
        settled = settle_register(service, args, tried)
        day = _today(surface)
        lap = progress.phase("witness")
        seen = witnessed(service, surface)
        kept = account(service.screens, read_by(surface), claims_by(surface))
        progress.done("witness", lap)
        if names:
            seen = dataclasses.replace(seen, gaps=[g for g in seen.gaps if g.endpoint.__name__ in names],
                                       unseen=tuple(u for u in seen.unseen if u.of.__name__ in names))
    except Unhealthy as sick:
        print(f"could not judge: {sick}")
        print(f"what ran before it is no verdict: {len(results)} journeys")
        return 3
    finally:
        stopped(surface, stack, args)
    skips = [r.skipped for r in results if r.skipped] + [c.skipped for c in played.cells if c.skipped] \
        + [s.skipped for s in tried.sent if s.skipped] + [t.skipped for t in tried.twins if t.skipped]
    partial = args.partial or bool(skips) or bool(names) or bool(args.cells)
    found = declared(service, args.service)
    report(service, results, args.out, order, found, not partial, played, tried, kept, getattr(args, "data_line", ""), parity)
    for line in video_lines(results, played):
        print(line)
    print(tally(results))
    for c in played.cells:
        if not c.ok:
            print(f"FAIL  cell {c.text}\n      {c.note}" + video_note(c.video, c.at))
    for line in parity_lines(parity):
        print(line)
    print(f"cells: {played.count} played on {played.arrangements} arrangements, {sum(1 for c in played.cells if c.why)} impossible, "
          f"{sum(1 for c in played.cells if not c.ok)} fail")
    for s in tried.sent:
        if not s.ok:
            print(f"FAIL  input {s.text}\n      {s.note}")
    unmet = [d for d in service.diverges if tried.sent and d not in tried.diverged
             and (not names or d.endpoint.__name__ in names)]
    if unmet and (not partial or names):
        print("Declared divergences never met (fails the run)")
        for d in unmet:
            print(f"- {d}: {d.why}")
    gates_unmet = Gating.unplayed(names) if names and not args.skip_journey else []
    if gates_unmet:
        print("Flag values the named calls read and no journey played (fails the run)")
        print("\n".join(f"- {line}" for line in gates_unmet))
    print(f"inputs: {sum(1 for s in tried.sent if not s.skipped)} played, {len(tried.diverged)} diverge as declared, "
          f"{sum(1 for s in tried.sent if not s.ok)} fail")
    for line in platform.lines():
        print(line)
    if Deliveries.line():
        print(Deliveries.line())
    for line in [*Gating.lines(), *Calling.lines(), *Deliveries.stream_lines(service)]:
        print(line)
    if Leaving.line():
        print(Leaving.line())
    for t in tried.twins:
        if not t.ok:
            print(f"FAIL  twin {t.text}\n      {t.note}")
    for line in known_lines(tried, settled):
        print(line)
    for line in underspecified_lines(tried):
        print(line)
    print(twin_tally(tried))
    stated, tried_fields = fields_tried(service, tried)
    if service.screens or stated:
        print(f"fields: {stated} state a shape, {tried_fields} tried")
    print(f"time: journeys {journeys_took:.1f}s, cells {cells_took:.1f}s, inputs {inputs_took:.1f}s, {resets.line()}")
    everything = [*results, played, tried]
    plays = stated_by(service, args.service)
    record_plays(plays, results, played, tried)
    plays.save(args.out, service.name)
    judged = never_played(service, plays, actions_of(service, args.service), bool(names) or args.partial,
                          skipped_names(results, played, tried, day),
                          [*unplayed_lines(service), *([] if names or args.partial else [*Gating.unplayed(), *Calling.unplayed()])])
    for line in judged.lines:
        print(line)
    stale = never_met(found, met(everything))
    for line in section(everything, found, not partial):
        print(line)
    for line in kept:
        print(line)
    show_witness(service, seen, args.out, not partial)
    show_skips(args.environment, [s for s in skips if not s.startswith(NEEDS)])
    for line in Calling.needing(skips):
        print(line)
    red = [part for part, bad in (
        ("journeys", not all(r.ok for r in results)), ("cells", not played.ok), ("inputs", not tried.ok), ("platform", bool(platform.fails)),
        ("underspecified inputs", bool(tried.underspecified)), ("stale register", bool(settled.stale)),
        ("divergences never met", bool(unmet) and (bool(names) or not partial)), ("flag values never played", bool(gates_unmet)),
        ("known defects never met", bool(stale) and not partial), ("witness", not partial and not seen.complete), ("never played", bool(judged.red)),
        ("flag parity", bool(parity and parity.red)),
    ) if bad]
    for line in verdict_lines(results, red):
        print(line)
    return 1 if red else 0


def cmd_explore(service: Service[Any], args: argparse.Namespace) -> int:
    if broken(service, args.service):
        return 1
    if args.seed_only:
        began = time.time()
        walked, cells = seed(service, service.new_model(date.today()), args.depth)
        walk_took = time.time() - began
        picked = chosen(service, cells, args.only)
        for cell in picked:
            print(cell.text)
        report_exploration(service, args, walked, cells, walk_took, None, 0.0, unreached(service, date.today(), walked), picked)
        return 0
    named(service, args.only)
    begun = made_ready(service, args)
    if isinstance(begun, int):
        return begun
    surface, stack = begun
    try:
        _speak(service, surface)
        try:
            start = fresh(service, surface)
        except CannotArrange as cannot:
            show_skips(args.environment, [cannot.reason])
            return 0
        began = time.time()
        walked, cells = seed(service, start, args.depth)
        walk_took = time.time() - began
        picked = chosen(service, cells, args.only)
        began = time.time()
        played = play_cells(service, picked, surface, lambda: fresh(service, surface))
        play_took = time.time() - began
    finally:
        stopped(surface, stack, args)
    report_exploration(service, args, walked, cells, walk_took, played, play_took, unreached(service, start.today, walked), picked)
    show_skips(args.environment, played.skips)
    return 0 if played.ok else 1


def named(service: Service[Any], only: list[str]) -> frozenset[str]:
    """The endpoint, interaction and outside happening names `--only` gives, each one checked against the service."""
    names = frozenset(n.strip() for item in only for n in item.split(",") if n.strip())
    known = {e.__name__ for e in (*service.endpoints, *service.interactions, *service.outside, *service.routers, *service.runtimes, *service.resources)}
    unknown = sorted(names - known)
    if unknown:
        kinds = "endpoint or interaction" + (" or outside happening" if service.outside else "") + (" or router, runtime or resource" if known - {e.__name__ for e in (*service.endpoints, *service.interactions, *service.outside)} else "")
        raise SystemExit(f"--only names no {kinds} of {service.name}: {', '.join(unknown)}; known: {', '.join(sorted(known))}")
    return names


def chosen(service: Service[Any], cells: list[Cell], only: list[str]) -> list[Cell]:
    """The cells of the named endpoints, or every cell when none is named."""
    names = named(service, only)
    if not names:
        return cells
    return [c for c in cells if c.endpoint in names]


def begin(surface: Surface, stack: Any, args: argparse.Namespace) -> str:
    """Starts the stack and the surface. The reason the surface cannot start here, or an empty string."""
    if not args.no_stack:
        stack.start()
    try:
        surface.start()
    except (CannotArrange, Unhealthy) as cannot:
        surface.stop()
        if not args.no_stack:
            stack.stop()
        if isinstance(cannot, Unhealthy):
            raise
        return cannot.reason
    return ""


def unhealthy(service: Service[Any], surface: Surface, resets: Resets | None = None) -> str:
    """Why the environment cannot be judged, or an empty string: each health
    journey the service declares, played on a fresh model, must pass."""
    for journey in service.health:
        result = walk(journey, fresh(service, surface, resets), surface)
        bad = next((step for step in result.steps if not step.ok or step.skipped), None)
        if bad is not None:
            return f"the health journey {journey.title()} fails at: {bad.text}: {bad.note}"
    return ""


def renewed(service: Service[Any], surface: Surface, resets: Resets | None = None,
            unused: bool = False) -> tuple[Model | None, str]:
    try:
        model = fresh(service, surface, resets, unused)
    except CannotArrange as cannot:
        return None, cannot.reason
    Owners.pending = True
    return model, ""


def show_skips(environment: Environment, reasons: list[str]) -> None:
    if reasons:
        print(f"skipped {len(reasons)} (cannot arrange in {environment.name})")
        for reason in dict.fromkeys(reasons):
            print(f"  - {reason}")


def baselines(cells: list[Cell]) -> int:
    return sum(1 for c in cells if c.label == BASELINE)


def refusals(cells: list[Cell]) -> int:
    return sum(1 for c in cells if c.label.startswith(REFUSED))


def report_exploration(service: Service[Any], args: argparse.Namespace, walked: Walk, cells: list[Cell], walk_took: float,
                       played: Explored | None, play_took: float, missing: list[str], picked: list[Cell] | None = None) -> None:
    picked = cells if picked is None else picked
    unrefused = never_refused(service, service.new_model(date.today()), cells)
    lines = [f"# {service.name}: exploration", "",
             f"Depth bound {args.depth}. The walk stopped at depth {walked.reached}: {walked.stopped}.", "",
             "| depth | new signatures |", "|---|---|"]
    lines += [f"| {d} | {n} |" for d, n in enumerate(walked.per_depth)]
    lines += ["", f"{len(walked.nodes)} signatures, {len(cells)} cells: {baselines(cells)} baselines, "
                    f"{refusals(cells)} refusals, {len(cells) - baselines(cells) - refusals(cells)} input classes, {sum(1 for c in cells if c.writes)} writes."]
    if len(picked) != len(cells):
        lines += [f"Only the cells of {', '.join(args.only)}: {len(picked)} of {len(cells)}."]
    if played is not None:
        lines += [f"{played.played} cells played on {played.arrangements} arrangements, "
                  f"{played.shared} shared by {played.shared_cells} cells that change nothing.",
                  f"Time: walk {walk_took:.1f}s, play {play_took:.1f}s.", ""]
        if played.failures:
            lines += ["## Failures", ""]
            for f in played.failures:
                lines += [f"- {f.text}", f"  - path: {'; '.join(f.path) or '(start)'}", f"  - {f.note}"]
            lines.append("")
    else:
        lines += [f"Time: walk {walk_took:.1f}s. Nothing was played (--seed-only).", ""]
    lines += ["## Declared scenes the walk never reached", ""]
    lines += [f"- {m}" for m in missing] or ["- none"]
    lines += ["", "## Rules never refused", ""]
    lines += [f"- {r}" for r in unrefused] or ["- none"]
    lines += ["", "## Cells", ""] + [f"- {c.text}{' (writes)' if c.writes else ''}" for c in picked]
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, f"{service.name}-explore.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"explore {service.name}: depth bound {args.depth}, stopped at depth {walked.reached}: {walked.stopped}")
    print("signatures per depth: " + ", ".join(f"{d}: {n}" for d, n in enumerate(walked.per_depth)) + f" ({len(walked.nodes)} in all)")
    if len(picked) != len(cells):
        print(f"only the cells of {', '.join(args.only)}: {len(picked)} of {len(cells)}")
    if played is not None:
        for f in played.failures:
            print(f"FAIL  {f.text}\n      path: {'; '.join(f.path) or '(start)'}\n      {f.note}")
        print(f"cells: {len(cells)} total ({baselines(cells)} baselines, {refusals(cells)} refusals, {len(cells) - baselines(cells) - refusals(cells)} classes), {played.played} played, {played.arrangements} arrangements, "
              f"{played.shared} shared by {played.shared_cells} cells, {len(played.failures)} fail")
        print(f"time: walk {walk_took:.1f}s, play {play_took:.1f}s")
    else:
        print(f"cells: {len(cells)} total ({baselines(cells)} baselines, {refusals(cells)} refusals, {len(cells) - baselines(cells) - refusals(cells)} classes, "
              f"{sum(1 for c in cells if c.writes)} writes), none played; time: walk {walk_took:.1f}s")
    print(f"rules never refused: {len(unrefused)}")
    for r in unrefused:
        print(f"  {r}")
    print(f"declared scenes never reached: {len(missing)}")
    for m in missing:
        print(f"  {m}")


def show_witness(service: Service[Any], seen: WitnessReport, out: str, fails: bool = True) -> None:
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, f"{service.name}-witness.md"), "w") as f:
        f.write(seen.text(service.name, fails) + "\n")
    print(seen.witnessed_text(service.name, fails))
    for line in seen.single_text(fails):
        print(line)


def fresh(service: Service[Any], surface: Surface, resets: Resets | None = None, unused: bool = False) -> Model:
    """A reset surface and a new model of it, in step. With `resets`, a world no step has touched since
    its last reset is kept, and `unused` says the caller takes the model without touching the world yet."""
    if resets is None:
        surface.reset()
    else:
        resets.ensure(surface)
        resets.clean = unused
    return service.new_model(_today(surface))


def settle_register(service: Service[Any], args: argparse.Namespace, tried: Tried) -> Settled:
    """Reads the service's register of underspecified fields, adds what the run was asked to add, and
    marks the findings it holds as known."""
    file = register_path(args.service)
    held = load_register(file)
    outside = None
    if args.register or args.register_outside:
        outside = named(service, args.register_outside)
    settled = settle(tried, held, outside, date.today())
    if settled.fresh:
        save_register(file, [*held, *settled.fresh])
        print(f"registered {len(settled.fresh)} underspecified field{'s' if len(settled.fresh) != 1 else ''} in {file}")
    return settled


def known_lines(tried: Tried, settled: Settled) -> list[str]:
    out = [f"KNOWN  twin {t.text}\n      {t.values}: the model predicts the same outcome for both, the app answered {t.answers[0]} and {t.answers[1]}"
           for t in tried.known]
    for entry in settled.stale:
        out.append(f"FAIL  register {entry.key}\n      the field no longer splits along {entry.dimension}, remove its register entry")
    return out


def underspecified_lines(tried: Tried) -> list[str]:
    """The pairs the model treats alike and the app answers apart, each a question for the story."""
    found = tried.underspecified
    if not found:
        return []
    out = ["Underspecified (fails the run)"]
    for t in found:
        out.append(f"- {t.text}: {t.values}")
        out.append(f"    the model predicts the same outcome for both; the app answered {t.answers[0]} and {t.answers[1]} ({t.split})")
        out.append(f"    either the intent ignores the {t.twin.dimension} of {t.twin.name} and the app is wrong, "
                   f"or the book must model it; declare ignores=({t.twin.dimension!r},) on the field if the product does not care")
    return out


def twin_tally(tried: Tried) -> str:
    bits = [f"{tried.twins_played} pairs played", f"{tried.twins_distinguished} skipped because the model distinguished them"]
    if tried.twins_ignored:
        bits.append(f"{tried.twins_ignored} skipped as declared indifferent")
    bits.append(f"{len(tried.underspecified)} underspecified")
    if tried.known:
        bits.append(f"{len(tried.known)} known")
    return "twins: " + ", ".join(bits)


def report(service: Service[Any], results: list[JourneyResult], out: str, order: str = "declared",
           found: list[tuple[type, Any]] | None = None, complete: bool = True, played: Played | None = None,
           tried: Tried | None = None, kept: list[str] | None = None, data: str = "", parity: Parity | None = None) -> None:
    os.makedirs(out, exist_ok=True)
    lines = [f"# {service.name}", "", f"{tally(results)}.",
             "", f"Journeys taken in {order} order on one long-lived account.", ""]
    if data:
        lines += [data, ""]
    lines += section(results, found or [], complete)
    dependencies = Gating.section()
    dependencies[-1:-1] = [f"- {line}" for line in [*Calling.lines(), *Deliveries.stream_lines(service)]]
    lines += dependencies
    needing = Calling.needing([r.skipped for r in results if r.skipped])
    if needing:
        lines += [f"## {needing[0]}", "", *(line.strip() for line in needing[1:]), ""]
    for result in results:
        lines.append(f"## {result.verdict} {result.journey.title()}")
        lines.append("")
        lines.append(result.journey.story())
        lines.append("")
        lines.append("| # | step | model | reduced to | app | listed afterwards |")
        lines.append("|---|---|---|---|---|---|")
        for n, step in enumerate(result.steps, 1):
            listed = "<br>".join(str(r) for r in step.app_rows) or "(empty)"
            mark = " (known defect)" if step.known is not None else " (skipped)" if step.skipped else "" if step.ok else " ❌"
            model = step.model if step.model is not None else ""
            app = step.app if step.app is not None else ""
            lines.append(f"| {n} | {step.text} | {model} | {step.trace} | {app}{mark} | {listed} |")
            if step.note:
                lines.append(f"| | | | | {step.note} | |")
            if step.reads:
                lines.append(f"| | | | | flag reads: {'; '.join(step.reads)} | |")
            if step.requests:
                lines.append(f"| | | | | requests: {'; '.join(step.requests)} | |")
        lines.append("")
        lines.append("The model at the end:")
        lines.append("")
        lines.append("```")
        lines.append(result.state)
        lines.append("```")
        lines.append("")
    if played is not None:
        said = video_lines(results, played)
        if said:
            lines += ["## Videos", "", *said[1:], ""]
    if played is not None and played.cells:
        lines += ["## The state table played", "", "| cell | verdict | model / app |", "|---|---|---|"]
        for c in played.cells:
            lines.append(f"| {c.text} | {c.verdict}{' ' + c.why if c.why else ''}{' ' + c.note if c.note else ''} | {c.outcome} |")
        lines.append("")
        gated = refused_by_state(played)
        if gated:
            lines += ["## Refused by the scene", "", ("The app refused these cells and took the same action in another scene. "
                      "Judge whether what the scene stored should refuse it."), "", *(f"- {g}" for g in gated), ""]
        lines += declared_section(parity)
    if tried is not None and tried.sent:
        lines += ["## The input classes sent", "", "| input | verdict | model / app |", "|---|---|---|"]
        for s in tried.sent:
            lines.append(f"| {s.text} | {s.verdict}{' ' + s.note if s.note else ''} | {s.outcome} |")
        lines.append("")
    if tried is not None and tried.twins:
        lines += ["## The twins played", "", twin_tally(tried) + ".", ""]
        if tried.known:
            lines += ["## Underspecified and registered", "", *(f"- {t.text}: {t.values}" for t in tried.known), ""]
        said = underspecified_lines(tried)
        if said:
            lines += ["## Underspecified", "", *said[1:], ""]
    if kept:
        lines += ["## " + kept[0], "", *kept[1:], ""]
    with open(os.path.join(out, f"{service.name}.md"), "w") as f:
        f.write("\n".join(lines))


def video_note(video: str, at: float | None, shot: str = "") -> str:
    """Where to look in the recording of a step: the file and the clock a player shows."""
    from ostler.qa.report import video_clock

    if not video:
        return ""
    return f"\n      video: {video}" + (f" at {video_clock(at)}" if at is not None else "") + (f"\n      screenshot: {shot}" if shot else "")


def video_lines(results: list[JourneyResult], played: Played) -> list[str]:
    """Each failed or known step of a journey or cell that kept a video, with the video and the offset in it."""
    from ostler.qa.report import video_clock

    out: list[str] = []
    for result in results:
        for step in result.steps:
            if result.video and (not step.ok or step.known is not None):
                out.append(f"- {result.journey.title()}: {step.text}: {video_clock(step.at or 0.0)} of {result.video}" + (f", screenshot {step.shot}" if step.shot else ""))
    for cell in played.cells:
        if cell.video and (not cell.ok or cell.known is not None):
            out.append(f"- {cell.text}: {video_clock(cell.at or 0.0)} of {cell.video}")
    return ["Videos"] + out if out else []


def _package_dir(args: argparse.Namespace) -> str:
    return os.path.dirname(importlib.import_module(args.service).__file__ or "")


def traced(service: Service[Any], args: argparse.Namespace) -> Any | None:
    """What changed in the app since the book was last verified, or None where the service declares no app."""
    if service.app is None:
        print(f"{service.name} declares no app")
        return None
    since = getattr(args, "since", None)
    story = getattr(args, "story", None)
    if not story:
        return stale(service, args.app, _package_dir(args), since)
    window = story_window(args.app, story, since, service.app.roots)
    if window is None:
        print(f"no commit reachable from HEAD{f' after {since}' if since else ''} in {args.app} carries the trailer 'Story: {story}'")
        return None
    return stale(service, args.app, _package_dir(args), since, window=window)


def cmd_stale(service: Service[Any], args: argparse.Namespace) -> int:
    if service.documentation is not None:
        print(no_code(service))
        return 0
    found = traced(service, args)
    if found is None:
        return 2
    if found.verified is None:
        print("not verified: write the commit with 'verified'")
        return 2
    since = getattr(args, "since", None)
    if found.story:
        print(f"story {found.story}: {len(found.commits)} commit(s) after {found.verified}, app at {found.head}")
    else:
        print(f"{'since' if since else 'verified at'} {found.verified}, app at {found.head}")
    print("\n## Stale elements")
    for element, paths in found.stale.items():
        for path, commits in paths.items():
            coarse = " (file level)" if (element, path) in found.coarse else ""
            print(f"- {element}: {path} ({len(commits)} commits: {', '.join(commits)}){coarse}")
    print("\n## Changed files no element names")
    for path, commits in found.unnamed.items():
        print(f"- {path} ({len(commits)} commits: {', '.join(commits)})")
    print("\n## Changed functions no element names")
    for path, functions in found.functions.items():
        for function, commits in functions.items():
            print(f"- {path}::{function} ({len(commits)} commits: {', '.join(commits)})")
    print("\n## Changed beside the named symbols, functions not told apart")
    for path, (commits, names) in found.beside.items():
        print(f"- {path} ({len(commits)} commits: {', '.join(commits)}) named by {', '.join(names)}")
    print("\n## Pointers to files that no longer exist")
    for element, path in found.missing:
        print(f"- {element}: {path}")
    for pointer in found.untraced:
        print(f"not traced: {pointer}")
    touched = [*found.stale, *(n for _, names in found.beside.values() for n in names)]
    print("\n## Decisions touching stale elements")
    for d in load_decisions(args.service):
        for element in d.elements:
            if element in touched:
                print(f"- {d.slug} (story {d.story}) via {element}")
                break
    if found.stale or found.open or found.beside:
        return 1
    print("\nnothing stale")
    return 0


def cmd_affected(service: Service[Any], args: argparse.Namespace) -> int:
    if service.documentation is not None:
        print(no_code(service))
        return 0
    return affected(service, args.service, args.app, args.since, _package_dir(args), args.out, args.story)


def cmd_missing(service: Service[Any], args: argparse.Namespace) -> int:
    if service.documentation is not None:
        print(no_code(service))
        return 0
    if service.app is None:
        print(f'{service.name} declares no app: give Service app=App(roots=(...), verified="VERIFIED")')
        return 2
    found = missing_files(service, args.app, tuple(args.under))
    if not found.total:
        print(f"no tracked file under {', '.join(args.under or service.app.roots)} in {args.app}: name a folder of the app that git tracks")
        return 2
    print("## What the book names")
    for path, namers in found.named.items():
        print(f"- {path}: " + ", ".join(f"{name} ({kind})" for name, kind in namers))
    print("\n## Files no element names")
    for path in found.unnamed:
        print(f"- {path}")
    print("\n## Left out by the book")
    for pattern, paths in found.left_out.items():
        print(f"- {pattern}: {len(paths)} files")
        if args.files:
            for path in paths:
                print(f"    {path}")
    calls = sum(len(c) for c in found.calls.values())
    if calls:
        print("\n## Calls a contract lists that no element declares")
        for path, listed in found.calls.items():
            for call in listed:
                print(f"- {path}: {call.name}" + (f" ({STREAMING[call.kind]})" if call.kind else ""))
    sent = unemitted(service, args.app)
    if sent.unread or sent.found:
        print("\n## Publishes no action emits")
        if sent.unread:
            print(f"- not read: {sent.unread}")
        for publish in sent.found:
            print(f"- {publish.path}::{publish.symbol} sends through {publish.via}")
        print("  model each as an Event the action that runs it emits, with that function in the action's source, "
              "or leave it out with an ignore pattern `<path>::<Type.method>`")
    flagged = unnamed_flags(service, args.app)
    for line in flag_sections(service, args.app, flagged):
        print(line)
    declared, differing = [], []
    try:
        undecided = gaps(service, args.app)
        declared, differing = endpoint_findings(service, args.app)
    except ParserMissing:
        undecided = []
        print("\n## Decisions not read\n- install the decisions extra: `pip install 'ostler[decisions]'`")
    for line in gap_lines(undecided) + endpoint_lines(declared, differing):
        print(line)
    quiet = untapped(service)
    if quiet:
        print("\n## Events no environment taps")
        print(f"- {', '.join(quiet)}: give an environment a delivery that taps the bus, or no play sees them emitted")
    closing = f"\n{len(found.unnamed)} of {found.total} files are in no element and under no ignore pattern"
    if calls:
        closing += f", and {calls} {'call a contract lists is' if calls == 1 else 'calls a contract lists are'} declared by no element"
    if sent.found:
        closing += f", and {len(sent.found)} {'function publishes' if len(sent.found) == 1 else 'functions publish'} with no action emitting"
    if flagged:
        closing += f", and {len(flagged)} flag {'read is' if len(flagged) == 1 else 'reads are'} named by no dependency"
    if undecided:
        closing += f", and {len(undecided)} {'input' if len(undecided) == 1 else 'inputs'} a screen decides on {'is' if len(undecided) == 1 else 'are'} read by no condition"
    print(closing)
    if found.unnamed or calls or sent.found or sent.unread or quiet or flagged:
        return 1
    print("nothing missing")
    return 0


def cmd_verified(service: Service[Any], args: argparse.Namespace) -> int:
    if service.documentation is not None:
        print(f"not stamped: {service.name} describes an outside system")
        return 0
    found = traced(service, args)
    if found is None or service.app is None:
        return 2
    story = getattr(args, "story", None)
    if found.open:
        if story:
            print("not verified: name or ignore every file and function the story's commits changed, and fix every missing pointer; `stale --story` lists them")
        else:
            print("not verified: name or ignore every changed file and function, and fix every missing pointer; `stale` lists them")
        return 1
    if story:
        rest = stale(service, args.app, _package_dir(args))
        if rest.open:
            left = len(rest.unnamed) + sum(len(v) for v in rest.functions.values())
            print(f"not stamped: the change of story {story} is named, and other commits since {rest.verified} left {left} changed file(s) or function(s) no element names; `stale` lists them")
            return 0
    head = head_of(args.app)
    with open(os.path.join(_package_dir(args), service.app.verified), "w") as f:
        f.write(head + "\n")
    print(head)
    return 0


COMMANDS = {"stale": cmd_stale, "affected": cmd_affected, "missing": cmd_missing, "cells": cmd_cells, "decisions": cmd_decisions, "verified": cmd_verified, "check": cmd_check, "explore": cmd_explore, "search": cmd_search, "index": cmd_index, "explain": cmd_explain, "system": cmd_system, "run": cmd_run, "walk": cmd_walk, "endpoints": cmd_endpoints, "screens": cmd_screens, "matrix": cmd_matrix,
            "denied": cmd_denied, "plan": cmd_plan, "graph": cmd_graph}


def _surface(service: Service[Any], environment: Environment) -> Surface:
    surface = RunStandIn.point(service, environment, service.surface(environment))
    _speak(service, surface)
    if callable(follow := getattr(surface, "follow", None)):
        follow(service.watch)
    return surface


def _speak(service: Service[Any], surface: Surface, lang: str = "") -> None:
    speak = getattr(surface, "set_lang", None)
    if callable(speak):
        speak(lang or service.language)


def _today(surface: Surface) -> date:
    tell = getattr(surface, "today", None)
    told = tell() if callable(tell) else None
    return told if isinstance(told, date) else date.today()


if __name__ == "__main__":
    sys.exit(main())
