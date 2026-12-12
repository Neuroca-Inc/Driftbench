"""Canon gate: every locked file and every locked markdown section stays as the auditor sealed it."""

from __future__ import annotations

from ..config import matches
from ..lock import sha256
from ..markdown import is_markdown, sections
from .base import Block, Context, Gate, GateResult

RESTORE = "restore it from the locked revision; an approved change is sealed by the auditor with `driftbench lock`"


class CanonGate(Gate):
    name = "canon"
    priority = 10

    def run(self, ctx: Context) -> GateResult:
        if ctx.lock_error:
            return self.result([Block(self.name, ctx.lock_error, fix="the auditor restores or re-pins the lock")])
        if ctx.lock is None:
            if ctx.cfg.canon:
                return self.result([Block(self.name, "canon patterns are configured and the lock is absent",
                                          fix="the auditor runs `driftbench lock`")])
            return self.result([], ["canon: no patterns configured, nothing locked"])

        locked: dict = ctx.lock.get("files", {})
        blocks: list[Block] = []
        for rel in sorted(locked):
            blocks += self._check_file(ctx, rel, locked[rel])
        patterns = ctx.lock.get("canon", [])
        for rel in ctx.tree.files():
            if rel not in locked and matches(rel, patterns):
                blocks.append(Block(self.name, "file added inside canon", path=rel,
                                    fix="remove it, or the auditor seals it with `driftbench lock`"))
        notes = [f"canon: {len(locked)} locked file(s), lock {ctx.lock_sha[:12] if ctx.lock_sha else '?'}"]
        return self.result(blocks, notes)

    def _check_file(self, ctx: Context, rel: str, record: dict) -> list[Block]:
        blob = ctx.tree.read(rel)
        if blob is None:
            return [Block(self.name, "canon file deleted", path=rel, fix=RESTORE)]
        if sha256(blob) == record.get("sha256"):
            return []
        if not (is_markdown(rel) and "sections" in record):
            return [Block(self.name, "canon file changed", path=rel, fix=RESTORE)]
        return self._check_sections(rel, record["sections"], blob.decode("utf-8", "replace"))

    def _check_sections(self, rel: str, locked: list[dict], text: str) -> list[Block]:
        now = {s.path: s for s in sections(text)}
        before = {s["path"]: s for s in locked}
        blocks: list[Block] = []
        for path, sec in before.items():
            if path not in now:
                blocks.append(Block(self.name, f"section removed: «{path}» (locked at line {sec['line']})",
                                    path=rel, line=sec["line"], fix=RESTORE))
            elif now[path].sha256 != sec["sha256"]:
                blocks.append(Block(self.name, f"section rewritten: «{path}»", path=rel,
                                    line=now[path].line, fix=RESTORE))
        for path, sec in now.items():
            if path not in before:
                blocks.append(Block(self.name, f"section added: «{path}»", path=rel, line=sec.line,
                                    fix="remove it, or the auditor seals it with `driftbench lock`"))
        if not blocks:
            blocks.append(Block(self.name, "canon file changed outside its sections (whitespace or line endings)",
                                path=rel, fix=RESTORE, confidence=0.9))
        return blocks
