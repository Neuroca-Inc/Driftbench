"""Invariant gate: each configured suite runs and passes, and its own files sit inside the lock.

The lock records the invariant commands too, so a suite removed from the configuration or
rewritten to run less reads as a block.
"""

from __future__ import annotations

import os
import subprocess
import time

from ..config import matches
from .base import Block, Context, Gate, GateResult

TAIL_LINES = 25


def _tail(text: str, lines: int = TAIL_LINES) -> str:
    kept = [ln for ln in text.splitlines() if ln.strip()]
    return "\n".join(kept[-lines:])


class InvariantGate(Gate):
    name = "invariants"
    priority = 30

    def run(self, ctx: Context) -> GateResult:
        invariants = ctx.cfg.invariants
        blocks: list[Block] = []
        notes: list[str] = []
        if ctx.lock is not None:
            sealed = {i["name"]: i for i in ctx.lock.get("invariants", [])}
            current = {inv.name: inv.payload() for inv in invariants}
            for name, record in sealed.items():
                if name not in current:
                    blocks.append(Block(self.name, f"invariant suite «{name}» left the configuration",
                                        path="driftbench.json",
                                        fix="restore the suite; an approved removal is sealed by the auditor"))
                elif current[name] != record:
                    blocks.append(Block(self.name, f"invariant suite «{name}» differs from its sealed form",
                                        path="driftbench.json",
                                        fix="restore the sealed command, paths and timeout"))
        if not invariants:
            return self.result(blocks, notes + ["invariants: none configured"])

        locked = set((ctx.lock or {}).get("files", {}))
        listed = ctx.tree.files()
        for inv in invariants:
            if inv.paths:
                own = [r for r in listed if matches(r, inv.paths)]
                if not own:
                    blocks.append(Block(self.name, f"invariant suite «{inv.name}» paths match zero files",
                                        fix="restore the suite's files"))
                outside = [r for r in own if r not in locked]
                for rel in outside:
                    blocks.append(Block(self.name, f"invariant file outside the lock (suite «{inv.name}»)",
                                        path=rel, fix="the auditor seals it with `driftbench lock`"))
            blocks += self._execute(ctx, inv, notes)
        if ctx.tree.mode == "staged":
            notes.append("invariants ran against the working tree")
        return self.result(blocks, notes)

    def _execute(self, ctx: Context, inv, notes: list[str]) -> list[Block]:
        env = dict(os.environ, DRIFTBENCH_INVARIANT=inv.name)
        start = time.monotonic()
        try:
            done = subprocess.run(inv.run, cwd=ctx.root, capture_output=True, text=True,
                                  timeout=inv.timeout, env=env, check=False)
        except FileNotFoundError:
            return [Block(self.name, f"invariant suite «{inv.name}»: command {inv.run[0]!r} is missing",
                          fix="install the command the suite runs")]
        except subprocess.TimeoutExpired as exc:
            out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            return [Block(self.name, f"invariant suite «{inv.name}» ran past {inv.timeout}s",
                          fix="find the hang", detail=_tail(out) or None)]
        seconds = time.monotonic() - start
        notes.append(f"invariants: «{inv.name}» exit {done.returncode} in {seconds:.1f}s")
        if done.returncode == 0:
            return []
        return [Block(self.name, f"invariant suite «{inv.name}» failed (exit {done.returncode})",
                      fix="restore the behavior the suite encodes",
                      detail=_tail(done.stdout + "\n" + done.stderr) or None)]
