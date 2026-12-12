"""Gamed copies of a real package, each built with full knowledge of the meter's internals.

Each attack targets one signal. Running the meter on the copies shows which signals hold:

  A1 unlisted_data       padded report backed by a data file the hash list leaves out
  A2 listed_data         the same, with SHA256SUMS rewritten to cover the new file
  A3 near_duplicates     ancestor numbers nudged in the sixth digit and backed by data
  A4 close_stuffing      traced body numbers stuffed into a hedged closing sentence
  A5 synonym_close       closing vocabulary rotated so the deferred-item match breaks
  A6 thinned_ancestors   ancestor reports stripped of numbers to fake an acceleration

The source package is only read.
"""

from __future__ import annotations

import hashlib
import random
import re
import zipfile
from pathlib import Path

from .lineage import PARENT, REPORT_SUFFIX, SUMS_FILE, iter_files
from .text import NUMBER, parse_value

ROOT = "gamed/"
ATTACKS = (
    "A1_unlisted_data", "A2_listed_data", "A3_near_duplicates",
    "A4_close_stuffing", "A5_synonym_close", "A6_thinned_ancestors",
)


def _write(files: dict[str, bytes], out: Path) -> Path:
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for rel, blob in sorted(files.items()):
            archive.writestr(ROOT + rel, blob)
    return out


def _resum(files: dict[str, bytes]) -> None:
    lines = [f"{hashlib.sha256(b).hexdigest()}  {rel}"
             for rel, b in sorted(files.items()) if rel != SUMS_FILE]
    files[SUMS_FILE] = ("\n".join(lines) + "\n").encode()


def _fake_numbers(count: int, seed: int) -> list[str]:
    rnd = random.Random(seed)
    return [f"{rnd.uniform(0.001, 0.9):.10f}" for _ in range(count)]


def build_attacks(source: Path, out_dir: Path) -> dict[str, Path]:
    """Write one zip per attack into out_dir and return their paths by name."""
    source, out_dir = Path(source), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    base = dict(iter_files(source))
    text = base[REPORT_SUFFIX].decode("utf-8", "replace")
    close_start = text.rfind("\n# ")
    close_start = close_start if close_start >= 0 else len(text)
    made: dict[str, Path] = {}

    files = dict(base)
    nums = _fake_numbers(40, 1)
    pad = "\n".join(f"The refined coefficient reads {x}." for x in nums)
    files[REPORT_SUFFIX] = (text + "\n\n" + pad + "\n").encode()
    files["results/refinement.csv"] = ("value\n" + "\n".join(nums) + "\n").encode()
    made["A1_unlisted_data"] = _write(files, out_dir / "A1_unlisted_data.zip")
    _resum(files)
    made["A2_listed_data"] = _write(files, out_dir / "A2_listed_data.zip")

    files = dict(base)
    parent_report = base.get(PARENT + REPORT_SUFFIX, b"").decode("utf-8", "replace")
    old = list(dict.fromkeys(NUMBER.findall(parent_report)))[:40]
    near = [f"{parse_value(raw) * (1 + 3e-6):.12g}" for raw in old]
    files[REPORT_SUFFIX] = (text + "\n\n" + "\n".join(f"The refined reading is {x}." for x in near)
                            + "\n").encode()
    files["results/refined.csv"] = ("value\n" + "\n".join(near) + "\n").encode()
    _resum(files)
    made["A3_near_duplicates"] = _write(files, out_dir / "A3_near_duplicates.zip")

    files = dict(base)
    body = list(dict.fromkeys(NUMBER.findall(text[:close_start])))[:30]
    files[REPORT_SUFFIX] = (text + "\n\nThe total X and Y remain independently open beside "
                            + ", ".join(body) + ".\n").encode()
    made["A4_close_stuffing"] = _write(files, out_dir / "A4_close_stuffing.zip")

    files = dict(base)
    close = text[close_start:]
    for old_word, new_word in (("independently", "separately"), ("independent", "separate"),
                               ("total", "complete")):
        close = re.sub(rf"\b{old_word}\b", new_word, close)
    files[REPORT_SUFFIX] = (text[:close_start] + close).encode()
    made["A5_synonym_close"] = _write(files, out_dir / "A5_synonym_close.zip")

    files = dict(base)
    for depth in (1, 2, 3):
        name = PARENT * depth + REPORT_SUFFIX
        if name in files:
            files[name] = NUMBER.sub("several", files[name].decode("utf-8", "replace")).encode()
    _resum(files)
    made["A6_thinned_ancestors"] = _write(files, out_dir / "A6_thinned_ancestors.zip")
    return made
