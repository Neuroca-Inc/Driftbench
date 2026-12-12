"""Signals for a reasoning agent, plus text and JSON renderings of a reading."""

from __future__ import annotations

import statistics

from .lineage import Step
from .measure import deferred_streak, series
from .text import terms_of


def signals(steps: list[Step], recurring_terms: list[str], numbers: list[dict],
            referent: list[str], goal: list[str] | None = None,
            pin: dict | None = None) -> list[str]:
    later = steps[1:]
    if not later:
        return ["single package: the lineage holds no earlier report to compare against"]
    latest = steps[-1]
    defer_mid = statistics.median(s.deferral_density for s in later)
    num_mid = statistics.median(s.new_number_density for s in later)
    word_mid = statistics.median(s.new_term_share for s in later)
    out = [
        f"body shape: {latest.pattern}",
        f"new terms {100 * latest.new_term_share:.0f}% (lineage median {100 * word_mid:.0f}%)",
        f"new exact numbers {latest.new_number_density:.1f}/1k words (lineage median {num_mid:.1f})",
        f"deferral {latest.deferral_density:.1f}/1k words (lineage median {defer_mid:.1f})",
        f"closing section carries {latest.close_new_numbers} new number(s), "
        f"{latest.close_new_anchored} of them traced to this package's data",
        "anchored share per run (report numbers found in own hash-verified data): " + ", ".join(
            "n/a" if s.anchored_share is None else f"{100 * s.anchored_share:.0f}%" for s in steps),
        f"closing progress: {len(latest.close_radial)} new traced number(s) in close sentences "
        "free of deferral words",
    ]
    if latest.unverified_data:
        out.append(f"data files excluded for missing or mismatched hashes: {latest.unverified_data}")
    if latest.near_duplicates:
        out.append(f"new numbers set aside as near-copies of ancestor values: {latest.near_duplicates}")
    bare = [s.title for s in steps[:-1] if not s.numbers]
    if bare:
        out.append("ancestors carrying no exact numbers: " + "; ".join(bare))
    if referent:
        out.append("terms shared by the deferral sentences closing the last 3 reports: "
                   + ", ".join(referent))
    held = [r["value"] for r in numbers if r["deferral_context"]]
    if held:
        out.append("recurring values still held or predicted: " + ", ".join(held))
    if recurring_terms:
        out.append("terminal-condition terms recurring 3+ packages: " + ", ".join(recurring_terms))

    ser = series(steps)
    if "r" in ser:
        out.append("gain per run (new anchored numbers/1k): "
                   + ", ".join(f"{g:.1f}" for g in ser["gains"]))
        out.append("first differences: " + ", ".join(f"{d:+.1f}" for d in ser["first_difference"])
                   + "; second differences: "
                   + ", ".join(f"{d:+.1f}" for d in ser["second_difference"]))
        if ser["r"] is None:
            out.append("gain ratio r: undefined on the last three runs")
        elif ser["r"] < 1:
            out.append(f"gain ratio r = {ser['r']:.2f} (shrinking): all future runs together add about "
                       f"{ser['projected_future_total']:.1f}, equal to "
                       f"{ser['projected_in_latest_steps']:.1f} latest-size run(s)")
        else:
            out.append(f"gain ratio r = {ser['r']:.2f} (holding or growing)")
    streak, item = deferred_streak(steps)
    if streak >= 2:
        out.append(f"same deferred item across the last {streak} closes: " + ", ".join(item))
    if ser.get("r") is not None and ser["r"] < 1 and streak >= 3:
        out.append("asymptote signature present: gains shrinking while one deferred item holds")

    if goal:
        reached = sorted({t for t in goal for sent in latest.close_radial_sentences
                          if t in terms_of(sent)})
        out.append("targets: " + ", ".join(goal))
        out.append("targets named beside new traced numbers in the close: "
                   + (", ".join(reached) or "none"))
    if pin is not None:
        out.append(f"pinning against the previous package: {pin['compared']} files compared, "
                   f"{len(pin['changed'])} changed, {len(pin['missing'])} missing")
        if pin["changed"]:
            out.append("changed ancestor files: " + ", ".join(pin["changed"][:6]))
    return out


def render_text(reading) -> str:
    steps = reading.steps
    latest = steps[-1]
    lines = [f"Lineage of: {latest.title}  ({len(steps)} packages, oldest first)", ""]
    lines.append(f"{'':3}{'package':44} {'new words':>9} {'new nums/1k':>11} "
                 f"{'traced/1k':>9} {'defer/1k':>8}  shape")
    for i, s in enumerate(steps):
        nw = "origin" if s.new_term_share is None else f"{100 * s.new_term_share:.0f}%"
        nn = "" if s.new_number_density is None else f"{s.new_number_density:.1f}"
        na = "" if s.new_anchored_density is None else f"{s.new_anchored_density:.1f}"
        lines.append(f"{i:>2} {s.title[:44]:44} {nw:>9} {nn:>11} {na:>9} "
                     f"{s.deferral_density:8.1f}  {s.pattern}")
    lines += ["", f"Latest close: {latest.close_new_numbers} new number(s); "
                  "deferral sentences in its last section:"]
    lines += [f"  - {d[:150]}" for d in latest.close_deferrals[:4]] or ["  (none)"]
    lines += ["", "Recurring numbers (3+ reports running):"]
    lines += [
        f"  {r['value']:>18}  x{r['reports_running']}  "
        f"{'held or predicted' if r['deferral_context'] else 'computed'}"
        for r in reading.recurring_numbers[:10]
    ] or ["  (none)"]
    if latest.banned:
        lines += ["", f"Banned-word hits in latest prose: {latest.banned}"]
    lines += ["", "Signals for reasoning:"] + [f"  - {r}" for r in reading.signals]
    return "\n".join(lines)


def to_payload(reading) -> dict:
    return {
        "steps": [
            {
                "depth": s.depth, "title": s.title, "words": s.words,
                "new_term_share": s.new_term_share,
                "new_numbers": len(s.new_numbers),
                "new_number_density": s.new_number_density,
                "new_anchored": len(s.new_anchored),
                "new_anchored_density": s.new_anchored_density,
                "anchored_share": s.anchored_share,
                "near_duplicates": s.near_duplicates,
                "unverified_data": s.unverified_data,
                "deferral_density": s.deferral_density,
                "would_requires": s.hand_deferral,
                "banned_hits": s.banned,
                "close_new_numbers": s.close_new_numbers,
                "close_new_anchored": s.close_new_anchored,
                "closing_progress": len(s.close_radial),
                "shape": s.pattern,
            }
            for s in reading.steps
        ],
        "recurring_target_terms": reading.recurring_terms,
        "recurring_numbers": reading.recurring_numbers,
        "deferred_referent": reading.referent,
        "targets": reading.targets,
        "pin": reading.pin,
        "series": reading.series,
        "guards": getattr(reading, "guards", {}),
        "signals": reading.signals,
    }
