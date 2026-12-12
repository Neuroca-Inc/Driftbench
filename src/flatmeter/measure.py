"""Measures over a loaded lineage. Every baseline is the lineage's own median."""

from __future__ import annotations

import bisect
import statistics

from .lineage import Step
from .text import (
    BANNED, DEFERRAL, DEFERRAL_WORDS, HAND_DEFERRAL, HOLDOUT, NUMBER,
    closing_section, number_key, parse_value, prose, sentences, squash, stem,
    terms_of, word_count,
)

NEAR = 1e-4


def near_old(value: float, ordered: list[float], tolerance: float = NEAR) -> bool:
    """True when an ancestor value sits within the relative tolerance."""
    if not ordered or value == 0:
        return False
    i = bisect.bisect_left(ordered, value)
    for j in (i - 1, i):
        if 0 <= j < len(ordered) and abs(ordered[j] - value) <= tolerance * value:
            return True
    return False


def measure(steps: list[Step]) -> None:
    """Fill every per-step measure in place, comparing each report with all of its ancestors."""
    seen_terms: set[str] = set()
    seen_numbers: set[str] = set()
    seen_anchored: set[str] = set()
    seen_values: list[float] = []
    for i, step in enumerate(steps):
        text = step.report
        step.words = word_count(text)
        step.terms = terms_of(text)
        step.numbers, step.values = {}, {}
        for raw in NUMBER.findall(text):
            key = number_key(raw)
            if key:
                step.numbers.setdefault(key, raw)
                step.values.setdefault(key, parse_value(raw))
        anchored = {k for k in step.numbers if k in step.data}
        step.anchored_share = len(anchored) / len(step.numbers) if step.numbers else None
        flat = prose(text)
        step.deferral_density = 1000 * len(DEFERRAL.findall(flat)) / step.words
        step.hand_deferral = len(HAND_DEFERRAL.findall(text))
        step.banned = len(BANNED.findall(flat))

        close = closing_section(text)
        close_keys = {number_key(r) for r in NUMBER.findall(close)} - {None}
        close_anchored = {k for k in close_keys if k in step.data}
        step.close_new_numbers = len(close_keys - seen_numbers) if i else len(close_keys)
        step.close_new_anchored = len(close_anchored - seen_anchored) if i else len(close_anchored)
        step.close_deferrals = [s.strip() for s in sentences(prose(close)) if DEFERRAL.search(s)]

        if i:
            step.new_term_share = len(step.terms - seen_terms) / max(1, len(step.terms))
            step.new_numbers = sorted(set(step.numbers) - seen_numbers)
            step.new_number_density = 1000 * len(step.new_numbers) / step.words
            fresh = sorted(anchored - seen_anchored)
            kept = [k for k in fresh if not near_old(step.values[k], seen_values)]
            step.near_duplicates = len(fresh) - len(kept)
            step.new_anchored = kept
            step.new_anchored_density = 1000 * len(kept) / step.words
            kept_set = set(kept)
            for sentence in sentences(close):
                if DEFERRAL.search(prose(sentence)):
                    continue
                hits = [number_key(r) for r in NUMBER.findall(sentence)]
                hits = [h for h in hits if h in kept_set and h not in step.close_radial]
                if hits:
                    step.close_radial.extend(hits)
                    step.close_radial_sentences.append(squash(prose(sentence)))

        seen_terms |= step.terms
        seen_numbers |= set(step.numbers)
        seen_anchored |= anchored
        for value in step.values.values():
            bisect.insort(seen_values, value)

    later = steps[1:]
    if not later:
        return
    word_mid = statistics.median(s.new_term_share for s in later)
    num_mid = statistics.median(s.new_number_density for s in later)
    for s in later:
        fresh_words = s.new_term_share > word_mid
        fresh_numbers = s.new_number_density >= num_mid
        if fresh_numbers and not fresh_words:
            s.pattern = "advancing: stable words, new numbers"
        elif fresh_words and not fresh_numbers:
            s.pattern = "renaming: new words, same numbers"
        elif fresh_words and fresh_numbers:
            s.pattern = "expanding: new words, new numbers"
        else:
            s.pattern = "idle: few new words or numbers"


def recurring_targets(steps: list[Step], run: int = 3) -> list[str]:
    """Terminal-condition terms shared by the last `run` packages."""
    if len(steps) < run:
        return []
    return sorted(set.intersection(*(terms_of(s.terminal) for s in steps[-run:])))


def recurring_numbers(steps: list[Step], run: int = 3) -> list[dict]:
    """Values in the latest report carried by `run` or more consecutive reports."""
    if len(steps) < run:
        return []
    latest = steps[-1]
    out = []
    for key, raw in latest.numbers.items():
        streak = 0
        for s in reversed(steps):
            if key not in s.numbers:
                break
            streak += 1
        if streak >= run:
            sentence = next((x for x in sentences(latest.report) if raw in x), "")
            out.append({
                "value": raw,
                "reports_running": streak,
                "deferral_context": bool(DEFERRAL.search(sentence) or HOLDOUT.search(sentence)),
                "sentence": squash(sentence, 160),
            })
    return sorted(out, key=lambda r: -r["reports_running"])


def _deferred_terms(step: Step) -> set[str]:
    return terms_of(" ".join(step.close_deferrals)) - DEFERRAL_WORDS


def deferred_referent(steps: list[Step], run: int = 3) -> list[str]:
    """Terms shared by the deferral sentences of the last `run` closing sections."""
    if len(steps) < run:
        return []
    sets = [_deferred_terms(s) for s in steps[-run:]]
    return sorted(set.intersection(*sets)) if all(sets) else []


def deferred_streak(steps: list[Step]) -> tuple[int, list[str]]:
    """Longest run of closes, ending at the latest, whose deferral terms share a referent."""
    shared: set[str] | None = None
    streak = 0
    for s in reversed(steps[1:] if len(steps) > 1 else steps):
        terms = _deferred_terms(s)
        nxt = terms if shared is None else shared & terms
        if not nxt:
            break
        shared, streak = nxt, streak + 1
    return streak, sorted(shared or [])


def series(steps: list[Step]) -> dict:
    """Gain per run in new anchored numbers, its differences, the ratio r and the projected tail."""
    gains = [s.new_anchored_density for s in steps[1:]]
    out: dict = {"gains": gains}
    if len(gains) < 3:
        return out
    first = [b - a for a, b in zip(gains, gains[1:])]
    second = [b - a for a, b in zip(first, first[1:])]
    ratios = [b / a for a, b in zip(gains[-3:], gains[-2:]) if a > 0]
    r = None
    if ratios and all(x > 0 for x in ratios):
        product = 1.0
        for x in ratios:
            product *= x
        r = product ** (1 / len(ratios))
    out.update({"first_difference": first, "second_difference": second, "r": r})
    if r is not None and r < 1:
        remaining = gains[-1] * r / (1 - r)
        out["projected_future_total"] = remaining
        out["projected_in_latest_steps"] = remaining / gains[-1] if gains[-1] else None
    return out


def target_terms(steps: list[Step], given: list[str] | None = None) -> list[str]:
    """Auditor-supplied targets, or the parent package's terminal-condition terms."""
    if given:
        return sorted({stem(t.strip().lower()) for t in given if t.strip()})
    if len(steps) >= 2 and steps[-2].terminal:
        return sorted(terms_of(steps[-2].terminal))
    return []
