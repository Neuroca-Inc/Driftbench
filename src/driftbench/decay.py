"""Constraint decay over audits: compliance against depth, fitted to an exponential.

Ported from DriftBench 0.3.0's analysis module, with audits as the unit. Depth is the audit's
position: a package's place in its lineage, or the ordinal of a repository audit. Git-derived
axes sit beside it for repositories. The headline number is the constraint half-life: the
depth at which compliance falls to half its opening value. Read r² before the half-life.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

from . import log as gate_log

AXES = ("depth", "files_touched", "lines_changed", "elapsed_s")


@dataclass
class Bin:
    lower: float
    upper: float
    audits: int
    violations: int

    @property
    def compliance(self) -> float:
        return 1.0 - self.violations / self.audits if self.audits else float("nan")

    def payload(self) -> dict:
        return {"lower": self.lower, "upper": self.upper, "audits": self.audits,
                "violations": self.violations, "compliance": self.compliance}


@dataclass
class DecayCurve:
    axis: str
    lineage: str | None
    bins: list[Bin] = field(default_factory=list)
    half_life: float | None = None
    decay_rate: float | None = None
    r_squared: float | None = None
    opening: float | None = None

    @property
    def total(self) -> int:
        return sum(b.audits for b in self.bins)

    def summary(self) -> str:
        who = f"«{self.lineage}»" if self.lineage else "all lineages"
        if not self.bins:
            return f"constraint decay ({who}): no audits on record"
        overall = 1.0 - sum(b.violations for b in self.bins) / self.total
        if self.decay_rate is None:
            return (f"constraint decay ({who}, {self.axis}): {self.total} audit(s), compliance "
                    f"{100 * overall:.0f}%; three nonempty bins with compliance above zero fit a curve")
        if self.half_life is None:
            return (f"constraint decay ({who}, {self.axis}): compliance holds or rises with depth "
                    f"(rate {self.decay_rate:+.3f}, r² {self.r_squared:.2f}, {self.total} audits)")
        return (f"constraint half-life ({who}): {self.half_life:.1f} {self.axis} "
                f"(rate {self.decay_rate:.3f}, r² {self.r_squared:.2f}, {self.total} audits)")

    def payload(self) -> dict:
        return {"axis": self.axis, "lineage": self.lineage, "audits": self.total,
                "half_life": self.half_life, "decay_rate": self.decay_rate,
                "r_squared": self.r_squared, "opening": self.opening,
                "bins": [b.payload() for b in self.bins], "summary": self.summary()}


def fit_exponential(points: list[tuple[float, float]]) -> tuple[float, float, float] | None:
    """Least squares of log c = log c0 - k d. Returns (c0, k, r²) from three or more points above zero."""
    usable = [(d, math.log(c)) for d, c in points if c > 0.0]
    if len(usable) < 3:
        return None
    n = len(usable)
    md = sum(d for d, _ in usable) / n
    my = sum(y for _, y in usable) / n
    sxx = sum((d - md) ** 2 for d, _ in usable)
    if sxx == 0.0:
        return None
    sxy = sum((d - md) * (y - my) for d, y in usable)
    slope = sxy / sxx
    intercept = my - slope * md
    ss_tot = sum((y - my) ** 2 for _, y in usable)
    ss_res = sum((y - (intercept + slope * d)) ** 2 for d, y in usable)
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0
    return math.exp(intercept), -slope, r2


def curve_from_rows(rows: list[dict], axis: str = "depth", bins: int = 8,
                    lineage: str | None = None) -> DecayCurve:
    if axis not in AXES:
        raise ValueError(f"axis is one of {', '.join(AXES)}")
    pts = [(float(r[axis]), bool(r["violated"])) for r in rows if r.get(axis) is not None]
    out = DecayCurve(axis=axis, lineage=lineage)
    if not pts:
        return out
    low, high = min(p[0] for p in pts), max(p[0] for p in pts)
    width = (high - low) / bins if high > low else 1.0
    counts = [[0, 0] for _ in range(bins)]
    for depth, bad in pts:
        i = min(bins - 1, int((depth - low) / width)) if high > low else 0
        counts[i][0] += 1
        counts[i][1] += int(bad)
    out.bins = [Bin(low + i * width, low + (i + 1) * width, n, v) for i, (n, v) in enumerate(counts) if n]
    fit = fit_exponential([((b.lower + b.upper) / 2, b.compliance) for b in out.bins])
    if fit is None:
        return out
    c0, rate, r2 = fit
    out.opening, out.decay_rate, out.r_squared = c0, rate, r2
    out.half_life = math.log(2) / rate if rate > 0 else None
    return out


def decay_curve(log_path: Path, lineage: str | None = None, axis: str = "depth",
                bins: int = 8) -> DecayCurve:
    return curve_from_rows(gate_log.audits(Path(log_path), lineage), axis, bins, lineage)
