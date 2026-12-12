"""The drift vector: direction from the gate log, magnitude from flatmeter's lineage reading.

This module is the auditor's face of DriftBench. Direction says where the work pushed against
the canon: which gates blocked, on which files, how often. Magnitude says how far the work
moved: traced gain per run, its ratio, closing progress and the deferred item the closes keep
returning to. Both arrive as signals for the auditor to weigh; the next prompt to the worker
is the auditor's to write.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from . import log as gate_log

BARS = "▁▂▃▄▅▆▇█"


def sparkline(values: list[float]) -> str:
    if not values:
        return ""
    top = max(values)
    if top <= 0:
        return BARS[0] * len(values)
    return "".join(BARS[min(len(BARS) - 1, round((len(BARS) - 1) * v / top))] for v in values)


@dataclass
class Direction:
    runs: list[dict] = field(default_factory=list)

    @property
    def blocked(self) -> list[dict]:
        return [r for r in self.runs if not r["passed"]]

    def by_gate(self) -> Counter:
        return Counter(b["gate"] for r in self.runs for b in r["blocks"])

    def by_path(self) -> Counter:
        return Counter(b["path"] for r in self.runs for b in r["blocks"] if b["path"])

    def by_section(self) -> Counter:
        out: Counter = Counter()
        for r in self.runs:
            for b in r["blocks"]:
                err = b["error"]
                if "«" in err and "»" in err and b["path"]:
                    out[f"{b['path']} «{err.split('«', 1)[1].split('»', 1)[0]}»"] += 1
        return out

    def passing_streak(self) -> int:
        streak = 0
        for r in reversed(self.runs):
            if not r["passed"]:
                break
            streak += 1
        return streak

    def signals(self) -> list[str]:
        if not self.runs:
            return ["direction: the gate log holds no runs yet"]
        gates = self.by_gate()
        if gates:
            head = (f"direction: {len(self.blocked)} of the last {len(self.runs)} gate run(s) blocked; "
                    + ", ".join(f"{g} {n}" for g, n in sorted(gates.items())))
        else:
            head = f"direction: all {len(self.runs)} gate run(s) passed"
        out = [
            head,
            "blocks per run: " + sparkline([len(r["blocks"]) for r in self.runs])
            + f"  (oldest {self.runs[0]['ts']}, newest {self.runs[-1]['ts']})",
            f"passing streak: {self.passing_streak()} run(s)",
        ]
        paths = self.by_path().most_common(5)
        if paths:
            out.append("files the work pushes against: " + ", ".join(f"{p} ({n})" for p, n in paths))
        sections = self.by_section().most_common(5)
        if sections:
            out.append("sections the work pushes against: " + ", ".join(f"{s} ({n})" for s, n in sections))
        pins = [r["lock_sha"] for r in self.runs if r["lock_sha"]]
        if len(set(pins)) > 1:
            out.append(f"lock resealed {len(set(pins)) - 1} time(s) across these runs")
        return out

    def payload(self) -> dict:
        return {
            "runs": len(self.runs), "blocked": len(self.blocked),
            "by_gate": dict(self.by_gate()), "by_path": dict(self.by_path()),
            "by_section": dict(self.by_section()), "passing_streak": self.passing_streak(),
            "blocks_per_run": [len(r["blocks"]) for r in self.runs],
            "timeline": [{"id": r["id"], "ts": r["ts"], "passed": r["passed"],
                          "blocks": len(r["blocks"]), "head": r["head"]} for r in self.runs],
        }


def direction(log_path: Path, last: int = 20) -> Direction:
    return Direction(gate_log.runs(Path(log_path), last))


def magnitude_signals(reading) -> list[str]:
    """The lineage-motion lines of a flatmeter reading, lifted to the top of the vector."""
    steps = reading.steps
    latest = steps[-1]
    ser = reading.series
    out = [f"magnitude: {len(steps)} package(s) in the lineage; body shape {latest.pattern}"]
    gains = ser.get("gains") or []
    if gains:
        out.append("traced gain per run: " + sparkline([g or 0.0 for g in gains]) + "  "
                   + ", ".join(f"{g:.1f}" for g in gains))
    r = ser.get("r")
    if r is not None:
        tail = ""
        if r < 1 and ser.get("projected_in_latest_steps") is not None:
            tail = f"; the whole future tail equals {ser['projected_in_latest_steps']:.1f} latest-size run(s)"
        out.append(f"gain ratio r = {r:.2f}{tail}")
    out.append(f"closing progress: {len(latest.close_radial)} new traced number(s) in plain close sentences")
    if reading.referent:
        out.append("deferred item held across the last 3 closes: " + ", ".join(reading.referent))
    return out


@dataclass
class Vector:
    direction: Direction
    reading: object | None = None
    decay: object | None = None

    def signals(self) -> list[str]:
        out = self.direction.signals()
        if self.decay is not None:
            out.append(self.decay.summary())
        if self.reading is not None:
            out += magnitude_signals(self.reading)
        return out

    def text(self) -> str:
        lines = ["DriftBench vector", "", "Direction (gate log):"]
        lines += [f"  - {s}" for s in self.direction.signals()]
        if self.decay is not None:
            lines.append(f"  - {self.decay.summary()}")
        if self.reading is not None:
            lines += ["", "Magnitude (flatmeter lineage):"]
            lines += [f"  - {s}" for s in magnitude_signals(self.reading)]
            lines += ["", "Full lineage reading:", "", self.reading.text()]
        return "\n".join(lines)

    def payload(self) -> dict:
        return {
            "direction": self.direction.payload(),
            "direction_signals": self.direction.signals(),
            "decay": self.decay.payload() if self.decay is not None else None,
            "magnitude_signals": magnitude_signals(self.reading) if self.reading is not None else None,
            "lineage": self.reading.payload() if self.reading is not None else None,
        }


def read_vector(log_path: Path, package: str | Path | None = None, last: int = 20, **meter) -> Vector:
    """Direction from the gate log and, given a package, magnitude from its lineage."""
    from .decay import decay_curve
    reading = None
    lineage = None
    if package is not None:
        from flatmeter import analyze
        reading = analyze(package, **{k: v for k, v in meter.items() if v})
        lineage = reading.steps[0].title
    curve = decay_curve(Path(log_path), lineage)
    return Vector(direction=direction(log_path, last), reading=reading,
                  decay=curve if curve.bins else None)
