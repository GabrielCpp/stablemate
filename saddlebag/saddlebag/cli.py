"""saddlebag command-line entry point: argparse front end that builds a request, routes it and prints the reply; `exec`."""

from __future__ import annotations

import json
import os
import sys

from saddlebag.console import ask, emit, error

TYPE_CHECKING = False
if TYPE_CHECKING:
    import argparse
    from pathlib import Path

    from saddlebag import dotenv


class UsageError(Exception):
    """The command line is malformed. The message is the one line printed."""


def _check_tags(tags: list[str]) -> list[str]:
    from saddlebag.models import parse_tag

    for tag in tags:
        try:
            parse_tag(tag)
        except ValueError as exc:
            raise UsageError(str(exc)) from exc
    return tags


def _check_meta(items: list[str]) -> list[str]:
    from saddlebag.models import parse_meta

    for item in items:
        try:
            parse_meta(item)
        except ValueError as exc:
            raise UsageError(str(exc)) from exc
    return items


def _table(rows: list[list[str]], header: list[str]) -> None:
    widths = [max(len(row[i]) for row in [header, *rows]) for i in range(len(header))]
    for row in [header, *rows]:
        print("  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip())


def _pairs(raw: list[list[str]]) -> str:
    return ",".join(f"{k}={v}" for k, v in raw)


def cmd_serve(args: argparse.Namespace) -> int:
    from saddlebag import serving

    return serving.run(args)


def cmd_list(args: argparse.Namespace) -> int:
    reply = ask("list", {"tags": _check_tags(args.tag)})
    if isinstance(reply, int):
        return reply
    if args.json:
        emit(reply.result)
        return 0
    rows = [
        [s["name"], s["username"] or "", s["var"] or "", ",".join(s["fields"]), _pairs(s["tags"]), _pairs(sorted(s["metadata"].items())), s["description"] or ""]
        for s in reply.result["secrets"]
    ]
    _table(rows, ["NAME", "USERNAME", "VAR", "VALUES", "TAGS", "METADATA", "DESCRIPTION"])
    return 0


def cmd_tags(args: argparse.Namespace) -> int:
    reply = ask("tags", {"tags": _check_tags(args.tag)})
    if isinstance(reply, int):
        return reply
    for pair in reply.result["tags"]:
        print(f"{pair[0]}={pair[1]}")
    return 0


def cmd_create(args: argparse.Namespace) -> int:
    reply = ask(
        "create",
        {"name": args.name, "username": args.username, "description": args.description, "var": args.var, "tags": _check_tags(args.tag), "metadata": _check_meta(args.meta)},
    )
    if isinstance(reply, int):
        return reply
    if args.json:
        emit(reply.result)
    else:
        print(f"created {args.name}")
    return 0


def cmd_edit(args: argparse.Namespace) -> int:
    given = {key: value for key in ("username", "description", "var") if (value := getattr(args, key)) is not None}
    if not given:
        return error("give at least one of --username, --description or --var", 2)
    reply = ask("edit", {"name": args.name, **given})
    if isinstance(reply, int):
        return reply
    if args.json:
        emit(reply.result)
    else:
        print(f"edited {args.name}")
    return 0


def cmd_set(args: argparse.Namespace) -> int:
    value = sys.stdin.read().rstrip("\r\n")
    if not value.strip():
        return error("stdin gave an empty value", 2)
    reply = ask("set", {"name": args.name, "field": args.field, "value": value, "replace": args.replace})
    if isinstance(reply, int):
        return reply
    if "public" in reply.result:
        print(f"{'already kept' if reply.result['already'] else 'kept'} in the {reply.result['store']}: {reply.result['public']}")
        return 0
    print(f"stored {reply.result['characters']} characters as {args.name} {args.field}")
    return 0


def cmd_unset(args: argparse.Namespace) -> int:
    from saddlebag.models import SSH_KEY

    reply = ask("unset", {"name": args.name, "field": args.field})
    if isinstance(reply, int):
        return reply
    where = f" from the {reply.result['store']}" if args.field == SSH_KEY else ""
    print(f"cleared {args.field} of {args.name}{where}")
    return 0


def cmd_remove(args: argparse.Namespace) -> int:
    reply = ask("remove", {"name": args.name})
    if isinstance(reply, int):
        return reply
    print(f"removed {args.name}")
    return 0


def cmd_tag(args: argparse.Namespace) -> int:
    reply = ask(args.command_name, {"name": args.name, "tags": _check_tags(args.tags)})
    if isinstance(reply, int):
        return reply
    print(f"{'tagged' if args.command_name == 'tag' else 'untagged'} {args.name}")
    return 0


def cmd_meta(args: argparse.Namespace) -> int:
    reply = ask("meta", {"name": args.name, "metadata": _check_meta(args.items)})
    if isinstance(reply, int):
        return reply
    print(f"updated metadata of {args.name}")
    return 0


def cmd_unmeta(args: argparse.Namespace) -> int:
    reply = ask("unmeta", {"name": args.name, "keys": args.keys})
    if isinstance(reply, int):
        return reply
    print(f"dropped metadata of {args.name}")
    return 0


def cmd_fill(args: argparse.Namespace) -> int:
    reply = ask(
        "fill",
        {
            "name": args.name,
            "field": args.field,
            "selector": args.selector,
            "url_contains": args.url_contains,
            "cdp": args.cdp,
            "min_seconds": args.min_seconds,
        },
    )
    if isinstance(reply, int):
        return reply
    if args.json:
        emit(reply.result)
        return 0
    extra = f", valid for {reply.result['valid_for_seconds']}s" if "valid_for_seconds" in reply.result else ""
    print(f"filled {reply.result['characters']} characters into {args.selector} on {reply.result['url']}{extra}")
    return 0


def cmd_type(args: argparse.Namespace) -> int:
    reply = ask("type", {"name": args.name, "field": args.field, "device": args.device, "min_seconds": args.min_seconds})
    if isinstance(reply, int):
        return reply
    if args.json:
        emit(reply.result)
        return 0
    extra = f", valid for {reply.result['valid_for_seconds']}s" if "valid_for_seconds" in reply.result else ""
    target = reply.result["resource_id"] or reply.result["package"]
    print(f"typed {reply.result['characters']} characters into {target} on {reply.result['device']}{extra}")
    return 0


def _binding(text: str) -> dict[str, object]:
    var, sep, source = text.partition("=")
    name, _, field = source.partition(".")
    if not sep or not var or not name:
        raise ValueError(f"invalid --env {text!r}: expected VAR=NAME or VAR=NAME[.field|.meta.key]")
    return {"var": var, "name": name, "field": field or "password"}


def cmd_exec(args: argparse.Namespace) -> int:
    from saddlebag import redact

    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        return error("exec needs a command after --", 2)
    if not args.tag and not args.env:
        return error("exec needs at least one --tag or --env", 2)
    try:
        bindings = [_binding(text) for text in args.env]
    except ValueError as exc:
        return error(str(exc), 2)
    tags = _check_tags(args.tag)
    reply = ask("env", {"tags": tags, "bindings": bindings})
    if isinstance(reply, int):
        return reply
    values = reply.result.get("values")
    if not isinstance(values, dict):
        return error("the reply carried no environment", 1)
    env = {**os.environ, **values}
    plain = {binding["var"] for binding in bindings if binding["field"] == "username" or str(binding["field"]).startswith("meta.")}
    hidden = {str(var): str(value) for var, value in values.items() if var not in plain and value}
    masked = [value for value in hidden.values() if len(value) >= redact.MIN_LENGTH]
    terminal = _on_terminal()
    if not terminal:
        for var in sorted(var for var, value in hidden.items() if len(value) < redact.MIN_LENGTH):
            print(f"warning: {var} is shorter than {redact.MIN_LENGTH} characters; exec does not mask it in the output", file=sys.stderr)
    try:
        if terminal or not masked:
            os.execvpe(command[0], command, env)
            return 0
        return redact.relay(command, env, masked)
    except OSError as exc:
        return error(f"cannot run {command[0]}: {exc.strerror or exc}", 127)


def _on_terminal() -> bool:
    return sys.stdout.isatty() and sys.stderr.isatty()


def _read_dotenv(path: Path) -> list[dotenv.Line] | int:
    from saddlebag import dotenv

    try:
        return dotenv.parse(sys.stdin.read() if str(path) == "-" else path.read_text())
    except OSError as exc:
        return error(f"cannot read {path}: {exc.strerror or exc}", 1)


def _classified(path: Path) -> tuple[list[dotenv.Line], list[dict[str, object]]] | int:
    lines = _read_dotenv(path)
    if isinstance(lines, int):
        return lines
    entries = [{"key": line.key, "value": line.value or ""} for line in lines if line.key is not None]
    reply = ask("classify", {"entries": entries})
    if isinstance(reply, int):
        return reply
    return lines, reply.result["verdicts"]


def cmd_env(args: argparse.Namespace) -> int:
    from saddlebag import dotenv

    found = _classified(args.file)
    if isinstance(found, int):
        return found
    lines, verdicts = found
    keyed = iter(verdicts)
    if args.env_command == "show":
        masked = 0
        for line in lines:
            if line.key is not None and next(keyed)["secret"]:
                masked += 1
                print(dotenv.mask(line))
            else:
                print(line.raw)
        print(f"masked {masked} of {sum(1 for line in lines if line.key is not None)} values")
    elif args.env_command == "keys":
        for verdict in verdicts:
            print(f"{verdict['key']}  (secret: {verdict['rule']})" if verdict["secret"] else verdict["key"])
    elif args.json:
        emit({"file": str(args.file), "verdicts": verdicts})
    else:
        for verdict in verdicts:
            print(f"{verdict['key']}\tsecret:{verdict['rule']}" if verdict["secret"] else f"{verdict['key']}\tliteral")
    return 0


def cmd_env_set(args: argparse.Namespace) -> int:
    from saddlebag import dotenv
    from saddlebag._vendor.stablemate_core.dotenv import assignment

    key, value, path = args.key, args.value, args.file
    if assignment(f"{key}=") != (key, ""):
        return error(f"{key!r} is not a dotenv key", 2)
    try:
        dotenv.quote(value)
    except ValueError as exc:
        return error(f"cannot write {key}: {exc}", 2)
    try:
        text = path.read_text()
    except OSError as exc:
        return error(f"cannot read {path}: {exc.strerror or exc}", 1)
    current = [{"key": key, "value": line.value or ""} for line in dotenv.parse(text) if line.key == key]
    reply = ask("classify", {"entries": [*current, {"key": key, "value": value}]})
    if isinstance(reply, int):
        return reply
    rule = next((verdict["rule"] for verdict in reply.result["verdicts"] if verdict["secret"]), None)
    if rule is not None:
        return error(
            f"{key} is secret ({rule}); env set writes literals only. Store it with `saddlebag secret` and run its consumer under `saddlebag exec --env {key}=NAME`, or ask the operator to edit {path}",
            2,
        )
    updated, found = dotenv.assign(text, key, value)
    try:
        path.write_text(updated)
    except OSError as exc:
        return error(f"cannot write {path}: {exc.strerror or exc}", 1)
    print(f"{'set' if found else 'added'} {key} in {path}")
    return 0


def cmd_env_import(args: argparse.Namespace) -> int:
    from saddlebag.models import validate_name

    keys = [key.strip() for key in args.keys.split(",") if key.strip()]
    if not keys:
        return error("--keys names no key", 2)
    if len(set(keys)) != len(keys):
        return error("--keys names a key twice", 2)
    lines = _read_dotenv(args.file)
    if isinstance(lines, int):
        return lines
    values = {line.key: line.value or "" for line in lines if line.key is not None}
    for key in keys:
        if key not in values:
            return error(f"{args.file} has no {key}", 2)
        if not values[key]:
            return error(f"{key} has an empty value in {args.file}", 2)
    names: dict[str, str] = {}
    for key in keys:
        name = args.prefix + key.lower().replace("_", "-")
        try:
            validate_name(name)
        except ValueError:
            return error(f"{key} does not make a valid secret name ({name!r})", 2)
        names[key] = name
    tags = _check_tags(args.tag)
    stored: list[dict[str, str]] = []
    for key in keys:
        name = names[key]
        created = ask("create", {"name": name, "username": None, "description": None, "var": key, "tags": tags, "metadata": []})
        if isinstance(created, int):
            return created
        written = ask("set", {"name": name, "field": "password", "value": values[key]})
        if isinstance(written, int):
            return written
        stored.append({"key": key, "name": name})
        if not args.json:
            print(f"stored {key} as {name}")
    if args.json:
        emit({"file": str(args.file), "stored": stored})
    return 0


def _operator_present() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _confirmed(question: str) -> bool:
    sys.stdout.write(f"{question} [y/N] ")
    sys.stdout.flush()
    return sys.stdin.readline().strip().lower() in ("y", "yes")


def cmd_export(args: argparse.Namespace) -> int:
    from saddlebag import transfer
    from saddlebag.models import SSH_KEY

    path: Path = args.file
    if not path.name.endswith(transfer.SUFFIX):
        return error(f"an export file's name ends in {transfer.SUFFIX}, so the guard keeps agents out of it: {path}", 2)
    if not _operator_present():
        return error("export writes every secret in plaintext, so it runs only from a terminal a person answers", 2)
    if os.path.lexists(path):
        return error(f"{path} exists; export never replaces a file", 1)
    listed = ask("list", {"tags": []})
    if isinstance(listed, int):
        return listed
    held = listed.result.get("secrets") or []
    keys = sum(SSH_KEY in secret["fields"] for secret in held)
    counted = f"{len(held)} secrets" + (f" and {keys} SSH key{'s' if keys > 1 else ''}" if keys else "")
    if not _confirmed(f"Write {counted} with their values in plaintext to {path}?"):
        return error("export cancelled", 1)
    reply = ask("export")
    if isinstance(reply, int):
        return reply
    payload = reply.result.get("document")
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except OSError as exc:
        return error(f"cannot create {path}: {exc.strerror or exc}", 1)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(transfer.render(payload))
    print(f"exported {transfer.count(payload)} secrets to {path}")
    print(f"delete {path} as soon as it is imported")
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    try:
        text = args.file.read_text(encoding="utf-8")
    except OSError as exc:
        return error(f"cannot read {args.file}: {exc.strerror or exc}", 1)
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        return error(f"{args.file} is not JSON: {exc.msg} at line {exc.lineno} column {exc.colno}", 2)
    reply = ask("import", {"document": payload, "replace": args.replace})
    if isinstance(reply, int):
        return reply
    names = reply.result.get("imported") or []
    if args.json:
        emit({"file": str(args.file), "imported": names})
    else:
        for name in names:
            print(f"imported {name}")
        print(f"delete {args.file}: it holds every value in plaintext")
    return 0


def cmd_guard(args: argparse.Namespace) -> int:
    from saddlebag import guard

    if args.hook:
        return guard.hook()
    if args.guard_command != "install":
        return error("guard needs --hook or the install subcommand", 2)
    try:
        path = guard.install("user" if args.user else "project")
    except (OSError, ValueError) as exc:
        return error(f"cannot install the guard: {exc}", 1)
    print(f"installed PreToolUse guard in {path}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    from saddlebag import diagnosis

    return diagnosis.run(args)


def _tag_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--tag", action="append", default=[], metavar="K=V", help="match secrets carrying this tag; repeatable")


def cmd_device(args: argparse.Namespace) -> int:
    from saddlebag.devices import commands
    from saddlebag.devices.places import DeviceError

    try:
        if args.device_command == "add":
            commands.add(args.host, args.source)
        else:
            commands.remove(args.host, lost=args.lost)
    except DeviceError as exc:
        return error(str(exc), 1)
    return 0


def build_parser() -> argparse.ArgumentParser:
    import argparse
    from importlib.metadata import version as _pkg_version
    from pathlib import Path

    from saddlebag import browser
    from saddlebag.models import FIELDS, STORED_FIELDS

    p = argparse.ArgumentParser(prog="saddlebag", description="Fill secrets into browsers and commands without printing them.")
    p.add_argument("--version", action="version", version=f"saddlebag {_pkg_version('stablemate-saddlebag')}")
    p.add_argument("-v", "--verbose", action="store_true", help="debug logging on stderr")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("serve", help="run the daemon; the Vault token comes from stdin, the OS keyring or a 0600 file")
    s.add_argument("--store", choices=("keyring", "vault"), help="also serve SSH keys, from this store")
    s.add_argument("--socket", type=Path, metavar="PATH", help="socket to listen on")
    s.add_argument("--vault-addr", metavar="URL", help="Vault address (default $VAULT_ADDR)")
    s.add_argument("--cdp", default=browser.DEFAULT_ENDPOINT, metavar="URL", help="DevTools endpoint, loopback only")
    s.add_argument(
        "--keep-token",
        action="store_true",
        help="read a Vault token from stdin, store it in the OS keyring for later `serve` runs, and exit",
    )
    s.set_defaults(func=cmd_serve)

    ls = sub.add_parser("list", help="list secrets and what they are for")
    _tag_option(ls)
    ls.add_argument("--json", action="store_true")
    ls.set_defaults(func=cmd_list)

    tg = sub.add_parser("tags", help="list the distinct tags of the matching secrets")
    _tag_option(tg)
    tg.set_defaults(func=cmd_tags)

    sec = sub.add_parser("secret", help="create and change secrets")
    ssub = sec.add_subparsers(dest="secret_command", required=True)
    c = ssub.add_parser("create", help="create a secret with no value yet")
    c.add_argument("name")
    c.add_argument("--username")
    c.add_argument("--description")
    c.add_argument("--var", help="environment variable `exec` fills with the password")
    c.add_argument("--tag", action="append", default=[], metavar="K=V")
    c.add_argument("--meta", action="append", default=[], metavar="K=V", help="printable metadata; repeatable")
    c.add_argument("--json", action="store_true")
    c.set_defaults(func=cmd_create)
    ed = ssub.add_parser("edit", help="change a secret's username, description or var; an empty value clears it")
    ed.add_argument("name")
    ed.add_argument("--username")
    ed.add_argument("--description")
    ed.add_argument("--var", help="environment variable `exec` fills with the password")
    ed.add_argument("--json", action="store_true")
    ed.set_defaults(func=cmd_edit)
    st = ssub.add_parser("set", help="store a value read from stdin")
    st.add_argument("name")
    st.add_argument("--field", choices=STORED_FIELDS, default="password")
    st.add_argument("--replace", action="store_true", help="put this SSH key in the place of the kept one")
    st.set_defaults(func=cmd_set)
    us = ssub.add_parser("unset", help="forget a stored value")
    us.add_argument("name")
    us.add_argument("--field", choices=STORED_FIELDS, required=True)
    us.set_defaults(func=cmd_unset)
    rm = ssub.add_parser("remove", help="delete a secret and every version")
    rm.add_argument("name")
    rm.set_defaults(func=cmd_remove)
    for verb in ("tag", "untag"):
        t = ssub.add_parser(verb, help=f"{verb} a secret")
        t.add_argument("name")
        t.add_argument("tags", nargs="+", metavar="K=V")
        t.set_defaults(func=cmd_tag, command_name=verb)

    me = ssub.add_parser("meta", help="add or overwrite metadata")
    me.add_argument("name")
    me.add_argument("items", nargs="+", metavar="K=V")
    me.set_defaults(func=cmd_meta)
    um = ssub.add_parser("unmeta", help="drop metadata keys")
    um.add_argument("name")
    um.add_argument("keys", nargs="+", metavar="KEY")
    um.set_defaults(func=cmd_unmeta)

    f = sub.add_parser("fill", help="type a value into a browser field over CDP")
    f.add_argument("name")
    f.add_argument("--field", default="password", metavar="FIELD", help=f"{', '.join(FIELDS)} or meta.KEY")
    f.add_argument("--selector", required=True, metavar="CSS")
    f.add_argument("--url-contains", metavar="TEXT")
    f.add_argument("--cdp", metavar="URL", help="DevTools endpoint, loopback only (default: the daemon's)")
    f.add_argument("--min-seconds", type=int, default=5, metavar="N")
    f.add_argument("--json", action="store_true")
    f.set_defaults(func=cmd_fill)

    y = sub.add_parser("type", help="type a value into the focused field of an Android device over adb")
    y.add_argument("name")
    y.add_argument("--field", default="password", metavar="FIELD", help=f"{', '.join(FIELDS)} or meta.KEY")
    y.add_argument("--device", metavar="SERIAL", help="adb serial; required when more than one device is ready")
    y.add_argument("--min-seconds", type=int, default=5, metavar="N")
    y.add_argument("--json", action="store_true")
    y.set_defaults(func=cmd_type)

    e = sub.add_parser("exec", help="run a command with secrets in its environment")
    _tag_option(e)
    e.add_argument("--env", action="append", default=[], metavar="VAR=NAME[.field|.meta.KEY]")
    e.add_argument("command", nargs=argparse.REMAINDER, metavar="-- CMD")
    e.set_defaults(func=cmd_exec)

    ev = sub.add_parser("env", help="read or change a dotenv without exposing its secrets")
    esub = ev.add_subparsers(dest="env_command", required=True)
    for verb, text in (("show", "print FILE with secret values masked"), ("keys", "list FILE's keys, marking secret ones"), ("classify", "say which of FILE's keys are secret")):
        ep = esub.add_parser(verb, help=text)
        ep.add_argument("file", type=Path, metavar="FILE", help="a dotenv file, or - for stdin")
        if verb == "classify":
            ep.add_argument("--json", action="store_true")
        ep.set_defaults(func=cmd_env, json=False)
    ei = esub.add_parser("import", help="store FILE's chosen keys as secrets, one record per key")
    ei.add_argument("file", type=Path, metavar="FILE", help="a dotenv file, or - for stdin")
    ei.add_argument("--keys", required=True, metavar="KEY[,KEY...]", help="the keys to store")
    ei.add_argument("--tag", action="append", default=[], metavar="K=V", help="tag every record; repeatable")
    ei.add_argument("--prefix", default="", metavar="TEXT", help="put TEXT before each record name")
    ei.add_argument("--json", action="store_true")
    ei.set_defaults(func=cmd_env_import)
    es = esub.add_parser("set", help="assign VALUE to KEY in FILE when neither is secret")
    es.add_argument("file", type=Path, metavar="FILE", help="a dotenv file")
    es.add_argument("key", metavar="KEY")
    es.add_argument("value", metavar="VALUE")
    es.set_defaults(func=cmd_env_set)

    x = sub.add_parser("export", help="write every secret with its values to a plaintext JSON file; terminal only")
    x.add_argument("file", type=Path, metavar="FILE.saddlebag.json", help="a new file; it must not exist")
    x.set_defaults(func=cmd_export)

    im = sub.add_parser("import", help="load a JSON file written by export into the store")
    im.add_argument("file", type=Path, metavar="FILE", help="a file written by saddlebag export")
    im.add_argument("--replace", action="store_true", help="overwrite secrets whose names are already in the store")
    im.add_argument("--json", action="store_true")
    im.set_defaults(func=cmd_import)

    g = sub.add_parser("guard", help="refuse agent actions that would print a secret")
    g.add_argument("--hook", action="store_true", help="act as a Claude Code PreToolUse hook: payload on stdin")
    gsub = g.add_subparsers(dest="guard_command")
    gi = gsub.add_parser("install", help="register the guard in Claude Code's settings")
    scope = gi.add_mutually_exclusive_group(required=True)
    scope.add_argument("--user", action="store_true", help="edit ~/.claude/settings.json")
    scope.add_argument("--project", action="store_true", help="edit ./.claude/settings.json")
    g.set_defaults(func=cmd_guard)

    dv = sub.add_parser("device", help="set up your machines so agents on them log in to GitHub and to each other")
    dsub = dv.add_subparsers(dest="device_command", required=True)
    da = dsub.add_parser("add", help="set up a machine over SSH, or repair it: saddlebag, serve, the key from 1Password")
    which = da.add_mutually_exclusive_group(required=True)
    which.add_argument("host", nargs="?", metavar="HOST", help="a name from your SSH config, or user@address")
    which.add_argument("--here", action="store_true", help="set up this machine")
    da.add_argument("--from", dest="source", metavar="OP", help="op:// reference of the SSH key to use when 1Password holds several")
    dr = dsub.add_parser("remove", help="take the key off a machine and forget it")
    dr.add_argument("host", metavar="HOST")
    dr.add_argument("--lost", action="store_true", help="HOST is gone: put a new key everywhere else")
    dv.set_defaults(func=cmd_device)

    d = sub.add_parser("doctor", help="check the daemon, Vault and the stored values")
    d.add_argument("--json", action="store_true")
    d.set_defaults(func=cmd_doctor)
    return p


def main(argv: list[str] | None = None) -> None:
    from saddlebag._vendor.stablemate_core.cli_errors import ErrorRoute, run_cli

    if (sys.argv[1:] if argv is None else argv)[:2] == ["guard", "--hook"]:
        from saddlebag import guard

        raise SystemExit(guard.hook())
    import logging

    args = build_parser().parse_args(argv)
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(name)s %(levelname)s: %(message)s",
    )
    routes = (
        ErrorRoute(UsageError, 2, prefix="", format_error=lambda exc: (error(str(exc), 2), "")[1]),
    )
    raise SystemExit(run_cli(lambda: args.func(args), routes, interrupt_message=None))


if __name__ == "__main__":
    main()
