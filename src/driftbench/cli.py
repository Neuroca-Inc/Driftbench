"""Command line.

Audit:        ``audit`` reads a package or a repository when it lands and splits the findings
              into the agent's block and the auditor's block; ``decay`` fits the constraint
              half-life over every audit on record.
Worker face:  ``gate`` runs the chain; ``hook install`` puts it in front of every commit.
Auditor face: ``lock`` seals repository canon; ``vector`` reads direction and magnitude;
              ``meter`` runs flatmeter itself.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .chain import run_chain, validate_only
from .config import CONFIG_NAME, DEFAULT_LOG, STATE_DIR, TEMPLATE, ConfigError, load_config
from .hook import HookError, install, remove
from .lock import LockError, build_lock, read_lock, write_lock
from .tree import TreeError, WorkTree

EXIT_PASS, EXIT_BLOCKED, EXIT_ERROR = 0, 1, 2


def _root(value: Path | None) -> Path:
    return (value or Path.cwd()).expanduser().resolve()


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="driftbench",
        description="Gates that hold an agent to the canon, and a meter that reads how far its work moves.")
    p.add_argument("--version", action="version", version=f"driftbench {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help=f"write a starting {CONFIG_NAME} and the {STATE_DIR}/ folder")
    init.add_argument("--root", type=Path)
    init.add_argument("--force", action="store_true", help=f"overwrite an existing {CONFIG_NAME}")

    lock = sub.add_parser("lock", help="seal every canon file and markdown section (auditor)")
    lock.add_argument("--root", type=Path)
    lock.add_argument("--json", action="store_true")

    gate = sub.add_parser("gate", help="run the gate chain; exit 0 pass, 1 blocked, 2 error (worker)")
    gate.add_argument("--root", type=Path)
    gate.add_argument("--staged", action="store_true", help="read the git index, the content of the next commit")
    gate.add_argument("--expect-lock", metavar="SHA256",
                      help="the lock's pinned SHA-256; DRIFTBENCH_LOCK_SHA also sets it")
    gate.add_argument("--all", action="store_true", help="run every gate even after one blocks")
    gate.add_argument("--only", help="comma-separated gates: canon, syntax, invariants")
    gate.add_argument("--no-log", action="store_true", help="leave the gate log untouched")
    gate.add_argument("--json", action="store_true")

    hook = sub.add_parser("hook", help="install or remove the git pre-commit gate")
    hook.add_argument("action", choices=["install", "remove"])
    hook.add_argument("--root", type=Path)
    hook.add_argument("--pin", metavar="SHA256",
                      help="lock SHA-256 to pin; the current lock's hash by default")
    hook.add_argument("--no-pin", action="store_true", help="install without a lock pin")

    vec = sub.add_parser("vector", help="direction from the gate log, magnitude from a package lineage (auditor)")
    vec.add_argument("package", type=Path, nargs="?", help="newest research package .zip or folder")
    vec.add_argument("--root", type=Path, help="project whose gate log gives the direction")
    vec.add_argument("--log", type=Path, help=f"gate log path; {DEFAULT_LOG} under --root by default")
    vec.add_argument("--last", type=int, default=20, help="gate runs to read (default 20)")
    vec.add_argument("--previous", type=Path)
    vec.add_argument("--ancestor", type=Path, action="append", default=[], metavar="PKG")
    vec.add_argument("--vault", type=Path, action="append", default=[], metavar="DIR")
    vec.add_argument("--holdout", action="append", default=[], metavar="VALUES")
    vec.add_argument("--retired", action="append", default=[], metavar="TEXT")
    vec.add_argument("--targets")
    vec.add_argument("--json", action="store_true")

    aud = sub.add_parser("audit", help="audit a package or a repository; findings split for agent and auditor")
    aud.add_argument("package", type=Path, nargs="?", help="research package .zip or folder")
    aud.add_argument("--repo", type=Path, help="audit this repository with the full gate chain instead")
    aud.add_argument("--root", type=Path, help="project holding driftbench.json and the log (default: cwd)")
    aud.add_argument("--canon", type=Path, metavar="DIR", help="source canon folder; same-named documents "
                     "in the package are compared section by section")
    aud.add_argument("--scope", action="append", default=[], metavar="SECTION",
                     help="a section the task revises (repeat for more); every other section stays identical")
    aud.add_argument("--lineage", help="key grouping audits for the half-life (default: origin title or repo name)")
    aud.add_argument("--staged", action="store_true", help="repository audits: read the git index")
    aud.add_argument("--expect-lock", metavar="SHA256")
    aud.add_argument("--previous", type=Path)
    aud.add_argument("--ancestor", type=Path, action="append", default=[], metavar="PKG")
    aud.add_argument("--vault", type=Path, action="append", default=[], metavar="DIR")
    aud.add_argument("--holdout", action="append", default=[], metavar="VALUES")
    aud.add_argument("--retired", action="append", default=[], metavar="TEXT")
    aud.add_argument("--targets")
    aud.add_argument("--agent-only", action="store_true", help="print only the block for the agent")
    aud.add_argument("--full", action="store_true", help="append the full flatmeter reading or gate output")
    aud.add_argument("--no-log", action="store_true")
    aud.add_argument("--json", action="store_true")

    dec = sub.add_parser("decay", help="constraint half-life over the audits on record (auditor)")
    dec.add_argument("--root", type=Path)
    dec.add_argument("--log", type=Path)
    dec.add_argument("--lineage")
    dec.add_argument("--axis", default="depth", choices=["depth", "files_touched", "lines_changed", "elapsed_s"])
    dec.add_argument("--bins", type=int, default=8)
    dec.add_argument("--json", action="store_true")

    sub.add_parser("guide", help="print the guide for an audit collaborator agent")

    meter = sub.add_parser("meter", help="run flatmeter with the arguments that follow (auditor)",
                           add_help=False)
    meter.add_argument("rest", nargs=argparse.REMAINDER)
    return p


def _init(args) -> int:
    root = _root(args.root)
    path = root / CONFIG_NAME
    if path.exists() and not args.force:
        print(f"driftbench: {path} exists; --force overwrites it", file=sys.stderr)
        return EXIT_ERROR
    path.write_text(json.dumps(TEMPLATE, indent=2) + "\n", encoding="utf-8")
    (root / STATE_DIR).mkdir(exist_ok=True)
    ignore = root / ".gitignore"
    line = DEFAULT_LOG
    present = ignore.read_text(encoding="utf-8").splitlines() if ignore.is_file() else []
    if line not in present:
        with open(ignore, "a", encoding="utf-8") as fh:
            if present and present[-1].strip():
                fh.write("\n")
            fh.write(line + "\n")
    print(f"wrote {path}")
    print("next: set 'canon' and 'invariants' for this project, then `driftbench lock` "
          "and `driftbench hook install`")
    return EXIT_PASS


def _lock(args) -> int:
    cfg = load_config(_root(args.root))
    lock = build_lock(WorkTree(cfg), cfg)
    digest = write_lock(cfg.lock_path, lock)
    sections = sum(len(r.get("sections", [])) for r in lock["files"].values())
    if args.json:
        print(json.dumps({"lock": str(cfg.lock_path), "sha256": digest,
                          "files": len(lock["files"]), "sections": sections}, indent=2))
        return EXIT_PASS
    print(f"sealed {len(lock['files'])} canon file(s), {sections} markdown section(s)")
    print(f"lock {cfg.lock_path}")
    print(f"sha256 {digest}")
    print(f"pin it: driftbench hook install --pin {digest}   or   DRIFTBENCH_LOCK_SHA={digest}")
    return EXIT_PASS


def _gate(args) -> int:
    cfg = load_config(_root(args.root))
    chain = run_chain(cfg, staged=args.staged, expect_lock=args.expect_lock, run_all=args.all,
                      only=validate_only(args.only), write_log=not args.no_log)
    print(json.dumps(chain.payload(), indent=2) if args.json else chain.text())
    return EXIT_PASS if chain.passed else EXIT_BLOCKED


def _hook(args) -> int:
    root = _root(args.root)
    if args.action == "remove":
        done = remove(root)
        print("\n".join(done) if done else "no driftbench hook in place")
        return EXIT_PASS
    pin = None
    if not args.no_pin:
        if args.pin:
            pin = args.pin
        else:
            cfg = load_config(root)
            if cfg.lock_path.is_file():
                _, pin = read_lock(cfg.lock_path)
    target = install(root, pin)
    print(f"installed {target}" + (f" pinned to lock {pin[:16]}…" if pin else " with no lock pin"))
    return EXIT_PASS


def _vector(args) -> int:
    from .vector import read_vector
    root = _root(args.root)
    log_path = args.log or load_config(root).log_path
    meter: dict = _meter_options(args) if args.package is not None else {}
    vector = read_vector(log_path, args.package, args.last, **meter)
    print(json.dumps(vector.payload(), indent=2) if args.json else vector.text())
    return EXIT_PASS


def _meter_options(args) -> dict:
    return {
        "previous": args.previous,
        "targets": args.targets.split(",") if args.targets else None,
        "ancestors": args.ancestor or None,
        "vaults": args.vault or None,
        "holdouts": [v for g in args.holdout for v in g.split(",") if v.strip()] or None,
        "retired": args.retired or None,
    }


def _audit(args) -> int:
    from .audit import audit_package, audit_repo
    if args.repo is not None:
        result = audit_repo(args.repo.expanduser().resolve(), staged=args.staged,
                            expect_lock=args.expect_lock, lineage=args.lineage,
                            write_log=not args.no_log)
    elif args.package is not None:
        result = audit_package(args.package, root=_root(args.root), canon=args.canon, scope=args.scope,
                               lineage=args.lineage, write_log=not args.no_log, **_meter_options(args))
    else:
        print("driftbench: audit takes a PACKAGE or --repo DIR", file=sys.stderr)
        return EXIT_ERROR
    if args.json:
        print(json.dumps(result.payload(), indent=2, default=str))
    elif args.agent_only:
        print(result.agent_text())
    else:
        print(result.text(full=args.full))
    return EXIT_BLOCKED if result.blocks else EXIT_PASS


def _decay(args) -> int:
    from .decay import decay_curve
    log_path = args.log or load_config(_root(args.root)).log_path
    curve = decay_curve(log_path, args.lineage, args.axis, args.bins)
    if args.json:
        print(json.dumps(curve.payload(), indent=2))
        return EXIT_PASS
    print(curve.summary())
    for b in curve.bins:
        print(f"  {args.axis} {b.lower:8.1f} to {b.upper:8.1f}: {b.audits:4d} audit(s), "
              f"compliance {100 * b.compliance:5.1f}%")
    return EXIT_PASS


def _guide(args) -> int:
    from importlib.resources import files
    print(files("driftbench").joinpath("AUDITOR_GUIDE.md").read_text(encoding="utf-8"))
    return EXIT_PASS


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "meter":
        from flatmeter.cli import main as flatmeter_main
        return flatmeter_main(argv[1:])
    args = _parser().parse_args(argv)
    handlers = {"init": _init, "lock": _lock, "gate": _gate, "hook": _hook, "vector": _vector,
                "audit": _audit, "decay": _decay, "guide": _guide}
    try:
        return handlers[args.command](args)
    except (ConfigError, LockError, TreeError, HookError, ValueError, OSError) as exc:
        print(f"driftbench: {exc}", file=sys.stderr)
        return EXIT_ERROR
    except Exception as exc:  # flatmeter's own errors surface here through vector
        if type(exc).__name__ == "FlatmeterError":
            print(f"driftbench: {exc}", file=sys.stderr)
            return EXIT_ERROR
        raise


if __name__ == "__main__":
    sys.exit(main())
