"""Markdown sections, so a lock can name the exact section an edit removed or rewrote."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
FENCE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")
PREAMBLE = "(preamble)"
MARKDOWN_SUFFIXES = (".md", ".markdown", ".mdx")


@dataclass
class Section:
    """A heading and the lines under it up to the next heading of any level."""

    path: str      # heading trail, outermost first, joined by " > "
    line: int      # 1-based line of the heading (1 for the preamble)
    sha256: str    # hash of the heading line and its body, trailing whitespace trimmed

    def payload(self) -> dict:
        return {"path": self.path, "line": self.line, "sha256": self.sha256}


def is_markdown(rel: str) -> bool:
    return rel.lower().endswith(MARKDOWN_SUFFIXES)


def _digest(lines: list[str]) -> str:
    text = "\n".join(ln.rstrip() for ln in lines).strip("\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sections(text: str) -> list[Section]:
    """Every section of a markdown document, in order.

    Headings inside fenced code blocks stay body text. Two sections that share a heading trail
    get ``#2``, ``#3`` and onward appended, so every path is unique within the document.
    """
    lines = text.splitlines()
    out: list[Section] = []
    trail: list[tuple[int, str]] = []
    current_path, current_line, body = PREAMBLE, 1, []
    fence: str | None = None
    seen: dict[str, int] = {}

    def close() -> None:
        if current_path == PREAMBLE and not any(ln.strip() for ln in body):
            return
        count = seen.get(current_path, 0) + 1
        seen[current_path] = count
        path = current_path if count == 1 else f"{current_path} #{count}"
        out.append(Section(path=path, line=current_line, sha256=_digest(body)))

    for number, line in enumerate(lines, start=1):
        marker = FENCE.match(line)
        if marker:
            token = marker.group(1)
            if fence is None:
                fence = token[0] * 3
            elif token.startswith(fence):
                fence = None
            body.append(line)
            continue
        match = HEADING.match(line) if fence is None else None
        if not match:
            body.append(line)
            continue
        close()
        level, title = len(match.group(1)), match.group(2).strip()
        trail = [(lv, t) for lv, t in trail if lv < level] + [(level, title)]
        current_path = " > ".join(t for _, t in trail)
        current_line = number
        body = [line]
    close()
    return out
