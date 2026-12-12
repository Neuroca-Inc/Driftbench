"""Loading a package lineage: the reports, metadata and hash-verified data each package carries.

A package nests its parent package under ``parent/``. Each level holds ``report/report.md``,
``PACKAGE.json`` and its data files. A single ``SHA256SUMS`` at the top covers the whole tree.
Loading only reads: nothing is extracted to disk and nothing from the package runs.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from .text import data_keys

REPORT_SUFFIX = "report/report.md"
PACKAGE_FILE = "PACKAGE.json"
SUMS_FILE = "SHA256SUMS"
PARENT = "parent/"
DATA_SUFFIXES = (".csv", ".json", ".txt")
DATA_SKIP = ("MANIFEST.json", SUMS_FILE, PACKAGE_FILE, "CLAIMS.json")
DATA_MAX_BYTES = 20_000_000


class FlatmeterError(Exception):
    """A package the meter can read only partly or at all."""


@dataclass
class Step:
    """One package in the lineage, oldest first once loaded."""

    depth: int
    title: str
    report: str
    terminal: str
    data: set[str] = field(default_factory=set)
    unverified_data: int = 0
    words: int = 0
    terms: set[str] = field(default_factory=set)
    numbers: dict[str, str] = field(default_factory=dict)
    values: dict[str, float] = field(default_factory=dict)
    anchored_share: float | None = None
    new_term_share: float | None = None
    new_numbers: list[str] = field(default_factory=list)
    new_number_density: float | None = None
    new_anchored: list[str] = field(default_factory=list)
    new_anchored_density: float | None = None
    near_duplicates: int = 0
    deferral_density: float = 0.0
    hand_deferral: int = 0
    banned: int = 0
    close_new_numbers: int = 0
    close_new_anchored: int = 0
    close_deferrals: list[str] = field(default_factory=list)
    close_radial: list[str] = field(default_factory=list)
    close_radial_sentences: list[str] = field(default_factory=list)
    pattern: str = "origin"


def leading_parents(rel: str) -> int:
    depth = 0
    while rel.startswith(PARENT):
        rel = rel[len(PARENT):]
        depth += 1
    return depth


def _depth_of(rel: str, suffix: str) -> int | None:
    """Depth of a file sitting at a lineage level, or None when it sits deeper inside a level."""
    prefix = rel[: -len(suffix)]
    if prefix and prefix.replace(PARENT, "") != "":
        return None
    return prefix.count(PARENT)


def _parse_sums(text: str) -> dict[str, str]:
    sums: dict[str, str] = {}
    for line in text.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2:
            sums[parts[1].strip().lstrip("*")] = parts[0].lower()
    return sums


def _is_data(rel: str) -> bool:
    return rel.endswith(DATA_SUFFIXES) and not rel.endswith(DATA_SKIP)


def zip_root(names: list[str]) -> str:
    """The single top folder of an archive, or the empty string when files sit at the top."""
    if any(n.startswith(REPORT_SUFFIX) for n in names):
        return ""
    roots = {n.split("/", 1)[0] + "/" for n in names if "/" in n}
    return roots.pop() if len(roots) == 1 else ""


def inner_package(archive: zipfile.ZipFile) -> zipfile.ZipFile | None:
    """The release inside a download bundle: a zip holding one package zip beside its receipts."""
    names = archive.namelist()
    if any(n.endswith(REPORT_SUFFIX) for n in names):
        return None
    inner = [n for n in names if n.lower().endswith(".zip")]
    if len(inner) != 1:
        return None
    return zipfile.ZipFile(io.BytesIO(archive.read(inner[0])))


def bundle_files(source: Path):
    """Yield (name, bytes) for the files a download bundle carries beside its package zip."""
    source = Path(source)
    if not (source.is_file() and zipfile.is_zipfile(source)):
        return
    with zipfile.ZipFile(source) as archive:
        if inner_package(archive) is None:
            return
        for name in archive.namelist():
            if not name.endswith("/") and not name.lower().endswith(".zip"):
                yield "bundle/" + name, archive.read(name)


def open_package_zip(source: Path) -> zipfile.ZipFile:
    """The package archive itself, looking through a download bundle when there is one."""
    archive = zipfile.ZipFile(source)
    inner = inner_package(archive)
    if inner is None:
        return archive
    archive.close()
    return inner


def dir_root(path: Path) -> Path:
    if (path / REPORT_SUFFIX).exists():
        return path
    inner = [p for p in path.iterdir() if p.is_dir() and (p / REPORT_SUFFIX).exists()]
    return inner[0] if len(inner) == 1 else path


def iter_files(source: Path):
    """Yield (relative path, bytes) for every file in a package zip or directory."""
    if source.is_file() and zipfile.is_zipfile(source):
        with open_package_zip(source) as archive:
            names = archive.namelist()
            root = zip_root(names)
            for name in names:
                if name.endswith("/"):
                    continue
                rel = name[len(root):] if root and name.startswith(root) else name
                yield rel, archive.read(name)
    elif source.is_dir():
        base = dir_root(source)
        for f in sorted(base.rglob("*")):
            if f.is_file():
                yield f.relative_to(base).as_posix(), f.read_bytes()
    else:
        raise FlatmeterError(f"{source} is neither a zip archive nor a directory")


def load_lineage(source: Path) -> list[Step]:
    """Read every lineage level in a package, oldest first."""
    source = Path(source)
    files = dict(iter_files(source))
    sums = _parse_sums(files.get(SUMS_FILE, b"").decode("utf-8", "replace"))

    reports: dict[int, str] = {}
    packages: dict[int, dict] = {}
    data: dict[int, set[str]] = {}
    unverified: dict[int, int] = {}

    for rel, blob in files.items():
        if rel.endswith(REPORT_SUFFIX):
            depth = _depth_of(rel, REPORT_SUFFIX)
            if depth is not None:
                reports[depth] = blob.decode("utf-8", "replace")
        elif rel.endswith(PACKAGE_FILE):
            depth = _depth_of(rel, PACKAGE_FILE)
            if depth is not None:
                try:
                    packages[depth] = json.loads(blob)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    packages[depth] = {}
        if _is_data(rel) and len(blob) <= DATA_MAX_BYTES:
            depth = leading_parents(rel)
            data.setdefault(depth, set())
            if sums.get(rel) != hashlib.sha256(blob).hexdigest():
                unverified[depth] = unverified.get(depth, 0) + 1
                continue
            data[depth] |= data_keys(blob.decode("utf-8", "replace"))

    if not reports:
        raise FlatmeterError("no report/report.md found in the package lineage")

    steps = []
    for depth in sorted(reports, reverse=True):
        meta = packages.get(depth, {})
        text = reports[depth]
        heading = next((ln[2:].strip() for ln in text.splitlines() if ln.startswith("# ")), "")
        title = str(meta.get("title") or heading or f"depth {depth}")
        steps.append(Step(
            depth=depth,
            title=title,
            report=text,
            terminal=str(meta.get("terminal_condition", "")),
            data=data.get(depth, set()),
            unverified_data=unverified.get(depth, 0),
        ))
    return steps


COMPACT_MARKERS = ("parent/INDEX.md", "parent/MANIFEST.jsonl")


def is_compact(source: Path) -> bool:
    """True when the package carries a Cairn compact handoff in place of a nested parent report."""
    names = {rel for rel, _ in _names(Path(source))}
    has_marker = any(m in names for m in COMPACT_MARKERS)
    nested = any(rel.startswith(PARENT) and rel.endswith(REPORT_SUFFIX)
                 and _depth_of(rel, REPORT_SUFFIX) is not None for rel in names)
    return has_marker and not nested


def _names(source: Path):
    """Yield (relative path, None) for every file, without reading file bodies."""
    if source.is_file() and zipfile.is_zipfile(source):
        with open_package_zip(source) as archive:
            names = archive.namelist()
            root = zip_root(names)
            for name in names:
                if not name.endswith("/"):
                    yield (name[len(root):] if root and name.startswith(root) else name), None
    elif source.is_dir():
        base = dir_root(source)
        for f in base.rglob("*"):
            if f.is_file():
                yield f.relative_to(base).as_posix(), None
    else:
        raise FlatmeterError(f"{source} is neither a zip archive nor a directory")


def join_lineages(ancestors: list[list[Step]], current: list[Step]) -> list[Step]:
    """Join separately sealed packages into one lineage, oldest first.

    A Cairn compact handoff keeps each release's predecessors as sealed archives instead of
    nesting them, so the lineage arrives in pieces. Ancestors are given oldest first; each may
    itself hold a nested lineage. A level whose title and report text repeat an earlier level
    is the same release seen twice and is kept once. Depths are renumbered so the newest
    level is depth 0.
    """
    joined: list[Step] = []
    seen: set[tuple[str, int]] = set()
    for part in [*ancestors, current]:
        for step in part:
            key = (step.title, hash(step.report))
            if key in seen:
                continue
            seen.add(key)
            joined.append(step)
    newest = len(joined) - 1
    for index, step in enumerate(joined):
        step.depth = newest - index
    return joined
