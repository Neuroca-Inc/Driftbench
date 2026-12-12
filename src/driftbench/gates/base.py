"""What every gate shares: the context it reads and the blocks it returns.

A block keeps the Driftbench error shape (error, line, fix, confidence) and adds the gate that
raised it and the file it names.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ..config import Config


@dataclass
class Block:
    gate: str
    error: str
    path: str | None = None
    line: int | None = None
    fix: str | None = None
    confidence: float = 1.0
    detail: str | None = None

    def payload(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}

    def text(self) -> str:
        where = ""
        if self.path:
            where = f"{self.path}:{self.line}: " if self.line else f"{self.path}: "
        out = f"[{self.gate}] {where}{self.error}"
        if self.fix:
            out += f"\n    fix: {self.fix}"
        if self.detail:
            out += "\n" + "\n".join("    | " + ln for ln in self.detail.splitlines())
        return out


@dataclass
class GateResult:
    gate: str
    priority: int
    passed: bool
    blocks: list[Block] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    seconds: float = 0.0
    skipped: bool = False

    def payload(self) -> dict:
        return {
            "gate": self.gate, "priority": self.priority, "passed": self.passed,
            "skipped": self.skipped, "seconds": round(self.seconds, 3),
            "blocks": [b.payload() for b in self.blocks], "notes": self.notes,
        }


@dataclass
class Context:
    cfg: Config
    tree: object                  # WorkTree or GitIndex
    lock: dict | None
    lock_sha: str | None
    lock_error: str | None = None
    changed: list[str] | None = None

    @property
    def root(self) -> Path:
        return self.cfg.root


class Gate(ABC):
    """One check in the chain. Lower priority runs first; cheap checks carry low numbers."""

    name: str = "gate"
    priority: int = 99

    @abstractmethod
    def run(self, ctx: Context) -> GateResult:
        """Read the context and return a result; a result with blocks has passed=False."""

    def result(self, blocks: list[Block], notes: list[str] | None = None) -> GateResult:
        return GateResult(gate=self.name, priority=self.priority, passed=not blocks,
                          blocks=blocks, notes=notes or [])
