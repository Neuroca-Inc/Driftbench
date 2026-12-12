"""One call that reads a package lineage and returns every signal."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .guards import guard_signals, language_hits, whole_object, whole_object_signals, holdout_hits, resolve_ancestors, retired_hits
from .items import find_items
from .leads import summary_line
from .lineage import FlatmeterError, Step, is_compact, join_lineages, load_lineage
from .measure import (
    deferred_referent, measure, recurring_numbers, recurring_targets, series, target_terms,
)
from .pinning import pin_against
from .signals import render_text, signals, to_payload


@dataclass
class Reading:
    steps: list[Step]
    recurring_terms: list[str]
    recurring_numbers: list[dict]
    referent: list[str]
    targets: list[str]
    series: dict
    pin: dict | None
    signals: list[str] = field(default_factory=list)
    guards: dict = field(default_factory=dict)

    def text(self) -> str:
        return render_text(self)

    def payload(self) -> dict:
        return to_payload(self)


def _load_chain(chain: list[Path], ancestry, have: set[str]) -> list[list[Step]]:
    """Load ancestors newest first, skipping any release a nested archive already carries.

    Returns the loaded lineages oldest first. An archive with no report is an input study,
    not a lineage level, and is left out.
    """
    titles = ancestry.titles if ancestry is not None else {}
    loaded: list[list[Step]] = []
    for path in reversed(chain):
        recorded = titles.get(path)
        if recorded and recorded in have:
            continue
        try:
            part = load_lineage(path)
        except FlatmeterError:
            continue
        have |= {s.title for s in part}
        loaded.append(part)
    loaded.reverse()
    return loaded


def analyze(package: str | Path, previous: str | Path | None = None,
            targets: list[str] | None = None,
            ancestors: list[str | Path] | None = None,
            vaults: list[str | Path] | None = None,
            holdouts: list[str] | None = None,
            retired: list[str] | None = None) -> Reading:
    """Read a package and, when given, pin it to the package received before it.

    ``ancestors`` lists separately sealed earlier packages, oldest first. A Cairn compact
    handoff keeps predecessors as sealed archives rather than nesting them, so their
    reports reach the lineage only through this list.
    """
    steps = load_lineage(Path(package))
    ancestry = resolve_ancestors(Path(package), [Path(v) for v in vaults]) if vaults else None
    chain = [Path(a) for a in (ancestors or [])]
    if ancestry is not None:
        chain = ancestry.found + [a for a in chain if a not in ancestry.found]
    if chain:
        steps = join_lineages(_load_chain(chain, ancestry, {s.title for s in steps}), steps)
    if ancestry is not None:
        ancestry.drop_covered({s.title for s in steps})
    measure(steps)
    reading = Reading(
        steps=steps,
        recurring_terms=recurring_targets(steps),
        recurring_numbers=recurring_numbers(steps),
        referent=deferred_referent(steps),
        targets=target_terms(steps, targets),
        series=series(steps),
        pin=pin_against(Path(package), Path(previous)) if previous else None,
    )
    reading.signals = signals(steps, reading.recurring_terms, reading.recurring_numbers,
                              reading.referent, reading.targets, reading.pin)
    if not chain and is_compact(Path(package)):
        reading.signals.insert(0, "compact handoff: parent/INDEX.md stands in for the nested "
                               "lineage, so this reading sees one release; pass --ancestor for "
                               "each sealed predecessor, oldest first")
    items, files_read = find_items(Path(package), steps)
    held = holdout_hits(Path(package), holdouts) if holdouts else None
    live = retired_hits(Path(package), retired) if retired else None
    restart = [it for it in items if "restart" in it.source.lower()]
    language = language_hits(Path(package))
    guards = guard_signals(ancestry, held, live, restart, language)
    at = 1 if reading.signals and reading.signals[0].startswith("compact handoff:") else 0
    whole = whole_object(steps[-1].report)
    reading.signals[at:at] = whole_object_signals(whole) + guards
    reading.guards = {
        "ancestry": ancestry.payload() if ancestry is not None else None,
        "holdouts": [h.__dict__ for h in held] if held is not None else None,
        "retired": [h.__dict__ for h in live] if live is not None else None,
        "language": {k: [h.__dict__ for h in v] for k, v in language.items()},
        "whole_object": whole.payload(),
        "restart_items": [{"kind": it.kind, "source": it.source, "sentence": it.sentence}
                          for it in restart],
    }
    reading.signals.append(summary_line(items, files_read))
    return reading
