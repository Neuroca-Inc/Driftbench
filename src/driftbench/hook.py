"""The git pre-commit hook that puts the gate chain in front of every commit.

The hook carries the lock's SHA-256 as its pin. A commit that changes canon, breaks a parse or
fails an invariant suite stops at the hook. A hook already in place keeps running first.
"""

from __future__ import annotations

import shlex
import stat
import sys
from pathlib import Path

from .tree import git

MARK = "# driftbench pre-commit gate"
PRIOR = "pre-commit.driftbench-prior"


class HookError(Exception):
    """A hook the installer is unable to write."""


def hooks_dir(root: Path) -> Path:
    out = git(root, "rev-parse", "--git-path", "hooks")
    if not out:
        raise HookError(f"{root} is outside a git repository")
    path = Path(out.strip())
    return path if path.is_absolute() else root / path


def script(root: Path, pin: str | None, python: str | None = None) -> str:
    python = python or sys.executable
    args = [python, "-m", "driftbench", "gate", "--staged", "--root", str(root)]
    if pin:
        args += ["--expect-lock", pin]
    return "\n".join([
        "#!/bin/sh",
        MARK,
        'here="$(dirname "$0")"',
        f'if [ -x "$here/{PRIOR}" ]; then "$here/{PRIOR}" "$@" || exit $?; fi',
        "exec " + " ".join(shlex.quote(a) for a in args),
        "",
    ])


def install(root: Path, pin: str | None) -> Path:
    folder = hooks_dir(root)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "pre-commit"
    if target.is_file() and MARK not in target.read_text(encoding="utf-8", errors="replace"):
        prior = folder / PRIOR
        if prior.exists():
            raise HookError(f"{prior} already holds an earlier hook; merge the two by hand")
        target.rename(prior)
    target.write_text(script(root, pin), encoding="utf-8")
    target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return target


def remove(root: Path) -> list[str]:
    folder = hooks_dir(root)
    target, prior = folder / "pre-commit", folder / PRIOR
    done: list[str] = []
    if target.is_file() and MARK in target.read_text(encoding="utf-8", errors="replace"):
        target.unlink()
        done.append(f"removed {target}")
        if prior.is_file():
            prior.rename(target)
            done.append(f"restored the earlier hook to {target}")
    return done
