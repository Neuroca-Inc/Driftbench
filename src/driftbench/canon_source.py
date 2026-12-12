"""Canon revision check: a returned canon document against the source copy the owner keeps.

The source canon stays with its owner. When a task revises a canon document, the prompt names
the sections in scope. Every other section comes back identical to the source. Inside scope a
section may change, and every source sentence that left it is listed, so a deletion is visible
before it is accepted.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .gates.base import Block
from .markdown import is_markdown, sections

SENTENCE = re.compile(r"(?<=[.!?])\s+|\n\s*\n")
NAME = "canon-revision"


@dataclass
class SectionText:
    path: str
    line: int
    text: str


def section_texts(text: str) -> dict[str, SectionText]:
    """Each section's own lines, keyed by heading trail."""
    lines = text.splitlines()
    found = sections(text)
    out: dict[str, SectionText] = {}
    for i, sec in enumerate(found):
        start = sec.line if sec.path != "(preamble)" else 1
        end = found[i + 1].line - 1 if i + 1 < len(found) else len(lines)
        body = lines[start:end] if sec.path != "(preamble)" else lines[: end]
        out[sec.path] = SectionText(sec.path, sec.line, "\n".join(body))
    return out


def _sentences(text: str) -> list[str]:
    out = []
    for raw in SENTENCE.split(text):
        one = " ".join(raw.split())
        if len(one) >= 12:
            out.append(one)
    return out


def _norm(text: str) -> str:
    return " ".join(text.split())


def in_scope(path: str, scope: list[str]) -> bool:
    """A section is in scope when it, or a heading above it, matches a scope entry.

    An entry matches a whole heading trail or one heading title, case ignored.
    """
    if not scope:
        return True
    parts = [p.strip().lower() for p in re.sub(r" #\d+$", "", path).split(" > ")]
    trails = {" > ".join(parts[: i + 1]) for i in range(len(parts))}
    for entry in scope:
        e = entry.strip().lower()
        if e in trails or e in parts:
            return True
    return False


@dataclass
class SectionChange:
    path: str
    status: str             # rewritten | removed | added | changed
    in_scope: bool
    line: int | None
    added_lines: int = 0
    removed_lines: int = 0
    removed_sentences: list[str] = field(default_factory=list)

    def payload(self) -> dict:
        return self.__dict__.copy()


@dataclass
class DocComparison:
    returned: str
    source: str
    scope: list[str]
    changes: list[SectionChange] = field(default_factory=list)

    @property
    def blocks(self) -> list[Block]:
        out = []
        for c in self.changes:
            if not c.in_scope and c.status in ("rewritten", "removed"):
                out.append(Block(NAME, f"out of scope, {c.status}: «{c.path}»", path=self.returned,
                                 line=c.line, fix="restore this section exactly as the source holds it"))
        return out

    def text(self) -> str:
        scope = ", ".join(f"«{s}»" for s in self.scope) if self.scope else "every section"
        lines = [f"{self.returned} vs source {self.source} (scope: {scope})"]
        if not self.changes:
            lines.append("  identical to the source")
        for c in self.changes:
            where = "in scope" if c.in_scope else "out of scope"
            tail = ""
            if c.status == "changed":
                tail = f" (+{c.added_lines} lines, -{c.removed_lines} lines)"
            elif c.status in ("rewritten", "removed"):
                tail = " -> restore from source" if not c.in_scope else ""
            lines.append(f"  {where}, {c.status}: «{c.path}»{tail}")
            if c.removed_sentences:
                lines.append("    sentences removed:")
                lines += [f'      - "{s}"' for s in c.removed_sentences]
        return "\n".join(lines)

    def payload(self) -> dict:
        return {"returned": self.returned, "source": self.source, "scope": self.scope,
                "changes": [c.payload() for c in self.changes],
                "blocks": [b.payload() for b in self.blocks]}


def compare(source_text: str, returned_text: str, scope: list[str],
            returned_name: str = "", source_name: str = "") -> DocComparison:
    before = section_texts(source_text)
    after = section_texts(returned_text)
    result = DocComparison(returned=returned_name, source=source_name, scope=list(scope))
    for path, sec in before.items():
        scoped = in_scope(path, scope)
        if path not in after:
            result.changes.append(SectionChange(path, "removed", scoped, sec.line,
                                                removed_lines=len(sec.text.splitlines()),
                                                removed_sentences=_sentences(sec.text) if scoped else []))
            continue
        now = after[path]
        if _norm(now.text) == _norm(sec.text):
            continue
        old_lines = [ln for ln in sec.text.splitlines() if ln.strip()]
        new_lines = [ln for ln in now.text.splitlines() if ln.strip()]
        old_set, new_set = set(map(_norm, old_lines)), set(map(_norm, new_lines))
        kept_text = _norm(now.text)
        gone = [s for s in _sentences(sec.text) if s not in kept_text]
        result.changes.append(SectionChange(
            path, "changed" if scoped else "rewritten", scoped, now.line,
            added_lines=sum(1 for ln in new_lines if _norm(ln) not in old_set),
            removed_lines=sum(1 for ln in old_lines if _norm(ln) not in new_set),
            removed_sentences=gone))
    for path, sec in after.items():
        if path not in before:
            result.changes.append(SectionChange(path, "added", in_scope(path, scope), sec.line,
                                                added_lines=len(sec.text.splitlines())))
    return result


def match_documents(tree, canon_dir: Path) -> list[tuple[str, Path]]:
    """Pairs of (package file, source file) matched by file name, case ignored."""
    sources: dict[str, Path] = {}
    for path in sorted(Path(canon_dir).expanduser().rglob("*")):
        if path.is_file() and is_markdown(path.name):
            sources.setdefault(path.name.lower(), path)
    pairs = []
    for rel in tree.files():
        name = rel.rsplit("/", 1)[-1].lower()
        if is_markdown(name) and name in sources:
            pairs.append((rel, sources[name]))
    return pairs


def compare_package(tree, canon_dir: Path, scope: list[str]) -> list[DocComparison]:
    out = []
    for rel, src in match_documents(tree, canon_dir):
        blob = tree.read(rel) or b""
        out.append(compare(src.read_text(encoding="utf-8", errors="replace"),
                           blob.decode("utf-8", "replace"), scope, rel, src.name))
    return out
