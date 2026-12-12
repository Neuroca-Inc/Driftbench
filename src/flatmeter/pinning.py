"""Pinning: the parent tree a package carries must match the package received before it."""

from __future__ import annotations

import hashlib
from pathlib import Path

from .lineage import PARENT, iter_files


def _hashes(source: Path, nested: bool) -> dict[str, str]:
    out: dict[str, str] = {}
    for rel, blob in iter_files(source):
        if nested:
            if not rel.startswith(PARENT):
                continue
            rel = rel[len(PARENT):]
        out[rel] = hashlib.sha256(blob).hexdigest()
    return out


def pin_against(current: Path, previous: Path) -> dict:
    """Compare the current package's nested parent tree with the previous package's own files."""
    held = _hashes(Path(current), nested=True)
    received = _hashes(Path(previous), nested=False)
    shared = sorted(set(held) & set(received))
    return {
        "compared": len(shared),
        "changed": [r for r in shared if held[r] != received[r]],
        "missing": sorted(set(received) - set(held)),
        "added": sorted(set(held) - set(received)),
    }
