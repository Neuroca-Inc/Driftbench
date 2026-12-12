"""A short list of beacon queries for a person to run against the full corpus index.

``flatmeter queries`` gives every item its full ladder. This module sits on top of it: items
that speak about the same object merge into one lead, the leads rank, and each lead keeps its
two most precise queries. A precise query pairs a quoted phrase with a few broad terms; over a
large index that is what keeps a hit on the object instead of on every file sharing one word.
The second query for a lead prefers a translation into corpus vocabulary, so a lead reaches the
words the published work uses as well as the words the run used.
"""

from __future__ import annotations

import math
import re
import shlex
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .items import Item
from .leads import Leads

MERGE_OVERLAP = 0.34
LABEL_TERMS = 3
BACKGROUND_SHARE = 0.35
NEAR_COPY = 0.6


@dataclass
class Suggestion:
    label: str
    kind: str
    sentence: str
    sources: list[str]
    members: int
    score: float
    queries: list[str] = field(default_factory=list)


def own_terms(item: Item) -> list[str]:
    """The object terms an item merges on.

    A sentence naming three or more objects merges on its own terms. A shorter one ("Its
    across-cut difference is zero") leans on the sentences around it for its object, so it
    merges on the terms it borrowed from them as well.
    """
    own = [t for t in item.terms if t not in item.borrowed]
    return (own if len(own) >= 3 else item.terms)[:6]


def _overlap(a: set[str], b: set[str]) -> float:
    return len(a & b) / max(1, min(len(a), len(b)))


def _clusters(items: list[Item]) -> list[list[Item]]:
    """Items grouped by shared object terms; each item joins the strongest group it overlaps."""
    groups: list[tuple[set[str], list[Item]]] = []
    for item in items:  # items arrive strongest first
        mine = set(own_terms(item))
        best, best_overlap = None, 0.0
        for terms, members in groups:
            overlap = _overlap(mine, terms)
            if overlap > best_overlap:
                best, best_overlap = (terms, members), overlap
        if best is not None and best_overlap >= MERGE_OVERLAP and len(mine & best[0]) >= 2:
            best[0].update(mine)
            best[1].append(item)
        else:
            groups.append((set(mine), [item]))
    return [members for _, members in groups]


def _precise(query: str) -> bool:
    return '"' in query and query.count(" ") >= 2


def _words(query: str) -> frozenset[str]:
    return frozenset(query.replace('"', " ").split())


def _pick(lead: Item, members: list[Item], per_lead: int, taken: set[str]) -> list[str]:
    """The lead sentence's sharpest query first, then a corpus translation, then the rest."""
    own = [q for q in lead.queries if q not in taken]
    others = [q for it in members if it is not lead for q in it.queries if q not in taken]
    translated = [q for q in own[3:] + others if _precise(q)]
    ordered = ([q for q in own if _precise(q)][:1] + translated[:1] + [q for q in own if _precise(q)]
               + [q for q in others if _precise(q)] + own + others)
    picked: list[str] = []
    seen: list[frozenset[str]] = [_words(q) for q in taken]
    for q in ordered:
        words = _words(q)
        if any(len(words & w) / len(words | w) >= NEAR_COPY for w in seen):
            continue
        seen.append(words)
        picked.append(q)
        if len(picked) == per_lead:
            break
    return picked


def _representative(members: list[Item]) -> Item:
    """Among the strongest members, the sentence that names the most of its object.

    The run's own findings speak for a lead before its restart notes, which restate requests.
    """
    best = max(it.score for it in members)
    near = [it for it in members if it.score >= best - 1.0]
    return max(near, key=lambda it: (not it.source.startswith("custody/"), len(set(it.terms)),
                                     it.score))


def suggest(leads: Leads, top: int = 8, per_lead: int = 2) -> list[Suggestion]:
    """The strongest leads in a package, each with its most precise beacon queries."""
    ranked: list[tuple[Suggestion, Item, list[Item]]] = []
    spread = Counter(t for it in leads.items for t in set(own_terms(it)))
    background = {t for t, c in spread.items() if c > BACKGROUND_SHARE * max(1, len(leads.items))}
    for members in _clusters(leads.items):
        lead = _representative(members)
        counts = Counter(t for it in members for t in own_terms(it) if t not in background)
        order = {t: i for i, t in enumerate(lead.terms)}
        label_terms = sorted(counts, key=lambda t: (-counts[t], order.get(t, 99), t))[:LABEL_TERMS]
        if not label_terms:
            label_terms = lead.terms[:LABEL_TERMS]
        sources = list(dict.fromkeys(it.source for it in members))
        score = max(it.score for it in members) + 0.5 * math.log(len(members)) + 0.25 * (len(sources) - 1)
        ranked.append((Suggestion(label=" · ".join(label_terms), kind=lead.kind,
                                  sentence=lead.sentence, sources=sources,
                                  members=len(members), score=score), lead, members))
    ranked.sort(key=lambda triple: -triple[0].score)
    taken: set[str] = set()
    chosen: list[Suggestion] = []
    for suggestion, lead, members in ranked[:top]:
        suggestion.queries = _pick(lead, members, per_lead, taken)
        taken.update(suggestion.queries)
        if suggestion.queries:
            chosen.append(suggestion)
    return chosen


def _shell_path(path: Path | str) -> str:
    """A path quoted for the shell, with a leading ~ left bare so the shell expands it."""
    text = str(path)
    if re.fullmatch(r"~[\w./-]*", text):
        return text
    return shlex.quote(text)


def command(query: str, root: Path | None = None) -> str:
    """A shell line for one query: ``beacon [--root ROOT] search '...'``."""
    prefix = f"beacon --root {_shell_path(root)} search" if root else "beacon search"
    return f"{prefix} {shlex.quote(query)}"


def _short_source(rel: str) -> str:
    parts = rel.split("/")
    return parts[0] if len(parts) > 1 and parts[-1] != "report.md" else rel.rsplit("/", 1)[-1].removesuffix(".md")


def render_suggestions(leads: Leads, suggestions: list[Suggestion], root: Path | None = None,
                       beacon_out: Path | None = None) -> str:
    c = leads.counts()
    out = [f"Suggested beacon queries · {leads.title}",
           f"{len(suggestions)} leads from {len(leads.items)} items "
           f"({c['deferred']} deferred, {c['obstacle']} obstacle, {c['open']} open)", ""]
    for n, s in enumerate(suggestions, 1):
        where = ", ".join(dict.fromkeys(_short_source(r) for r in s.sources))
        out.append(f"{n}. {s.label}  ({s.kind}, {s.members} sentence{'s' if s.members != 1 else ''}: {where})")
        sentence = s.sentence if len(s.sentence) <= 150 else s.sentence[:149] + "…"
        out.append(f'   "{sentence}"')
        out.extend(f"   {command(q, root)}" for q in s.queries)
        out.append("")
    if beacon_out is not None:
        target = _shell_path(root) if root else "CORPUS"
        out.append(f"batch file: {beacon_out}")
        out.append(f"run all: beacon --root {target} batch --file {_shell_path(beacon_out)}")
    return "\n".join(out).rstrip() + "\n"


def suggestion_payload(suggestions: list[Suggestion]) -> list[dict]:
    return [{"label": s.label, "kind": s.kind, "sentence": s.sentence, "sources": s.sources,
             "sentences": s.members, "score": round(s.score, 3), "queries": s.queries}
            for s in suggestions]


def batch_lines(suggestions: list[Suggestion]) -> list[str]:
    lines: list[str] = []
    for s in suggestions:
        lines.extend(q for q in s.queries if q not in lines)
    return lines
