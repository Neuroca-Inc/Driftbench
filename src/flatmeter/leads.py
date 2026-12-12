"""Leads: a package's open, obstacle and deferred items, each with Beacon queries into a corpus."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .items import Item, find_items
from .lineage import load_lineage
from .queries import attach_queries, batch_file_text, load_vocabulary

KINDS = ("deferred", "obstacle", "open")


@dataclass
class Leads:
    title: str
    items: list[Item]
    files_read: int
    batch: list[str]
    hits: list[dict] | None = None
    export: dict | None = None
    notes: list[str] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        return {k: sum(1 for it in self.items if it.kind == k) for k in KINDS}


def collect(package: str | Path, kinds: tuple[str, ...] = KINDS, vocab: Path | None = None,
            use_default_vocab: bool = True) -> Leads:
    steps = load_lineage(Path(package))
    items, files_read = find_items(Path(package), steps)
    items = [it for it in items if it.kind in kinds]
    batch = attach_queries(items, load_vocabulary(vocab, use_default_vocab))
    return Leads(title=steps[-1].title, items=items, files_read=files_read, batch=batch)


def summary_line(items: list[Item], files_read: int) -> str:
    counts = {k: sum(1 for it in items if it.kind == k) for k in KINDS}
    return (f"leads: {counts['deferred']} deferred, {counts['obstacle']} obstacle, "
            f"{counts['open']} open item(s) across {files_read} prose file(s); "
            f"`flatmeter queries` turns them into beacon searches")


def _wrap(text: str, width: int = 96, indent: str = "     ") -> str:
    words, lines, line = text.split(), [], ""
    for word in words:
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}" if line else word
    if line:
        lines.append(line)
    return "\n".join(indent + ln for ln in lines)


def render(leads: Leads, top: int = 12, hits_per_query: int = 3,
           beacon_out: Path | None = None) -> str:
    c = leads.counts()
    out = [f"Leads in: {leads.title}",
           f"{c['deferred']} deferred, {c['obstacle']} obstacle, {c['open']} open item(s) "
           f"from {leads.files_read} prose file(s), strongest first", ""]
    hit_map = {r["query"]: r for r in (leads.hits or [])}
    for n, item in enumerate(leads.items[:top], 1):
        where = [item.kind, item.source]
        if item.in_close:
            where.append("closing section")
        if item.seen_before:
            where.append(f"echoes {item.seen_before} earlier sentence(s)")
        out.append(f"{n:>2}. " + " · ".join(where))
        out.append(_wrap(f'"{item.sentence}"'))
        out.append("     beacon queries:")
        for q in item.queries:
            out.append(f"       {q}")
            found = hit_map.get(q)
            if found is None:
                continue
            if found.get("error"):
                out.append(f"         beacon refused: {found['error']}")
            elif not found["hits"]:
                out.append("         no matches")
            for hit in found["hits"][:hits_per_query]:
                out.append(f"         {hit['rank']:>9} {hit['path']}")
                if hit["snippet"]:
                    out.append(_wrap(hit["snippet"], width=92, indent="                   "))
        out.append("")
    if len(leads.items) > top:
        out.append(f"{len(leads.items) - top} more item(s) carry queries in the batch file and JSON.")
    out.append(f"{len(leads.batch)} distinct queries in total.")
    if beacon_out is not None:
        out.append(f"batch file: {beacon_out}")
        out.append(f"run: beacon --root /path/to/corpus batch --file {beacon_out}")
    if leads.export:
        out.append(f"beacon exports: {len(leads.export['exports'])} file(s), "
                   f"batch {leads.export['batch_execution_id']}")
    out.extend(leads.notes)
    return "\n".join(out).rstrip() + "\n"


def payload(leads: Leads) -> dict:
    return {
        "title": leads.title,
        "files_read": leads.files_read,
        "counts": leads.counts(),
        "items": [{
            "kind": it.kind, "sentence": it.sentence, "source": it.source,
            "in_close": it.in_close, "echoes_earlier": it.seen_before, "score": it.score,
            "terms": it.terms, "borrowed_terms": it.borrowed, "phrases": it.phrases, "queries": it.queries,
        } for it in leads.items],
        "batch": leads.batch,
        "hits": leads.hits,
        "export": leads.export,
    }


def write_batch(leads: Leads, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(batch_file_text(leads.batch), encoding="utf-8")
    return path
