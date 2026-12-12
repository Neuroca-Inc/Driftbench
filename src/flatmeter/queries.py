"""Beacon queries for open, obstacle and deferred items.

Beacon (Neuroca-Inc/beacon) ranks files with SQLite FTS5 BM25. Unquoted terms are broad OR-prefix
terms; a quoted phrase must appear in order; a mixed query needs every quoted phrase and at
least one broad term. Each item gets a short ladder of queries, from narrow to broad:

1. its heaviest phrase, quoted, with the item's most distinctive terms;
2. its second phrase, quoted, with fewer terms;
3. the distinctive terms alone, broad;
4. up to two translations into corpus vocabulary, so a run's local jargon reaches the
   words the published corpus uses for the same object.

The vocabulary is a plain JSON map from a stem the run uses to phrases the corpus uses.
The default map ships with the package; ``--vocab`` adds or replaces entries.
"""

from __future__ import annotations

import json
import re
from importlib import resources
from pathlib import Path

from .items import Item

MAX_PER_ITEM = 5


def load_vocabulary(extra: Path | None = None, use_default: bool = True) -> dict[str, list[str]]:
    vocab: dict[str, list[str]] = {}
    if use_default:
        text = resources.files("flatmeter").joinpath("vocabulary.json").read_text(encoding="utf-8")
        vocab.update(json.loads(text))
    if extra is not None:
        vocab.update(json.loads(Path(extra).read_text(encoding="utf-8")))
    return {k.lower(): [p for p in v if p.strip()] for k, v in vocab.items()
            if not k.startswith("_")}


def _clean(text: str) -> str:
    return re.sub(r'["\s]+', " ", text).strip().lower()


def _quoted(phrase: str) -> str:
    phrase = _clean(phrase)
    return f'"{phrase}"' if " " in phrase else phrase


def ladder(item: Item, vocab: dict[str, list[str]]) -> list[str]:
    terms = [_clean(t) for t in item.terms if _clean(t)]
    queries: list[str] = []
    for i, phrase in enumerate(item.phrases[:2]):
        inside = set(phrase.lower().split())
        extra = [t for t in terms if t not in inside][: 3 - i]
        if extra:
            queries.append(" ".join([_quoted(phrase)] + extra))
        else:
            queries.append(_quoted(phrase))
    if terms:
        queries.append(" ".join(terms[:5]))
    seen_stems: set[str] = set()
    for term in terms:
        for stem, phrases in vocab.items():
            if stem in seen_stems or not (term == stem or term.startswith(stem)):
                continue
            seen_stems.add(stem)
            anchor = [t for t in terms if t != term][:2]
            for phrase in phrases[:1]:
                queries.append(" ".join([_quoted(phrase)] + anchor) if anchor else _quoted(phrase))
        if len(seen_stems) >= 2:
            break
    out: list[str] = []
    for q in queries:
        if q and q not in out:
            out.append(q)
    return out[:MAX_PER_ITEM]


def attach_queries(items: list[Item], vocab: dict[str, list[str]]) -> list[str]:
    """Give each item its ladder and return every query once, in item rank order."""
    batch: list[str] = []
    for item in items:
        item.queries = ladder(item, vocab)
        for q in item.queries:
            if q not in batch:
                batch.append(q)
    return batch


def batch_file_text(queries: list[str]) -> str:
    """One query per line, the multiline form ``beacon batch --file`` reads."""
    return "\n".join(queries) + ("\n" if queries else "")
