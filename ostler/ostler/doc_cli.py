"""CLI subcommands for bookkeeping-first Markdown CRUD (`ostler manual|feature|system|mockup`)."""

from __future__ import annotations

import argparse
import json
import sys

from ostler import doc_crud, milestone_registry
from ostler.model import Graph


def _read_stdin_body(*, required: bool) -> str | None:
    if sys.stdin.isatty():
        if required:
            return None
        return None
    data = sys.stdin.read()
    return data if data.strip() else ("" if required else None)


def _split_csv(values: list[str] | None) -> list[str] | None:
    if values is None:
        return None
    out: list[str] = []
    for raw in values:
        for item in raw.split(","):
            if cleaned := item.strip():
                out.append(cleaned)
    return out


def register_doc_parsers(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Attach `manual`, `feature`, `system`, and `mockup` subcommands to *sub*."""
    man = sub.add_parser("manual", help="create or edit folder-per-manual markdown (body via stdin)")
    mans = man.add_subparsers(dest="doc_op", required=True)
    for op in ("create", "edit"):
        p = mans.add_parser(op)
        p.add_argument("slug", help="manual folder slug (writes manuals/<slug>/<version>.md)")
        p.add_argument("--version", default="manual", help="filename stem inside manuals/<slug>/ (default: manual)")
        p.add_argument("--services", action="append", default=None, help="comma-separated service book names")
        p.add_argument("--milestone", default="", help="register this manual in milestone.md")
        p.add_argument("--expires-when-done", default="", dest="expires_when_done")
        p.add_argument("--replaced-by", default="", dest="replaced_by")
        p.add_argument("--clear-expiry", action="store_true", dest="clear_expiry")
        p.add_argument("--json", action="store_true")

    feat = sub.add_parser("feature", help="create or edit folder-per-page product feature markdown (body via stdin)")
    feats = feat.add_subparsers(dest="doc_op", required=True)
    for op in ("create", "edit"):
        p = feats.add_parser(op)
        p.add_argument(
            "path",
            help="slug path under products/<product>/features/ (writes features/<path>/<version>.md; nested paths allowed)",
        )
        p.add_argument("--version", default="page", help="filename stem inside features/<path>/ (default: page)")
        p.add_argument("--title", default="")
        p.add_argument("--milestone", default="", help="register this feature page in milestone.md")
        p.add_argument("--expires-when-done", default="", dest="expires_when_done")
        p.add_argument("--replaced-by", default="", dest="replaced_by")
        p.add_argument("--clear-expiry", action="store_true", dest="clear_expiry")
        p.add_argument("--json", action="store_true")

    sys_p = sub.add_parser("system", help="create or edit system design markdown under services/<repo>/systems/ (body via stdin)")
    sys_s = sys_p.add_subparsers(dest="doc_op", required=True)
    for op in ("create", "edit"):
        p = sys_s.add_parser(op)
        p.add_argument("path", help="path under services/<repo>/systems/, e.g. yenta/matchmaking/matching-engine")
        p.add_argument("--milestone", default="", help="register this system page in milestone.md")
        p.add_argument("--json", action="store_true")

    mock = sub.add_parser("mockup", help="initialize, tag expiry on, or register folder-per-mockup HTML files")
    mocks = mock.add_subparsers(dest="doc_op", required=True)
    mi = mocks.add_parser("init")
    mi.add_argument("slug", help="mockup folder slug (creates mockups/<slug>/<version>.html)")
    mi.add_argument("--version", default="mockup")
    mi.add_argument("--title", default="")
    mi.add_argument("--milestone", default="")
    mi.add_argument("--expires-when-done", default="", dest="expires_when_done")
    mi.add_argument("--replaced-by", default="", dest="replaced_by")
    mi.add_argument("--json", action="store_true")

    me = mocks.add_parser("set-expiry")
    me.add_argument("slug")
    me.add_argument("--version", default="mockup")
    me.add_argument("--expires-when-done", default="", dest="expires_when_done")
    me.add_argument("--replaced-by", default="", dest="replaced_by")
    me.add_argument("--clear", action="store_true")
    me.add_argument("--json", action="store_true")

    mr = mocks.add_parser("register")
    mr.add_argument("slug")
    mr.add_argument("--version", default="mockup")
    mr.add_argument("--milestone", required=True)
    mr.add_argument("--json", action="store_true")

    st = sub.add_parser("story", help="edit story prose (via stdin) and delivers/services/lines frontmatter")
    sts = st.add_subparsers(dest="doc_op", required=True)
    ste = sts.add_parser("edit")
    ste.add_argument("story", help="story id or slug")
    ste.add_argument("--title", default="")
    ste.add_argument("--delivers", action="append", default=None, help="repeatable delivers claim")
    ste.add_argument("--services", action="append", default=None, help="comma-separated service book names")
    ste.add_argument("--lines", action="append", default=None, help="comma-separated request lines (e.g. R1,R2)")
    ste.add_argument("--json", action="store_true")


def _emit(res: doc_crud.DocResult | milestone_registry.RegistryResult, *, as_json: bool) -> int:
    if as_json:
        sys.stdout.write(json.dumps(res.to_dict(), indent=2) + "\n")
    else:
        prefix = "ok" if res.ok else "error"
        sys.stdout.write(f"{prefix}: {res.message}\n")
        for err in res.errors:
            sys.stdout.write(f"  - {err}\n")
    return 0 if res.ok else 1


def dispatch_doc(graph: Graph, args: argparse.Namespace) -> int:
    """Execute `ostler manual|feature|system|mockup`."""
    cmd = args.command
    as_json = bool(getattr(args, "json", False))

    if cmd == "manual":
        create_only = args.doc_op == "create"
        body = _read_stdin_body(required=create_only)
        if create_only and not body:
            return _emit(doc_crud.DocResult(False, "pipe full manual markdown body on stdin"), as_json=as_json)
        res = doc_crud.write_manual(
            graph,
            args.slug,
            body=body,
            version=args.version,
            services=_split_csv(args.services),
            milestone=args.milestone,
            expires_when_done=args.expires_when_done,
            replaced_by=args.replaced_by,
            clear_expiry=args.clear_expiry,
            create_only=create_only,
        )
        return _emit(res, as_json=as_json)

    if cmd == "feature":
        create_only = args.doc_op == "create"
        body = _read_stdin_body(required=create_only)
        if create_only and not body:
            return _emit(doc_crud.DocResult(False, "pipe full feature markdown body on stdin"), as_json=as_json)
        res = doc_crud.write_feature(
            graph,
            args.path,
            body=body,
            version=args.version,
            title=args.title,
            milestone=args.milestone,
            expires_when_done=args.expires_when_done,
            replaced_by=args.replaced_by,
            clear_expiry=args.clear_expiry,
            create_only=create_only,
        )
        return _emit(res, as_json=as_json)

    if cmd == "system":
        create_only = args.doc_op == "create"
        body = _read_stdin_body(required=True)
        if not body:
            return _emit(doc_crud.DocResult(False, "pipe full system design markdown body on stdin"), as_json=as_json)
        res = doc_crud.write_system(
            graph,
            args.path,
            body=body,
            milestone=args.milestone,
            create_only=create_only,
        )
        return _emit(res, as_json=as_json)

    if cmd == "mockup":
        if args.doc_op == "init":
            res = doc_crud.init_mockup(
                graph,
                args.slug,
                version=args.version,
                title=args.title,
                milestone=args.milestone,
                expires_when_done=args.expires_when_done,
                replaced_by=args.replaced_by,
            )
            return _emit(res, as_json=as_json)
        if args.doc_op == "set-expiry":
            res = doc_crud.set_mockup_expiry(
                graph,
                args.slug,
                version=args.version,
                expires_when_done=args.expires_when_done,
                replaced_by=args.replaced_by,
                clear=args.clear,
            )
            return _emit(res, as_json=as_json)
        if args.doc_op == "register":
            res = milestone_registry.register_milestone_materials(
                graph,
                args.milestone,
                [f"mockups/{args.slug}/{args.version}.html"],
            )
            return _emit(res, as_json=as_json)

    if cmd == "story" and args.doc_op == "edit":
        body = _read_stdin_body(required=False)
        res = milestone_registry.update_story_doc(
            graph,
            args.story,
            body=body,
            title=args.title,
            delivers=list(args.delivers) if args.delivers is not None else None,
            services=_split_csv(args.services),
            lines=_split_csv(args.lines),
        )
        return _emit(res, as_json=as_json)

    return 2
