"""Syntax gate: every changed Python, JSON and TOML file parses.

This is Driftbench's original syntax validator, widened from one code string to the files a
change touches.
"""

from __future__ import annotations

import ast
import json
import sys
import warnings

from ..config import matches
from .base import Block, Context, Gate, GateResult

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - exercised on Python 3.10 only
    tomllib = None


def check_python(source: bytes) -> tuple[str, int | None] | None:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            ast.parse(source)
    except SyntaxError as exc:
        return f"Python syntax error: {exc.msg}", exc.lineno
    except ValueError as exc:
        return f"Python source unreadable: {exc}", None
    return None


def check_json(source: bytes) -> tuple[str, int | None] | None:
    try:
        json.loads(source.decode("utf-8"))
    except UnicodeDecodeError as exc:
        return f"JSON file holds invalid UTF-8: {exc.reason}", None
    except json.JSONDecodeError as exc:
        return f"JSON error: {exc.msg}", exc.lineno
    return None


def check_toml(source: bytes) -> tuple[str, int | None] | None:
    if tomllib is None:
        return None
    try:
        tomllib.loads(source.decode("utf-8"))
    except UnicodeDecodeError as exc:
        return f"TOML file holds invalid UTF-8: {exc.reason}", None
    except tomllib.TOMLDecodeError as exc:
        line = getattr(exc, "lineno", None)
        return f"TOML error: {exc}", line
    return None


CHECKS = {".py": check_python, ".json": check_json, ".toml": check_toml}


class SyntaxGate(Gate):
    name = "syntax"
    priority = 20

    def run(self, ctx: Context) -> GateResult:
        scope = ctx.changed if ctx.changed is not None else ctx.tree.files()
        files = [r for r in scope if matches(r, ctx.cfg.syntax) and r.endswith(tuple(CHECKS))]
        blocks: list[Block] = []
        for rel in files:
            blob = ctx.tree.read(rel)
            if blob is None:
                continue
            check = CHECKS[rel[rel.rfind("."):]]
            found = check(blob)
            if found:
                message, line = found
                blocks.append(Block(self.name, message, path=rel, line=line, fix="repair the syntax"))
        basis = "changed" if ctx.changed is not None else "all"
        return self.result(blocks, [f"syntax: {len(files)} {basis} file(s) parsed"])
