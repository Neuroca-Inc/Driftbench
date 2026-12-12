"""The gate chain: canon, syntax and invariant gates in priority order, cheapest first.

This module is the worker's face of Driftbench. It reads the lock, the configuration and the
files. It imports nothing from flatmeter: lineage signals stay with the auditor.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

from . import __version__
from . import log as gate_log
from .config import Config
from .gates import GATES, NAMES, Context, GateResult
from .lock import LockError, read_lock
from .tree import head, open_tree

ENV_PIN = "DRIFTBENCH_LOCK_SHA"


@dataclass
class ChainResult:
    mode: str
    passed: bool
    results: list[GateResult] = field(default_factory=list)
    lock_sha: str | None = None
    head: str | None = None
    started: str = ""
    seconds: float = 0.0
    version: str = __version__
    run_id: int | None = None

    @property
    def blocks(self):
        return [b for r in self.results for b in r.blocks]

    def payload(self) -> dict:
        return {
            "driftbench": self.version, "mode": self.mode, "passed": self.passed,
            "lock_sha": self.lock_sha, "head": self.head, "started": self.started,
            "seconds": round(self.seconds, 3), "run_id": self.run_id,
            "gates": [r.payload() for r in self.results],
        }

    def text(self) -> str:
        lines = [f"driftbench gate ({self.mode}): {'PASS' if self.passed else 'BLOCKED'}, "
                 f"{len(self.blocks)} block(s) in {self.seconds:.1f}s"]
        for r in self.results:
            state = "skipped" if r.skipped else ("pass" if r.passed else f"{len(r.blocks)} block(s)")
            lines.append(f"  {r.gate}: {state}")
            lines += [f"    {n}" for n in r.notes]
        if self.blocks:
            lines.append("")
            lines += [b.text() for b in self.blocks]
        return "\n".join(lines)


def run_chain(cfg: Config, staged: bool = False, expect_lock: str | None = None,
              run_all: bool = False, only: tuple[str, ...] | None = None,
              write_log: bool = True) -> ChainResult:
    """Run every gate in priority order.

    When a gate blocks, later gates are skipped unless ``run_all`` is set, so the expensive
    invariant suites run only on a change that already clears the cheap checks.
    """
    start = time.monotonic()
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    tree = open_tree(cfg, staged)
    pin = expect_lock or os.environ.get(ENV_PIN) or None
    lock = lock_sha = lock_error = None
    if cfg.lock_path.is_file() or cfg.canon or pin:
        try:
            lock, lock_sha = read_lock(cfg.lock_path, pin)
        except LockError as exc:
            lock_error = str(exc)
    ctx = Context(cfg=cfg, tree=tree, lock=lock, lock_sha=lock_sha, lock_error=lock_error,
                  changed=tree.changed())
    selected = [g() for g in sorted(GATES, key=lambda g: g.priority)
                if only is None or g.name in only]
    results: list[GateResult] = []
    blocked = False
    for gate in selected:
        if blocked and not run_all:
            results.append(GateResult(gate=gate.name, priority=gate.priority, passed=True,
                                      skipped=True, notes=["skipped: an earlier gate blocked"]))
            continue
        t0 = time.monotonic()
        result = gate.run(ctx)
        result.seconds = time.monotonic() - t0
        results.append(result)
        blocked = blocked or not result.passed
    chain = ChainResult(mode=tree.mode, passed=not blocked, results=results, lock_sha=lock_sha,
                        head=head(cfg.root), started=started, seconds=time.monotonic() - start)
    if write_log:
        chain.run_id = gate_log.record(cfg.log_path, chain)
    return chain


def validate_only(only: str | None) -> tuple[str, ...] | None:
    if not only:
        return None
    names = tuple(n.strip() for n in only.split(",") if n.strip())
    unknown = [n for n in names if n not in NAMES]
    if unknown:
        raise ValueError(f"unknown gate(s) {', '.join(unknown)}; choose from {', '.join(NAMES)}")
    return names
