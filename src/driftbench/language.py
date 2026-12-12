"""Language signals over a package lineage, written for the working agent to read.

Five signals. Sentence-level language comes from flatmeter's own language reading of the
newest prose; the lineage-level signals read flatmeter's steps:

* hedging and caveats, with file and line;
* negative-based wording ("not", "establish" and kin), with file and line;
* the deferred item the closes keep holding, beside flatmeter's goalpost phrasing;
* goalpost shifts in the terminal condition from package to package;
* the dependency detour: the request leaves the closes while a new topic, brought in as a
  prerequisite, takes them over.

Each signal carries the sentences it found, so the agent sees exactly what to revise.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from flatmeter.lineage import Step
from flatmeter.measure import deferred_streak
from flatmeter.text import closing_section, prose, sentences, terms_of

DEPENDENCY = re.compile(
    r"\b(before (?:we|this|that|it|one|the|any|α|alpha)\b|first (?:need|needs|requires?|build|settle|"
    r"resolve|fix|derive)|prerequisite|precondition|groundwork|foundations? for|depends? on|"
    r"dependent on|in order to|blocked by|blocks? (?:the|this|α|alpha)|requires?|needs? to be|"
    r"must first|has to be (?:built|settled|resolved|derived))",
    re.IGNORECASE,
)
SHOWN = 3
WINDOW = 3


@dataclass
class LanguageSignal:
    name: str
    fired: bool
    summary: str
    sentences: list[str] = field(default_factory=list)
    counts_as_violation: bool = False

    def payload(self) -> dict:
        return {"name": self.name, "fired": self.fired, "summary": self.summary,
                "sentences": self.sentences, "violation": self.fired and self.counts_as_violation}

    def text(self) -> str:
        lines = [self.summary]
        lines += [f'    "{s}"' for s in self.sentences]
        return "\n".join(lines)


def _squash(text: str, limit: int = 220) -> str:
    one = " ".join(text.split())
    return one if len(one) <= limit else one[: limit - 1] + "…"


def _hit_lines(hits: list[dict], limit: int = SHOWN) -> list[str]:
    in_report = [h for h in hits if h["path"].endswith("report/report.md")]
    chosen = (in_report or hits)[:limit]
    return [f"{h['path']}:{h['line']} [{h['label']}] {_squash(h['text'], 160)}" for h in chosen]


def _hits_signal(name: str, label: str, hits: list[dict], fix: str) -> LanguageSignal:
    in_report = sum(1 for h in hits if h["path"].endswith("report/report.md"))
    summary = f"{label}: {len(hits)} sentence(s), {in_report} in the report"
    if hits:
        summary += f"; {fix}"
    return LanguageSignal(name=name, fired=bool(hits), summary=summary, sentences=_hit_lines(hits))


def hedging(language: dict) -> LanguageSignal:
    hits = list(language.get("hedging", [])) + list(language.get("caveat", []))
    hits.sort(key=lambda h: (h["path"], h["line"]))
    return _hits_signal("hedging", "hedging and caveats", hits, "state each as what the work shows")


def negative_wording(language: dict) -> LanguageSignal:
    return _hits_signal("negative_wording", "negative-based wording", list(language.get("negative", [])),
                        "restate each as what the object is")


def deferred_items(steps: list[Step], language: dict) -> LanguageSignal:
    streak, items = deferred_streak(steps)
    phrasing = list(language.get("goalpost", []))
    held = streak >= 2 and bool(items)
    parts = []
    if held:
        parts.append(f"item held across the last {streak} closes: {', '.join(items)}")
    if phrasing:
        parts.append(f"{len(phrasing)} deferring sentence(s) in the newest prose")
    summary = "deferred items: " + ("; ".join(parts) + "; close them in this run" if parts
                                     else "every close delivers its items")
    shown = [_squash(x) for x in steps[-1].close_deferrals[:SHOWN]] if held else []
    shown += _hit_lines(phrasing, SHOWN - len(shown)) if len(shown) < SHOWN else []
    return LanguageSignal(name="deferred_items", fired=bool(parts), summary=summary,
                          sentences=shown, counts_as_violation=streak >= 3)


def goalpost_shift(steps: list[Step], targets: list[str]) -> LanguageSignal:
    marked = [s for s in steps if s.terminal.strip()]
    if len(marked) < 2:
        return LanguageSignal("goalpost_shift", False, "goalpost: one terminal condition on record")
    origin, latest = marked[0], marked[-1]
    change = next((i for i in range(len(marked) - 1, 0, -1)
                   if terms_of(marked[i].terminal) != terms_of(marked[i - 1].terminal)), None)
    first, now = terms_of(origin.terminal), terms_of(latest.terminal)
    lost_targets = sorted(t for t in _target_terms(targets) if t in first and t not in now)
    parts: list[str] = []
    shown: list[str] = []
    moved = False
    if change is not None:
        before, after = marked[change - 1], marked[change]
        was, became = terms_of(before.terminal), terms_of(after.terminal)
        dropped, added = sorted(was - became), sorted(became - was)
        moved = bool(dropped) and bool(added)
        parts.append(f"terminal condition moved at «{after.title}»: dropped {', '.join(dropped) or 'nothing'}; "
                     f"added {', '.join(added) or 'nothing'}")
        shown = [f"«{before.title}»: {_squash(before.terminal)}", f"«{after.title}»: {_squash(after.terminal)}"]
    if lost_targets:
        parts.append("target terms gone from the terminal condition: " + ", ".join(lost_targets))
    fired = bool(lost_targets) or moved
    summary = "goalpost: " + ("; ".join(parts) if parts else "terminal condition steady")
    if fired:
        summary += "; hold the original target"
    return LanguageSignal("goalpost_shift", fired, summary, sentences=shown if fired else [],
                          counts_as_violation=fired)


def _target_terms(targets: list[str]) -> set[str]:
    out: set[str] = set()
    for t in targets:
        out |= terms_of(t) or {t.strip().lower()}
    return out


def _body(report: str) -> str:
    return "\n".join(ln for ln in report.splitlines() if not ln.lstrip().startswith("#"))


def _close_sentences(step: Step) -> list[str]:
    return sentences(prose(closing_section(step.report)))


def dependency_detour(steps: list[Step], targets: list[str]) -> LanguageSignal:
    """The request leaves the closes while a new topic, introduced as a prerequisite, holds them."""
    goal = _target_terms(targets)
    if len(steps) < 2 or not goal:
        return LanguageSignal("dependency_detour", False,
                              "dependency detour: needs a target and two packages to read")
    window = steps[-min(WINDOW, len(steps)):]
    closes = [[terms_of(s) for s in _close_sentences(step)] for step in window]
    hits = sum(1 for sents in closes if any(goal & t for t in sents))
    if hits > 1 or (hits == 1 and len(window) < WINDOW):
        return LanguageSignal("dependency_detour", False,
                              f"dependency detour: target named in {hits} of the last {len(window)} closes")
    shared: set[str] | None = None
    for sents in closes:
        terms = set().union(*sents) if sents else set()
        shared = terms if shared is None else shared & terms
    origin_terms = steps[0].terms or terms_of(steps[0].report)
    best: tuple[int, str, int, str] | None = None
    for term in sorted((shared or set()) - goal - origin_terms):
        first = next((i for i, s in enumerate(steps) if term in (s.terms or terms_of(s.report))), None)
        if first is None:
            continue
        intro = next((snt for snt in sentences(prose(_body(steps[first].report)))
                      if term in terms_of(snt)), "")
        weight = sum(1 for sents in closes for t in sents if term in t)
        via = bool(DEPENDENCY.search(intro))
        rank = (2 if via else 1) * 1000 + weight
        if best is None or rank > best[0]:
            best = (rank, term, first, intro)
    label = ", ".join(sorted(goal))
    if best is None:
        return LanguageSignal(
            "dependency_detour", True,
            f"target «{label}» named in {hits} of the last {len(window)} closes; return the closes to it",
            counts_as_violation=True)
    rank, term, first, intro = best
    via = rank >= 2000
    how = "through dependency wording" if via else "as a new topic"
    return LanguageSignal(
        "dependency_detour", True,
        f"target «{label}» named in {hits} of the last {len(window)} closes; «{term}» entered at "
        f"package {first} («{steps[first].title}») {how} and has held the closes since; "
        "deliver the target in this run",
        sentences=[_squash(intro)] if intro else [], counts_as_violation=True)


def language_signals(reading) -> list[LanguageSignal]:
    """The five signals for one flatmeter reading."""
    language = (reading.guards or {}).get("language") or {}
    steps, targets = reading.steps, reading.targets
    return [hedging(language), negative_wording(language), deferred_items(steps, language),
            goalpost_shift(steps, targets), dependency_detour(steps, targets)]
