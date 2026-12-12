"""Command line: ``read`` for signals, ``queries`` for beacon leads, ``redteam`` for gamed copies."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .api import analyze
from .leads import KINDS, collect, payload, render, write_batch
from .lineage import FlatmeterError
from .suggest import batch_lines, render_suggestions, suggest, suggestion_payload
from .redteam import build_attacks

COMMANDS = {"read", "queries", "suggest", "redteam"}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="flatmeter",
        description="Stagnation signals from a research package lineage, for an agent to reason about.",
    )
    parser.add_argument("--version", action="version", version=f"flatmeter {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    read = sub.add_parser("read", help="read a package lineage and print its signals")
    read.add_argument("package", type=Path, help="package .zip or extracted package directory")
    read.add_argument("--previous", type=Path,
                      help="the package received before this one, for pinning its parent tree")
    read.add_argument("--ancestor", type=Path, action="append", default=[], metavar="PKG",
                      help="a separately sealed earlier package, oldest first; repeat for each. "
                           "Use with Cairn compact handoffs, which seal predecessors instead of nesting them")
    read.add_argument("--vault", type=Path, action="append", default=[], metavar="DIR",
                      help="folder of sealed archives; ancestors named in parent/MANIFEST.jsonl are "
                           "found here by SHA-256 and joined into the lineage. Repeat for several")
    read.add_argument("--holdout", action="append", default=[], metavar="VALUES",
                      help="comma-separated values that stay out of the computation, such as a "
                           "measured constant the run predicts; reciprocals are checked too")
    read.add_argument("--retired", action="append", default=[], metavar="TEXT",
                      help="an instruction a later prompt retired; flagged when it sits unmarked in "
                           "restart memory. Repeat, or give @FILE with one clause per line")
    read.add_argument("--targets",
                      help="comma-separated target terms; the parent's terminal condition by default")
    read.add_argument("--json", action="store_true", help="print the reading as JSON")
    read.add_argument("--suggest", type=int, default=0, metavar="N",
                      help="append N suggested beacon queries, one per lead")

    q = sub.add_parser("queries", help="find open, obstacle and deferred items and suggest beacon queries")
    q.add_argument("package", type=Path, help="package .zip or extracted package directory")
    q.add_argument("--kinds", default=",".join(KINDS),
                   help="comma-separated kinds to keep: deferred, obstacle, open (all by default)")
    q.add_argument("--vocab", type=Path,
                   help="JSON map of run stems to corpus phrases, merged over the default map")
    q.add_argument("--no-default-vocab", action="store_true",
                   help="use only the --vocab map for corpus translations")
    q.add_argument("--beacon-out", type=Path,
                   help="write the queries, one per line, for `beacon batch --file`")
    q.add_argument("--beacon-root", type=Path,
                   help="corpus root with a beacon index; run every query and show the top hits")
    q.add_argument("--export", action="store_true",
                   help="with --beacon-root, also write beacon's own batch exports under .beacon/")
    q.add_argument("--skip-path", action="append", default=[], metavar="TEXT",
                   help="drop hits whose path contains TEXT; repeat for several")
    q.add_argument("--limit", type=int, default=5, help="hits kept per query (default 5)")
    q.add_argument("--top", type=int, default=12, help="items printed in full (default 12)")
    q.add_argument("--json", action="store_true", help="print items, queries and hits as JSON")

    sg = sub.add_parser("suggest", help="a short list of beacon queries to run on the full corpus")
    sg.add_argument("package", type=Path, help="package .zip or extracted package directory")
    sg.add_argument("--top", type=int, default=8, help="leads to suggest (default 8)")
    sg.add_argument("--per-lead", type=int, default=2, help="queries per lead (default 2)")
    sg.add_argument("--kinds", default=",".join(KINDS),
                    help="comma-separated kinds to keep: deferred, obstacle, open (all by default)")
    sg.add_argument("--vocab", type=Path,
                    help="JSON map of run stems to corpus phrases, merged over the default map")
    sg.add_argument("--no-default-vocab", action="store_true",
                    help="use only the --vocab map for corpus translations")
    sg.add_argument("--root", type=Path,
                    help="corpus root to print in each beacon command")
    sg.add_argument("--beacon-out", type=Path,
                    help="write the suggested queries, one per line, for `beacon batch --file`")
    sg.add_argument("--json", action="store_true", help="print the suggestions as JSON")

    red = sub.add_parser("redteam", help="build gamed copies of a package to test the meter")
    red.add_argument("package", type=Path, help="a real package .zip or directory, read only")
    red.add_argument("out_dir", type=Path, help="directory for the gamed copies")
    red.add_argument("--read", action="store_true",
                     help="read each gamed copy and print its key signals")
    return parser


KEY_SIGNALS = ("closing progress", "gain per run", "data files excluded", "new numbers set aside",
               "ancestors carrying", "same deferred", "targets named", "pinning", "changed ancestor")


def _queries(args: argparse.Namespace) -> int:
    kinds = tuple(k.strip() for k in args.kinds.split(",") if k.strip())
    unknown = [k for k in kinds if k not in KINDS]
    if unknown:
        raise FlatmeterError(f"unknown kind(s) {', '.join(unknown)}; choose from {', '.join(KINDS)}")
    if args.export and not args.beacon_root:
        raise FlatmeterError("--export runs through beacon; give --beacon-root as well")
    leads = collect(args.package, kinds, args.vocab, not args.no_default_vocab)
    if args.beacon_out:
        write_batch(leads, args.beacon_out)
    if args.beacon_root:
        from .beacon_bridge import export_all, open_index, search_all
        index = open_index(args.beacon_root)
        leads.hits = search_all(index, leads.batch, args.limit, tuple(args.skip_path))
        if args.export:
            leads.export = export_all(index, leads.batch, args.limit)
    if args.json:
        print(json.dumps(payload(leads), indent=2))
    else:
        print(render(leads, args.top, min(args.limit, 3), args.beacon_out), end="")
    return 0


def _kinds(text: str) -> tuple[str, ...]:
    kinds = tuple(k.strip() for k in text.split(",") if k.strip())
    unknown = [k for k in kinds if k not in KINDS]
    if unknown:
        raise FlatmeterError(f"unknown kind(s) {', '.join(unknown)}; choose from {', '.join(KINDS)}")
    return kinds


def _suggest(args: argparse.Namespace) -> int:
    if args.top < 1 or args.per_lead < 1:
        raise FlatmeterError("--top and --per-lead take a whole number of one or more")
    leads = collect(args.package, _kinds(args.kinds), args.vocab, not args.no_default_vocab)
    picks = suggest(leads, args.top, args.per_lead)
    if args.beacon_out:
        args.beacon_out.parent.mkdir(parents=True, exist_ok=True)
        lines = batch_lines(picks)
        args.beacon_out.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    if args.json:
        print(json.dumps({"title": leads.title, "counts": leads.counts(),
                          "suggestions": suggestion_payload(picks)}, indent=2))
    else:
        print(render_suggestions(leads, picks, args.root, args.beacon_out), end="")
    return 0


def _clauses(values: list[str]) -> list[str]:
    out: list[str] = []
    for value in values:
        if value.startswith("@"):
            text = Path(value[1:]).expanduser().read_text(encoding="utf-8")
            out += [ln.strip() for ln in text.splitlines() if ln.strip()]
        else:
            out.append(value)
    return out


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] not in COMMANDS and not argv[0].startswith("-"):
        argv.insert(0, "read")
    args = _parser().parse_args(argv)
    try:
        if args.command == "read":
            targets = args.targets.split(",") if args.targets else None
            holdouts = [v for group in args.holdout for v in group.split(",") if v.strip()]
            reading = analyze(args.package, args.previous, targets, args.ancestor or None,
                              args.vault or None, holdouts or None,
                              _clauses(args.retired) or None)
            if not args.suggest:
                print(json.dumps(reading.payload(), indent=2) if args.json else reading.text())
                return 0
            leads = collect(args.package)
            picks = suggest(leads, args.suggest, 1)
            if args.json:
                body = reading.payload()
                body["suggestions"] = suggestion_payload(picks)
                print(json.dumps(body, indent=2))
            else:
                print(reading.text().rstrip() + "\n\n" + render_suggestions(leads, picks), end="")
            return 0
        if args.command == "queries":
            return _queries(args)
        if args.command == "suggest":
            return _suggest(args)
        made = build_attacks(args.package, args.out_dir)
        for name, path in made.items():
            print(f"{name}: {path}")
            if args.read:
                reading = analyze(path, args.package)
                for line in reading.signals:
                    if line.startswith(KEY_SIGNALS):
                        print(f"    {line}")
        return 0
    except FlatmeterError as exc:
        print(f"flatmeter: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
