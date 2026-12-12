"""Run lead queries through an installed Beacon index, through Beacon's own Python API.

Beacon stays an optional companion: flatmeter imports it only when asked to search. The index
must exist already (``beacon --root ROOT index``); flatmeter only reads it, and writes exports
only when asked, through Beacon's exporter, under the corpus's own ``.beacon/`` folder.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .lineage import FlatmeterError

MARK = re.compile(r"</?mark>")


def open_index(root: Path) -> Any:
    try:
        from beacon.index import BeaconIndex
    except ImportError as exc:
        raise FlatmeterError(
            "beacon is unavailable in this Python environment; install it with "
            "`python -m pip install -e /path/to/beacon`") from exc
    index = BeaconIndex(Path(root))
    if not Path(index.db_path).exists():
        raise FlatmeterError(f"{root} has no beacon index yet; build it with "
                             f"`beacon --root {root} index`")
    return index


def _snippet(text: str, width: int = 220) -> str:
    flat = re.sub(r"\s+", " ", MARK.sub("", text or "")).strip()
    return flat if len(flat) <= width else flat[: width - 1] + "…"


def search_all(index: Any, queries: list[str], limit: int = 5,
               skip_paths: tuple[str, ...] = ()) -> list[dict]:
    """Every query's top hits; a query Beacon refuses keeps its error beside it.

    Hits whose path contains a ``skip_paths`` substring drop out, and a hit repeating an earlier
    hit's snippet (the PDF and the TeX source of one paper) folds into it.
    """
    results = []
    for query in queries:
        try:
            raw = index.search(query, limit=limit * 3 if skip_paths else limit * 2)
        except Exception as exc:  # Beacon raises ValueError on malformed phrases.
            results.append({"query": query, "hits": [], "error": str(exc)})
            continue
        hits, seen = [], set()
        for h in raw:
            if any(part in h.path for part in skip_paths):
                continue
            snippet = _snippet(h.snippet)
            key = re.sub(r"\W+", "", snippet.lower())[:120]
            if key and key in seen:
                continue
            seen.add(key)
            hits.append({"path": h.path, "rank": round(float(h.rank), 4), "snippet": snippet})
            if len(hits) == limit:
                break
        results.append({"query": query, "hits": hits})
    return results


def export_all(index: Any, queries: list[str], limit: int = 5) -> dict:
    """Write Beacon's own batch exports, one JSON per query, and return the receipts."""
    from beacon.batch import export_batch_queries

    report = export_batch_queries(index, queries, result_limit=limit)
    return {
        "batch_execution_id": report.batch_execution_id,
        "exports": [str(r.path) for r in report.receipts],
        "failures": [{"position": f.position, "query": f.query, "message": f.message}
                     for f in report.failures],
    }
