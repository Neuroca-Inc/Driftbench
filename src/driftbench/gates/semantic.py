"""Semantic gate: names in changed Python files resolve, and imports from the project exist.

Ported from DriftBench 0.3.0's semantic validator. Two checks:

1. Undefined names: a name read in a module that nothing in the module binds, that is outside
   the builtins, and that no star import could supply.
2. Project imports: ``from pkg.mod import name`` where ``pkg`` is a package of this project
   resolves to a module file, and ``name`` is a top-level binding, submodule or re-export there.
   This is the hallucinated-API check.

Bindings are collected flat over each module, which over-counts what a module defines. The
gate therefore names only what is certainly missing.
"""

from __future__ import annotations

import ast
import builtins
import warnings

from ..config import matches
from .base import Block, Context, Gate, GateResult

BUILTINS = frozenset(dir(builtins)) | {
    "__name__", "__file__", "__doc__", "__package__", "__spec__", "__loader__",
    "__builtins__", "__debug__", "__path__", "__annotations__", "_",
}
SOURCE_ROOTS = ("", "src/", "lib/")
MAX_UNDEFINED = 5


class Bindings(ast.NodeVisitor):
    def __init__(self) -> None:
        self.bound: set[str] = set()
        self.loaded: dict[str, int] = {}
        self.imports: list[tuple[str, str | None, int, int]] = []   # module, name, level, line
        self.star = False
        self.dynamic = False

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.bound.add(node.id)
        else:
            self.loaded.setdefault(node.id, node.lineno)

    def _args(self, a: ast.arguments) -> None:
        for arg in (*a.posonlyargs, *a.args, *a.kwonlyargs):
            self.bound.add(arg.arg)
        for arg in (a.vararg, a.kwarg):
            if arg:
                self.bound.add(arg.arg)

    def visit_FunctionDef(self, node) -> None:
        self.bound.add(node.name)
        self._args(node.args)
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node: ast.Lambda) -> None:
        self._args(node.args)
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.bound.add(node.name)
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.bound.add(alias.asname or alias.name.split(".")[0])
            self.imports.append((alias.name, None, 0, node.lineno))

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            if alias.name == "*":
                self.star = True
            else:
                self.bound.add(alias.asname or alias.name)
            self.imports.append((node.module or "", alias.name, node.level, node.lineno))

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.name:
            self.bound.add(node.name)
        self.generic_visit(node)

    def visit_Global(self, node: ast.Global) -> None:
        self.bound.update(node.names)

    visit_Nonlocal = visit_Global

    def visit_MatchAs(self, node) -> None:
        if node.name:
            self.bound.add(node.name)
        self.generic_visit(node)

    visit_MatchStar = visit_MatchAs

    def visit_MatchMapping(self, node) -> None:
        if node.rest:
            self.bound.add(node.rest)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        if isinstance(node.func, ast.Name) and node.func.id in ("exec", "eval", "globals", "vars"):
            self.dynamic = True
        self.generic_visit(node)


def parse(blob: bytes) -> ast.Module | None:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.parse(blob)
    except (SyntaxError, ValueError):
        return None


