"""CLI subcommands for `ostler milestone` (`epics`, `set-source-items`, `check-split`, `impact`, `bind-product`)."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable

from pathlib import Path

from ostler import crud, ids as ids_mod, milestone_docs, milestone_split
from ostler._vendor.stablemate_core import books
from ostler.model import Graph


def register_milestone_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Attach the `milestone` subcommand tree to *sub*."""
    ml = sub.add_parser("milestone", help="manage milestones, split proofs, and amendment impact")
    mls = ml.add_subparsers(dest="op", required=True)

    mlss = mls.add_parser("set-source-items")
    mlss.add_argument("name")
    mlss.add_argument("ids", nargs="+")

    mle = mls.add_parser(
        "epics",
        help="set a milestone's epics in coding order, stored by id, and rewrite its `## Epics` section",
    )
    mle.add_argument("name", help="the milestone, by folder name or id")
    mle.add_argument(
        "epics",
        nargs="*",
        help="each epic by id, folder or slug; none re-resolves the list the milestone holds",
    )

    mlcs = mls.add_parser(
        "check-split",
        help="mechanically verify that a milestone's stories cover every unit of `target/` with no collisions",
    )
    mlcs.add_argument("name", help="the milestone, by folder name or id")
    mlcs.add_argument("--final", action="store_true", help="also verify structural parity against promoted `products/<product>/`")
    mlcs.add_argument("--including-delivered", action="store_true", help="allow checking an already-delivered milestone")
    mlcs.add_argument("--json", action="store_true")

    mlcd = mls.add_parser(
        "check-docs",
        help="crawl markdown links from the root and verify every feature has a manual, product page, shape, and contract",
    )
    mlcd.add_argument("name", nargs="?", default="", help="the milestone, by folder name or id (omit when passing --root)")
    mlcd.add_argument("--root", default="", help="explicit root markdown file to crawl (e.g. services/<repo>/systems/<system>.md)")
    mlcd.add_argument("--json", action="store_true")

    mlim = mls.add_parser(
        "impact",
        help="classify DONE and PENDING stories affected by amended `target/` units",
    )
    mlim.add_argument("name", help="the milestone, by folder name or id")
    mlim.add_argument("--changed", nargs="+", default=None, help="amended `target/...` unit identifiers")
    mlim.add_argument("--run-branch", default="", help="detect changed target units by diffing against this git branch")
    mlim.add_argument("--json", action="store_true")

    mlbp = mls.add_parser(
        "bind-product",
        help="write `services/<repo>/product.yml` from this repository's `agents.yml` `book.product`",
    )
    mlbp.add_argument("--json", action="store_true")


def dispatch_milestone(
    graph: Graph,
    args: argparse.Namespace,
    *,
    emit_result: Callable[..., int],
) -> int:
    """Execute one `ostler milestone <op>` command."""
    if args.op == "epics":
        return emit_result(crud.set_milestone_epics(graph, args.name, args.epics or None))
    if args.op == "set-source-items":
        return emit_result(
            crud.set_milestone_source_items(
                graph,
                args.name,
                [ids_mod.resolve(graph, item) for item in args.ids],
            )
        )
    if args.op == "check-split":
        report = milestone_split.check_split(
            graph,
            args.name,
            final=args.final,
            including_delivered=args.including_delivered,
        )
        if args.json:
            sys.stdout.write(json.dumps(report.to_dict(), indent=2) + "\n")
        else:
            status = "ok" if report.ok else f"FAIL ({len(report.errors)} error(s))"
            sys.stdout.write(
                f"{report.milestone}: {status} — {report.story_count} story(s), "
                f"{report.manual_steps} manual unit(s), {report.feature_sections} feature section(s), "
                f"{report.system_sections} system section(s), {report.mockup_units} mockup unit(s)\n"
            )
            for err in report.errors:
                sys.stdout.write(f"  - {err}\n")
            for note in report.drift:
                sys.stdout.write(f"  ~ {note}\n")
        return 0 if report.ok else 1
    if args.op == "check-docs":
        root_override = Path(args.root).resolve() if args.root else None
        if root_override is None and not args.name:
            sys.stdout.write("error: pass a milestone name or `--root <markdown-file>`\n")
            return 1
        report = milestone_docs.check_milestone_docs(graph, args.name, root_override=root_override)
        if args.json:
            sys.stdout.write(json.dumps(report.to_dict(), indent=2) + "\n")
        else:
            status = "ok" if report.ok else f"FAIL ({len(report.errors)} issue(s))"
            sys.stdout.write(
                f"{report.root or report.milestone}: {status} — {report.crawled_pages} page(s) crawled, "
                f"{len(report.features)} feature(s)\n"
            )
            if report.features:
                sys.stdout.write(
                    f"  {'Feature':<22} {'Root':<6} {'Manual':<8} {'Product':<9} {'Shape':<7} {'Contract'}\n"
                )
                for feat in report.features:
                    r_col = "OK" if feat.reachable else "MISS"
                    m_col = f"OK({len(feat.manuals)})" if feat.manuals else "MISS"
                    p_col = f"OK({len(feat.product_pages)})" if feat.product_pages else "MISS"
                    s_col = "OK" if feat.has_shape else "MISS"
                    c_col = f"OK({feat.contract_items})" if feat.contract_items > 0 else "MISS"
                    sys.stdout.write(
                        f"  {feat.name:<22} {r_col:<6} {m_col:<8} {p_col:<9} {s_col:<7} {c_col}\n"
                    )
            for err in report.errors:
                sys.stdout.write(f"  - {err}\n")
        return 0 if report.ok else 1
    if args.op == "impact":
        if not args.changed and not args.run_branch:
            msg = "pass `--changed <unit>...` or `--run-branch <branch>`"
            if args.json:
                sys.stdout.write(json.dumps({"milestone": args.name, "ok": False, "error": msg}, indent=2) + "\n")
            else:
                sys.stdout.write(f"error: {msg}\n")
            return 1
        impact = milestone_split.milestone_impact(graph, args.name, args.changed, run_branch=args.run_branch)
        if args.json:
            sys.stdout.write(json.dumps(impact.to_dict(), indent=2) + "\n")
        elif not impact.ok:
            sys.stdout.write(f"error: {impact.error}\n")
        else:
            sys.stdout.write(f"{impact.milestone} impact:\n")
            sys.stdout.write(f"  unaffected DONE: {', '.join(impact.unaffected_done) or '(none)'}\n")
            sys.stdout.write(f"  affected DONE: {impact.affected_done or '(none)'}\n")
            sys.stdout.write(f"  unaffected PENDING: {', '.join(impact.unaffected_pending) or '(none)'}\n")
            sys.stdout.write(f"  affected PENDING: {impact.affected_pending or '(none)'}\n")
            sys.stdout.write(f"  amendment units: {', '.join(impact.amendment_units) or '(none)'}\n")
        return 0 if impact.ok else 1
    if args.op == "bind-product":
        if graph.code is None:
            return emit_result(crud.Result(False, "run from a code repository (`ostler -C <repo>`)"), args.json)
        bound = books.sync_repo_product(graph.code)
        if bound is None:
            return emit_result(
                crud.Result(False, "no `services/<repo>/` directory found for this repository in the book root"),
                args.json,
            )
        return emit_result(crud.Result(True, f"bound {bound}", [bound]), args.json)
    return 2
