"""Synthetic package lineages built on the fly. No real research data enters the tests."""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

import pytest

PARENT = "parent/"
FILLER = "The seam carries the latch charge across the layer while the quarter turns the ray. "


def number(level: int, i: int) -> str:
    """Distinct exact values in one decade, spaced far beyond the near-copy tolerance."""
    return f"{0.1 + (level * 20 + i) * 0.003711:.8f}"


def make_report(title: str, values: list[str], close: list[str], filler: int = 30) -> str:
    body = FILLER * filler
    found = " ".join(f"The reading gives {v}." for v in values)
    return (f"# {title}\n\n{body}\n\n{found}\n\n# Closing\n\n" + " ".join(close) + "\n")


def level(title: str, values: list[str], close: list[str], terminal: str = "",
          data: dict[str, str] | None = None, filler: int = 30) -> dict:
    if data is None:
        data = {"results/values.csv": "value\n" + "\n".join(values) + "\n"}
    return {"title": title, "report": make_report(title, values, close, filler),
            "terminal": terminal, "data": data}


def tree(levels: list[dict]) -> dict[str, bytes]:
    """Files of a package whose newest level is levels[-1], each older level one parent/ deeper."""
    files: dict[str, bytes] = {}
    newest = len(levels) - 1
    for index, lv in enumerate(levels):
        prefix = PARENT * (newest - index)
        files[prefix + "report/report.md"] = lv["report"].encode()
        files[prefix + "PACKAGE.json"] = json.dumps(
            {"title": lv["title"], "terminal_condition": lv["terminal"]}).encode()
        for rel, content in lv["data"].items():
            files[prefix + rel] = content.encode()
    return files


def with_sums(files: dict[str, bytes], skip: tuple[str, ...] = ()) -> dict[str, bytes]:
    lines = [f"{hashlib.sha256(b).hexdigest()}  {rel}" for rel, b in sorted(files.items())
             if rel != "SHA256SUMS" and rel not in skip]
    out = dict(files)
    out["SHA256SUMS"] = ("\n".join(lines) + "\n").encode()
    return out


def write_zip(files: dict[str, bytes], path: Path, root: str = "pkg/") -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for rel, blob in sorted(files.items()):
            archive.writestr(root + rel, blob)
    return path


def write_dir(files: dict[str, bytes], path: Path) -> Path:
    for rel, blob in files.items():
        target = path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(blob)
    return path


STALL = "The total coupling remains open beside the independent load."


def shrinking_levels() -> list[dict]:
    """Five runs whose new traced numbers shrink while one deferred item closes each report."""
    counts = [14, 12, 8, 5, 3]
    terminal = "Determine the total coupling from the independent load."
    return [level(f"Run {i}", [number(i, j) for j in range(n)], [STALL], terminal)
            for i, n in enumerate(counts)]


@pytest.fixture
def lineage_zip(tmp_path: Path) -> Path:
    return write_zip(with_sums(tree(shrinking_levels())), tmp_path / "lineage.zip")


@pytest.fixture
def previous_zip(tmp_path: Path) -> Path:
    """The package received before lineage_zip: its own files equal lineage_zip's parent tree."""
    return write_zip(with_sums(tree(shrinking_levels()[:-1])), tmp_path / "previous.zip")
