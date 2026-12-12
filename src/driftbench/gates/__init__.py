"""The gate chain's checks, cheapest first."""

from .base import Block, Context, Gate, GateResult
from .canon import CanonGate
from .invariants import InvariantGate
from .semantic import SemanticGate
from .syntax import SyntaxGate

GATES: tuple[type[Gate], ...] = (CanonGate, SyntaxGate, SemanticGate, InvariantGate)
NAMES = tuple(g.name for g in GATES)

__all__ = ["Block", "CanonGate", "Context", "GATES", "Gate", "GateResult", "InvariantGate",
           "NAMES", "SemanticGate", "SyntaxGate"]