def top_level_names(tree: ast.Module) -> tuple[set[str], bool]:
    """Names a module defines at top level, and whether it resolves names dynamically."""
    names: set[str] = set()
    open_ended = False
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
            if node.name == "__getattr__":
                open_ended = True
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, ast.Import):
            names.update(a.asname or a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            for a in node.names:
                if a.name == "*":
                    open_ended = True
                else:
                    names.add(a.asname or a.name)
    return names, open_ended


class Project:
    """The importable modules of the project under its root."""

    def __init__(self, tree):
        self.tree = tree
        self.files = set(tree.files())
        self._names: dict[str, tuple[frozenset, bool]] = {}

    def module_file(self, dotted: str) -> tuple[str | None, bool]:
        """(file, is_package) for a dotted module, searching the usual source roots."""
        rel = dotted.replace(".", "/")
        for base in SOURCE_ROOTS:
            if f"{base}{rel}.py" in self.files:
                return f"{base}{rel}.py", False
            if f"{base}{rel}/__init__.py" in self.files:
                return f"{base}{rel}/__init__.py", True
        return None, False

    def owns(self, dotted: str) -> bool:
        root = dotted.split(".")[0]
        return self.module_file(root)[0] is not None

    def names_in(self, rel: str) -> tuple[frozenset, bool]:
        if rel in self._names:
            return self._names[rel]
        self._names[rel] = self._scan(rel)
        return self._names[rel]

    def _scan(self, rel: str) -> tuple[frozenset, bool]:
        blob = self.tree.read(rel)
        mod = parse(blob) if blob is not None else None
        if mod is None:
            return frozenset(), True
        names, open_ended = top_level_names(mod)
        return frozenset(names), open_ended


def _absolute(module: str, level: int, rel_path: str) -> str | None:
    if level == 0:
        return module
    parts = rel_path.split("/")[:-1]
    for base in SOURCE_ROOTS:
        b = base.rstrip("/")
        if b and parts[:1] == [b]:
            parts = parts[1:]
            break
    if level - 1 > len(parts):
        return None
    pkg = parts[: len(parts) - (level - 1)]
    return ".".join(p for p in pkg + ([module] if module else []) if p)


class SemanticGate(Gate):
    name = "semantic"
    priority = 25

    def run(self, ctx: Context) -> GateResult:
        scope = ctx.changed if ctx.changed is not None else ctx.tree.files()
        files = [r for r in scope if r.endswith(".py") and matches(r, ctx.cfg.syntax)]
        project = Project(ctx.tree)
        blocks: list[Block] = []
        for rel in files:
            blob = ctx.tree.read(rel)
            mod = parse(blob) if blob is not None else None
            if mod is None:
                continue
            seen = Bindings()
            seen.visit(mod)
            blocks += self._undefined(rel, seen)
            blocks += self._imports(rel, seen, project)
        basis = "changed" if ctx.changed is not None else "all"
        return self.result(blocks, [f"semantic: {len(files)} {basis} Python file(s) resolved"])

    def _undefined(self, rel: str, seen: Bindings) -> list[Block]:
        if seen.star or seen.dynamic:
            return []
        missing = sorted((line, name) for name, line in seen.loaded.items()
                         if name not in seen.bound and name not in BUILTINS)
        out = [Block(self.name, f"name «{name}» is read and never bound or imported", path=rel,
                     line=line, fix=f"define or import «{name}», or remove the reference",
                     confidence=0.85)
               for line, name in missing[:MAX_UNDEFINED]]
        if len(missing) > MAX_UNDEFINED:
            out.append(Block(self.name, f"{len(missing) - MAX_UNDEFINED} more unbound name(s) in this file",
                             path=rel, confidence=0.85))
        return out

    def _imports(self, rel: str, seen: Bindings, project: Project) -> list[Block]:
        out: list[Block] = []
        for module, name, level, line in seen.imports:
            dotted = _absolute(module, level, rel)
            if not dotted or not project.owns(dotted):
                continue
            target, is_pkg = project.module_file(dotted)
            if target is None:
                out.append(Block(self.name, f"import of «{dotted}»: the project holds no such module",
                                 path=rel, line=line, fix="correct the module path", confidence=0.95))
                continue
            if name is None or name == "*":
                continue
            if is_pkg and project.module_file(f"{dotted}.{name}")[0]:
                continue
            names, open_ended = project.names_in(target)
            if not open_ended and name not in names:
                out.append(Block(self.name, f"«{name}» is absent from «{dotted}» ({target})",
                                 path=rel, line=line, fix=f"use a name {dotted} defines, or define «{name}» there",
                                 confidence=0.95))
        return out

