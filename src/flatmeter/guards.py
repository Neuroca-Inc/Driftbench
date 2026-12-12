"""Integrity guards a reading runs beside its lineage signals.

Three checks, each optional:

* ancestors: resolve a Cairn compact handoff's sealed predecessors from local vault folders,
  by the SHA-256 that ``parent/MANIFEST.jsonl`` records, so the lineage reads whole without
  listing each archive by hand;
* holdouts: find values that must stay out of the computation (a measured constant the run is
  meant to predict) in the newest level's code and inputs, reciprocal included;
* retired clauses: find instructions a later prompt retired that still sit live, unmarked, in
  the newest level's restart memory.

Every check only reads. Nothing from a package runs.
"""

from __future__ import annotations

import hashlib
import fnmatch
import json
import re
import zipfile
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation, getcontext
from pathlib import Path

from .lineage import PARENT, bundle_files, dir_root, iter_files, open_package_zip, zip_root

MANIFEST = "parent/MANIFEST.jsonl"
CODE_SUFFIXES = (".py", ".ipynb", ".jl", ".m", ".r", ".R", ".c", ".cc", ".cpp", ".rs",
                 ".js", ".ts", ".sh", ".toml", ".yaml", ".yml", ".cfg", ".ini")
INPUT_NAMES = ("inputs.json", "config.json", "params.json", "parameters.json", "FREEZE.json")
COMPARISON = re.compile(r"compar|measured|codata|reference|holdout|observed|experiment|"
                        r"\bpdg\b|nist|final line", re.I)
NUMBER = re.compile(r"\d[\d_]*(?:\.\d+)?(?:[eE][-+]?\d+)?|\.\d+(?:[eE][-+]?\d+)?")
MEMORY_PARTS = ("memor", "restart")
MARK = re.compile(r"supersed|retired|\b[A-Z]-(PREV|PRIOR)\b|preserved as issued", re.I)
MIN_KEY = 6
MAX_KEY = 9


# ---------------------------------------------------------------- reading single members

def read_member(source: Path, rel: str) -> bytes | None:
    """One file of a package by its package-relative path, or None."""
    source = Path(source)
    if source.is_file() and zipfile.is_zipfile(source):
        with open_package_zip(source) as archive:
            names = archive.namelist()
            root = zip_root(names)
            name = root + rel
            return archive.read(name) if name in names else None
    if source.is_dir():
        path = dir_root(source) / rel
        return path.read_bytes() if path.is_file() else None
    return None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------- ancestors from a vault

@dataclass
class Ancestry:
    found: list[Path] = field(default_factory=list)       # oldest first
    missing: list[dict] = field(default_factory=list)     # sha256, title, links
    titles: dict = field(default_factory=dict)            # path -> recorded title
    repacked: list[str] = field(default_factory=list)     # found by content, not container hash
    bundled: list[str] = field(default_factory=list)      # found inside a download bundle
    unlinked: list[str] = field(default_factory=list)     # records missing their predecessor link

    def payload(self) -> dict:
        return {"found": [str(p) for p in self.found], "missing": self.missing,
                "repacked": self.repacked, "bundled": self.bundled, "unlinked": self.unlinked}

    def drop_covered(self, titles: set[str]) -> None:
        """Forget missing records whose release a found archive already carries nested."""
        self.missing = [m for m in self.missing if not m["title"] or m["title"] not in titles]


def _members_match(path: Path, members: dict[str, str]) -> bool:
    """Every recorded member present with the recorded SHA-256, and nothing else."""
    try:
        with zipfile.ZipFile(path) as archive:
            names = [n for n in archive.namelist() if not n.endswith("/")]
            root = zip_root(names)
            have = {(n[len(root):] if root and n.startswith(root) else n): n for n in names}
            if set(have) != set(members):
                return False
            return all(hashlib.sha256(archive.read(have[rel])).hexdigest() == digest
                       for rel, digest in members.items())
    except (OSError, zipfile.BadZipFile, KeyError):
        return False


def _member_records(source: Path) -> dict[str, dict[str, str]]:
    """Manifest file records grouped by the archive they belong to."""
    blob = read_member(source, MANIFEST)
    out: dict[str, dict[str, str]] = {}
    if not blob:
        return out
    for line in blob.decode("utf-8", "replace").splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if rec.get("record") == "file" and rec.get("archive_sha256") and rec.get("path"):
            out.setdefault(rec["archive_sha256"], {})[rec["path"]] = rec.get("sha256", "")
    return out


def _archive_records(source: Path) -> list[dict]:
    blob = read_member(source, MANIFEST)
    if not blob:
        return []
    records = []
    for line in blob.decode("utf-8", "replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if rec.get("record") == "archive" and rec.get("sha256"):
            records.append(rec)
    return records


class Vault:
    """Zip archives under the given folders, located by name and verified by SHA-256."""

    def __init__(self, roots: list[Path]):
        self.by_name: dict[str, list[Path]] = {}
        self.by_size: dict[int, list[Path]] = {}
        self.inner_by_name: dict[str, list[tuple[Path, str]]] = {}
        self.inner_by_size: dict[int, list[tuple[Path, str]]] = {}
        for root in roots:
            root = Path(root).expanduser()
            if not root.is_dir():
                continue
            for path in root.rglob("*.zip"):
                self.by_name.setdefault(path.name, []).append(path)
                self.by_size.setdefault(path.stat().st_size, []).append(path)
                self._index_bundle(path)
        self._hashes: dict[Path, str] = {}

    def _index_bundle(self, path: Path) -> None:
        """Index the package zip inside a download bundle under its own name and size."""
        try:
            with zipfile.ZipFile(path) as archive:
                infos = [i for i in archive.infolist() if not i.is_dir()]
                if any(i.filename.endswith("report/report.md") for i in infos):
                    return
                inner = [i for i in infos if i.filename.lower().endswith(".zip")]
                if len(inner) != 1:
                    return
                info = inner[0]
        except (OSError, zipfile.BadZipFile):
            return
        name = info.filename.rsplit("/", 1)[-1]
        self.inner_by_name.setdefault(name, []).append((path, info.filename))
        self.inner_by_size.setdefault(info.file_size, []).append((path, info.filename))

    def _inner_hash(self, bundle: Path, member: str) -> str:
        key = Path(f"{bundle}::{member}")
        if key not in self._hashes:
            with zipfile.ZipFile(bundle) as archive:
                self._hashes[key] = hashlib.sha256(archive.read(member)).hexdigest()
        return self._hashes[key]

    def _hash(self, path: Path) -> str:
        if path not in self._hashes:
            self._hashes[path] = _sha256(path)
        return self._hashes[path]

    def locate(self, sha: str, name: str | None, size: int | None = None,
               members: dict[str, str] | None = None) -> tuple[Path, str] | None:
        """Find an archive and say how it matched: "hash" or "content".

        Candidates come from the hash-named file, the recorded name (also with an upload
        prefix in front of it) and the recorded byte size. A candidate matches when its own
        SHA-256 equals the record's. When a store re-zipped the archive, the container hash
        changes while every member stays the same, so a candidate whose members all hash to
        the manifest's file records for that archive matches by content.
        """
        candidates: list[Path] = []
        for candidate_name in [f"{sha}.zip"] + ([name] if name else []):
            candidates += self.by_name.get(candidate_name, [])
        if name:
            candidates += [p for n, ps in self.by_name.items() if n.endswith(name) for p in ps]
        if size:
            candidates += self.by_size.get(int(size), [])
        candidates = list(dict.fromkeys(candidates))
        for path in candidates:
            if self._hash(path) == sha:
                return path, "hash"
        inner: list[tuple[Path, str]] = []
        if name:
            inner += [pair for n, pairs in self.inner_by_name.items()
                      if n == name or n.endswith(name) for pair in pairs]
        if size:
            inner += self.inner_by_size.get(int(size), [])
        for bundle, member in dict.fromkeys(inner):
            if self._inner_hash(bundle, member) == sha:
                return bundle, "bundle"
        if members:
            for path in candidates:
                if _members_match(path, members):
                    return path, "content"
        return None


def lineage_chain(records: list[dict]) -> list[dict]:
    """The predecessor chain among archive records, newest first.

    A manifest also records input archives (studies a run reads). Only the chain linked by
    ``predecessor_sha256`` is lineage; the longest chain from a record nothing succeeds wins.
    A predecessor named but carrying no record of its own ends the chain as a bare entry.
    """
    by_sha = {r["sha256"]: r for r in records}
    succeeded = {r.get("predecessor_sha256") for r in records if r.get("predecessor_sha256")}
    best: list[dict] = []
    for head in records:
        if head["sha256"] in succeeded:
            continue
        chain, seen, rec = [], set(), head
        while rec and rec["sha256"] not in seen:
            chain.append(rec)
            seen.add(rec["sha256"])
            pred = rec.get("predecessor_sha256")
            if not pred:
                break
            rec = by_sha.get(pred) or {"sha256": pred, "title": "", "retrieval": {}}
        key = (len(chain), str(head.get("recorded", "")))
        if not best or key > (len(best), str(best[0].get("recorded", ""))):
            best = chain
    # A release whose record lost its predecessor link still sits on the chain when it was
    # recorded after the chain's newest member; input archives are older and stay off.
    if best:
        newest = str(best[0].get("recorded", ""))
        unlinked = [r for r in records if r["sha256"] not in succeeded and not r.get("predecessor_sha256")
                    and r not in best and str(r.get("recorded", "")) > newest]
        for rec in sorted(unlinked, key=lambda r: str(r.get("recorded", ""))):
            rec = dict(rec, unlinked=True)
            best = [rec] + best
    return best


def _links(retrieval: dict) -> list[str]:
    """Retrieval links as plain strings; a vault-root entry names its vault URL."""
    out: list[str] = []
    for entry in list(retrieval.get("direct", [])) + list(retrieval.get("via_vault_root", [])):
        if isinstance(entry, str):
            out.append(entry)
        elif isinstance(entry, dict):
            url = entry.get("vault_url") or entry.get("url") or entry.get("href")
            if url:
                within = entry.get("within") or []
                out.append(url + (f" (holds {len(within)} prior archive(s))" if within else ""))
    return out


def resolve_ancestors(package: Path, vault_roots: list[Path]) -> Ancestry:
    """Follow the predecessor chain in parent/MANIFEST.jsonl through the vault, oldest first.

    When the oldest archive found is itself a compact handoff, its own manifest continues the
    chain.
    """
    vault = Vault(vault_roots)
    found: list[Path] = []          # newest first while collecting
    titles: dict[Path, str] = {}
    missing: list[dict] = []
    seen: set[str] = set()
    current: Path | None = Path(package)
    repacked: list[str] = []
    bundled: list[str] = []
    unlinked_titles: list[str] = []
    while current is not None:
        chain = lineage_chain(_archive_records(current))
        members = _member_records(current)
        current = None
        for rec in chain:
            sha = rec["sha256"]
            if sha in seen:
                continue
            seen.add(sha)
            hit = vault.locate(sha, rec.get("file"), rec.get("bytes"), members.get(sha))
            if hit is None:
                links = _links(rec.get("retrieval") or {})
                missing.append({"sha256": sha, "title": rec.get("title", ""), "links": links})
                continue
            path, how = hit
            if how == "content":
                repacked.append(path.name)
            elif how == "bundle":
                bundled.append(path.name)
            found.append(path)
            titles[path] = rec.get("title", "")
            if rec.get("unlinked"):
                unlinked_titles.append(rec.get("title", "") or sha[:12])
        if found and _archive_records(found[-1]) and found[-1] != current:
            deeper = [r for r in lineage_chain(_archive_records(found[-1])) if r["sha256"] not in seen]
            current = found[-1] if deeper else None
    found.reverse()
    return Ancestry(found=found, missing=missing, titles=titles, repacked=repacked,
                    bundled=bundled, unlinked=unlinked_titles)


# ---------------------------------------------------------------- holdout values

def _key(raw: str) -> str:
    """Significant digits of a decimal literal, leading zeros and point removed."""
    digits = re.sub(r"[eE][-+]?\d+$", "", raw.replace("_", ""))
    return digits.replace(".", "").lstrip("0")


def holdout_keys(values: list[str]) -> dict[str, str]:
    """Digit keys for each holdout and its reciprocal, mapped to the value they stand for."""
    getcontext().prec = 30
    keys: dict[str, str] = {}
    for raw in values:
        raw = raw.strip()
        if not raw:
            continue
        try:
            value = Decimal(raw)
        except InvalidOperation:
            continue
        key = _key(raw)[:MAX_KEY]
        if len(key) >= MIN_KEY:
            keys[key] = raw
            if value != 0:
                recip = _key(format(1 / value, "f"))[:max(len(key), MIN_KEY)]
                keys.setdefault(recip, f"1/{raw}")
    return keys


@dataclass
class Hit:
    path: str
    line: int
    text: str
    label: str
    comparison: bool = False
    history: bool = False


def _code_or_input(rel: str) -> bool:
    if rel.startswith(PARENT):
        return False
    name = rel.rsplit("/", 1)[-1]
    return rel.endswith(CODE_SUFFIXES) or name in INPUT_NAMES


DATA_SUFFIXES = (".json", ".jsonl", ".csv", ".tsv", ".txt", ".dat")
# Match complete quoted paths rather than substrings of unrelated filenames.
_PATH_LITERAL = re.compile(r"""(?P<quote>['"])(?P<path>[^'"\n]+)(?P=quote)""")
# A write call whose first argument is the path, bare or joined onto a root (`ROOT / "results/x.json"`).
_WRITE_CALL = re.compile(r"\b(?:save(?:_\w+|txt)?|write(?:_\w+)?|dump(?:_\w+)?|to_(?:csv|json))\s*\("
                         r"\s*(?:[\w.]+(?:\(\))?\s*/\s*)*$")
# An output keyword names the file a call writes: `run(out="results/ladder.json")`, `output=ROOT / "x"`.
_WRITE_KEYWORD = re.compile(r"\b(?:out|output|outfile|out_path|output_path|dest|destination)\s*=\s*"
                            r"(?:[\w.]+(?:\(\))?\s*/\s*)*$")
_WRITE_METHOD = re.compile(r"^\s*\)*\s*\.\s*(?:write_text|write_bytes|to_csv|to_json)\s*\(")
_WRITE_MODE = re.compile(r"""^\s*,\s*(?:mode\s*=\s*)?['"][wax][bt+]*['"]""")
_WRITE_OPEN = re.compile(r"""^\s*\)*\s*\.\s*open\s*\(\s*(?:mode\s*=\s*)?['"][wax][bt+]*['"]""")


_GLOB = re.compile(r"[*?\[]")
# A glob with no name of its own ('*', '**/*', '*.json') walks a directory; it reads the carriers
# under a directory the same line names, and none elsewhere.
_BROAD_GLOB = re.compile(r"^[*?/]*(?:\.[\w*?]+)?$")


def _anchored(ref: str, tokens: list[str], paths: list[str]) -> list[str]:
    ref = ref.replace("\\", "/").strip()
    if not _BROAD_GLOB.match(ref):
        return paths
    anchors = []
    for token in tokens:
        token = token.replace("\\", "/").strip()
        while token.startswith("./"):
            token = token[2:]
        token = token.rstrip("/")
        if token and token != ref and not _GLOB.search(token):
            anchors.append(token)
    return [p for p in paths if any(p.startswith(a + "/") for a in anchors)]
_STRING = re.compile(r"""(?P<quote>['"]).*?(?<!\\)(?P=quote)""")


def _carrier_reference(ref: str, candidates: dict[str, list[str]]) -> list[str]:
    """Resolve full paths first; a bare filename can refer to any same-name carrier.

    An f-string directory ({ROOT}/comparison/CODATA.json) keeps the segments after its last
    placeholder. A glob pattern matches every carrier whose path or file name it fits.
    """
    ref = ref.replace("\\", "/").strip()
    if "{" in ref:
        ref = re.split(r"\{[^{}]*\}/?", ref)[-1]
    while ref.startswith("./"):
        ref = ref[2:]
    if not ref:
        return []
    if _GLOB.search(ref):
        every = [p for paths in candidates.values() for p in paths]
        return [p for p in every if fnmatch.fnmatch(p, ref) or fnmatch.fnmatch(p, "*/" + ref)
                or fnmatch.fnmatch(p.rsplit("/", 1)[-1], ref)]
    options = candidates.get(ref.rsplit("/", 1)[-1], [])
    if "/" not in ref:
        return options
    if ref in options:
        return [ref]
    return [p for p in options if p.endswith("/" + ref) or ref.endswith("/" + p)]


def _is_write(line: str, match: re.Match) -> bool:
    before, after = line[:match.start()], line[match.end():]
    return bool(_WRITE_CALL.search(before) or _WRITE_KEYWORD.search(before) or _WRITE_METHOD.match(after)
                or _WRITE_OPEN.match(after)
                or (_WRITE_MODE.match(after) and re.search(r"\bopen\s*\(", before)))


def _holdout_in(line: str, keys: dict[str, str]) -> str | None:
    for literal in NUMBER.findall(line):
        digits = _key(literal)
        for key, label in keys.items():
            shared = min(len(digits), len(key))
            if shared >= MIN_KEY and digits[:shared] == key[:shared]:
                return label
    return None


def holdout_hits(package: Path, values: list[str]) -> list[Hit]:
    """Lines that carry a held-out value into code or inputs.

    A literal in a code or input file is a hit. A value kept in a data file (a CODATA record, a
    reference table) reaches the computation through the code that opens that file, so each
    code line referencing a matching file is a hit too, labelled with the file it reads. A data file the
    run's own code unambiguously writes holds results, and is skipped. Copied
    originals are kept eligible as inputs. A hit counts as
    a comparison when its line carries a comparison word; for a line that reads a data file, the
    file's own path is set aside first, and a script whose name says it compares also counts.
    """
    keys = holdout_keys(values)
    if not keys:
        return []
    hits: list[Hit] = []
    carriers: dict[str, str] = {}
    code: list[tuple[str, list[str]]] = []
    candidates: dict[str, list[str]] = {}
    for rel, blob in iter_files(Path(package)):
        if rel.startswith(PARENT):
            continue
        is_code = rel.endswith(CODE_SUFFIXES)
        is_input = _code_or_input(rel)
        if not is_input and not rel.lower().endswith(DATA_SUFFIXES):
            continue
        lines = blob.decode("utf-8", "replace").splitlines()
        if is_code:
            code.append((rel, lines))   # input manifest entries only list paths
        if is_input:
            for number, line in enumerate(lines, 1):
                match = _holdout_in(line, keys)
                if match:
                    hits.append(Hit(rel, number, line.strip()[:160], match,
                                    bool(COMPARISON.search(line))))
        else:
            candidates.setdefault(rel.rsplit("/", 1)[-1], []).append(rel)
            for line in lines:
                match = _holdout_in(line, keys)
                if match:
                    carriers[rel] = match
                    break
    if not carriers:
        return hits
    basenames = {p.rsplit("/", 1)[-1] for p in carriers}
    candidates = {name: candidates[name] for name in basenames}
    generated: set[str] = set()
    reads: dict[tuple[str, int, str], Hit] = {}
    for rel, lines in code:
        script = rel.rsplit("/", 1)[-1]
        for number, line in enumerate(lines, 1):
            if line.lstrip().startswith(("#", "//", "--", "%")):
                continue
            tokens = list(_PATH_LITERAL.finditer(line))
            for token in tokens:
                paths = _carrier_reference(token.group("path"), candidates)
                if paths and _GLOB.search(token.group("path")):
                    paths = _anchored(token.group("path"), [t.group("path") for t in tokens], paths)
                if not paths:
                    continue
                if _is_write(line, token):
                    if len(paths) == 1 and not paths[0].startswith("originals/"):
                        generated.add(paths[0])
                    continue
                # Judge the comparison on code, not on strings: the path's own parts
                # ('comparison', 'CODATA', 'reference') are names, not evidence of a comparison.
                rest = _STRING.sub(" ", line[:token.start()] + line[token.end():])
                for carrier in paths:
                    if carrier in carriers:
                        reads[rel, number, carrier] = Hit(
                            rel, number, line.strip()[:160], f"{carriers[carrier]} via {carrier}",
                            bool(COMPARISON.search(rest) or COMPARISON.search(script)))
    hits.extend(h for (_, _, carrier), h in reads.items() if carrier not in generated)
    return hits


# ---------------------------------------------------------------- retired clauses

def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip(" \"'“”.;,")


def _ancestry_copy(rel: str) -> bool:
    """A byte copy of a predecessor's file kept for custody: history, not live memory."""
    parts = rel.lower().split("/")
    return "ancestry" in parts[:-1]


def _record_marked(blob: bytes) -> list[str]:
    """Normalized strings a JSON correction record lists under a superseded or retired key."""
    try:
        doc = json.loads(blob.decode("utf-8", "replace"))
    except (ValueError, RecursionError):
        return []
    out: list[str] = []

    def walk(node, marked: bool) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                walk(value, marked or bool(MARK.search(str(key))))
        elif isinstance(node, list):
            for value in node:
                walk(value, marked)
        elif marked and isinstance(node, str):
            out.append(_norm(node))

    walk(doc, False)
    return out


LIST_ITEM = re.compile(r"^\s*(\d+[.)]|[-*>•])\s+")


def _marked_list_lines(lines: list[str]) -> set[int]:
    """Indexes of list items that sit directly under a sentence carrying a superseded mark."""
    covered: set[int] = set()
    for i, line in enumerate(lines):
        if not MARK.search(line) or LIST_ITEM.match(line):
            continue
        j = i + 1
        while j < len(lines) and (not lines[j].strip() or LIST_ITEM.match(lines[j])):
            if lines[j].strip():
                covered.add(j)
            j += 1
    return covered


def retired_hits(package: Path, clauses: list[str]) -> list[Hit]:
    """Copies of retired instructions in restart memory.

    A copy counts as marked when a superseded or retired mark sits within three lines of it,
    when it is a custody copy under ancestry/, when a JSON correction record lists it under a
    superseded or retired key, or when the same file marks another copy of the same clause:
    a dated memory log keeps the instruction as issued and marks it once, in the entry that
    retires it.
    """
    wanted = [(_norm(c), c) for c in clauses if _norm(c)]
    if not wanted:
        return []
    hits: list[Hit] = []
    sources = list(iter_files(Path(package))) + list(bundle_files(Path(package)))
    for rel, blob in sources:
        if rel.startswith(PARENT) or not any(p in rel.lower() for p in MEMORY_PARTS):
            continue
        lines = blob.decode("utf-8", "replace").splitlines()
        normed = [_norm(ln) for ln in lines]
        history = _ancestry_copy(rel)
        recorded = _record_marked(blob) if rel.lower().endswith(".json") else []
        listed_lines = _marked_list_lines(lines)
        found: list[Hit] = []
        for i, line in enumerate(normed):
            for key, clause in wanted:
                if key in line:
                    window = " ".join(lines[max(0, i - 3): i + 4])
                    listed = i in listed_lines or any(key in text for text in recorded)
                    near = bool(MARK.search(window))
                    found.append(Hit(rel, i + 1, lines[i].strip()[:160], clause,
                                     comparison=history or listed or near,
                                     history=history or (listed and not near)))
        marked_clauses = {h.label for h in found if h.comparison}
        for h in found:
            if not h.comparison and h.label in marked_clauses:
                h.comparison = True
                h.history = True
        hits += found
    return hits


# ---------------------------------------------------------------- language of the newest prose

LANGUAGE = {
    "goalpost": re.compile(
        r"\bwould\b|\bcould\b|\brequires? an? (assigned|independent|separate)|\bconditional\b|"
        r"\b(un)?earned\b|\bunresolved\b|\bundetermined\b|\bremaining famil|"
        r"\bsubsequent (work )?measurement|\bidentification (would|requires|needs)|"
        r"\bremains? (open|free|undetermined)|\bawaits?\b|\bstill (open|free|needs?|leaves?)\b|"
        r"\bcalls? for\b|\bleaves? (one|a|the)\b[^.]{0,60}\bfree\b", re.I),
    "hedging": re.compile(
        r"\bmay\b|\bmight\b|\bperhaps\b|\bpossibly\b|\bpresumably\b|\bappears? to\b|"
        r"\bseems?\b|\b(un)?likely\b|\bsuggests?\b|\btentative(ly)?\b|\bplausibl\w*|\barguably\b", re.I),
    "caveat": re.compile(
        r"\bhowever\b|\balthough\b|\bonly if\b|\bprovided that\b|\bassum(e|es|ed|ing|ption)\b|"
        r"\blimitation|\bcaveat|\bsubject to\b|\bunless\b|\bin principle\b|\bto the extent\b", re.I),
    "negative": re.compile(
        r"\bnot\b|n't\b|\bcannot\b|\bnever\b|\bnone\b|\bneither\b|\bnor\b|\bfails? to\b|"
        r"\blacks?\b|\bestablish\w*", re.I),
}
PROSE = (".md", ".tex")
PROSE_SKIP = ("memories.md", "ENVIRONMENT.md", "LICENSE.md", "CHANGELOG.md", "REQUEST.md")


def language_hits(package: Path) -> dict[str, list[Hit]]:
    """Goalpost, hedging, caveat and negative sentences in the newest level's own prose."""
    found: dict[str, list[Hit]] = {k: [] for k in LANGUAGE}
    for rel, blob in iter_files(Path(package)):
        name = rel.rsplit("/", 1)[-1]
        if rel.startswith(PARENT) or not rel.endswith(PROSE) or name in PROSE_SKIP:
            continue
        if any(part in f"/{rel}" for part in ("/sources/", "/ancestry/", "/standards/", "/parents/", "/originals/")):
            continue
        for number, line in enumerate(blob.decode("utf-8", "replace").splitlines(), 1):
            for sentence in re.split(r"(?<=[.!?])\s+", line):
                for kind, pattern in LANGUAGE.items():
                    m = pattern.search(sentence)
                    if m:
                        found[kind].append(Hit(rel, number, sentence.strip()[:160], m.group(0)))
    return found


def goalpost_hits(package: Path) -> list[Hit]:
    return language_hits(package)["goalpost"]


# ---------------------------------------------------------------- whole-object reading

REMINDER = ("REMINDER: the lifted object is generative. Every domain inherits all earlier latched "
            "layers (D2 holds D0 and D1), latched layers stay and build on each other, and the "
            "retained history is never discharged. Read each result at whole-object scale.")
DOMAIN = re.compile(r"\bD(\d{1,3})\b")
DOMAIN_RANGE = re.compile(r"\bD(\d{1,3})\s*(?:–|—|-|\bthrough\b|\bto\b|\.\.)\s*D(\d{1,3})\b")


def named_domains(text: str) -> set[int]:
    """Every domain a text names, with ranges such as D1–D17 or D0 through D19 expanded."""
    named = {int(d) for d in DOMAIN.findall(text)}
    for lo, hi in DOMAIN_RANGE.findall(text):
        lo, hi = sorted((int(lo), int(hi)))
        if hi - lo <= 4096:
            named |= set(range(lo, hi + 1))
    return named
EVENT = re.compile(r"\b([BQL])(\d{1,6})\b")
ISOLATE = re.compile(
    r"\bD\d+\s+(alone|only|by itself|on its own|in isolation)\b|"
    r"\b(only|alone|restricted to|confined to|limited to|solely)\s+(on\s+|to\s+|in\s+)?(the\s+)?D\d+\b|"
    r"\b(drop|dropp|discard|ignor|exclud|omit|neglect|truncat|remov)\w*\s+(the\s+|every\s+|all\s+)?"
    r"(frozen|inherited|older|earlier|latched|sealed|retained|carried)\b|"
    r"\b(frozen|inherited|older|earlier|latched|sealed|retained|carried)\s+(layers?|domains?|marks?|labels?|history)\s+"
    r"(are|is|get|gets|were|was)\s+(dropped|ignored|excluded|discarded|omitted|neglected|removed|truncated|held out|set aside)\b",
    re.I)
COMPARE = re.compile(r"\bD(\d+)\b[^.]{0,80}?\b(versus|vs\.?|minus|against|contrast|compared|relative to|and)\b[^.]{0,40}?\bD(\d+)\b", re.I)
RESET = re.compile(r"\b(erase[sd]?|reset|clear(s|ed)?|forget(s)?|forgotten|wipe[sd]?|discharg\w*)\b"
                   r"(?![^.]{0,20}\bzero\b)", re.I)


@dataclass
class WholeObject:
    seals: list[int] = field(default_factory=list)
    domains_named: list[int] = field(default_factory=list)
    domains_present: int = 0
    tick_share: list[tuple[str, float]] = field(default_factory=list)
    isolate: list[Hit] = field(default_factory=list)
    partial_compare: list[Hit] = field(default_factory=list)
    reset: list[Hit] = field(default_factory=list)

    def payload(self) -> dict:
        return {"seals": self.seals, "domains_named": self.domains_named,
                "domains_present": self.domains_present, "tick_share": self.tick_share,
                "isolate": [h.__dict__ for h in self.isolate],
                "partial_compare": [h.__dict__ for h in self.partial_compare],
                "reset": [h.__dict__ for h in self.reset]}


def whole_object(report: str, rel: str = "report/report.md") -> WholeObject:
    """How much of the inherited object the newest report reads, and where it cuts pieces out."""
    out = WholeObject()
    events = [(k, int(n)) for k, n in EVENT.findall(report)]
    seals = sorted({n for k, n in events if k == "L"})
    out.seals = seals
    deepest = max((n for _, n in events), default=0)
    named = named_domains(report)
    out.domains_present = max(1 + sum(1 for t in seals if t <= deepest), 1 + max(named, default=0))
    out.domains_named = sorted(named)
    counts: dict[str, int] = {}
    for k, n in events:
        counts[f"{k}{n}"] = counts.get(f"{k}{n}", 0) + 1
    total = sum(counts.values()) or 1
    out.tick_share = [(t, c / total) for t, c in sorted(counts.items(), key=lambda kv: -kv[1])[:3]]
    for number, line in enumerate(report.splitlines(), 1):
        for sentence in re.split(r"(?<=[.!?])\s+", line):
            text = sentence.strip()[:160]
            m = ISOLATE.search(sentence)
            if m:
                out.isolate.append(Hit(rel, number, text, m.group(0)))
            for c in COMPARE.finditer(sentence):
                lo, hi = sorted((int(c.group(1)), int(c.group(3))))
                if lo != hi:
                    named = named_domains(line)
                    missing = [d for d in range(lo) if d not in named]
                    if missing:
                        out.partial_compare.append(Hit(rel, number, text,
                                                       f"D{lo}/D{hi} without D{missing[0]}" + ("…" if len(missing) > 1 else "")))
                        break
            r = RESET.search(sentence)
            if r:
                out.reset.append(Hit(rel, number, text, r.group(0)))
    return out


def _spans(domains: list[int]) -> str:
    """D0–D2, D17–D20 for a sorted list of domain numbers."""
    out: list[str] = []
    start = prev = None
    for d in domains:
        if start is None:
            start = prev = d
        elif d == prev + 1:
            prev = d
        else:
            out.append(f"D{start}" if start == prev else f"D{start}–D{prev}")
            start = prev = d
    if start is not None:
        out.append(f"D{start}" if start == prev else f"D{start}–D{prev}")
    return ", ".join(out)


def whole_object_signals(w: WholeObject) -> list[str]:
    out = [REMINDER]
    absent = [d for d in range(w.domains_present) if d not in w.domains_named]
    line = (f"whole object: {w.domains_present} domain(s) exist through the deepest event or domain the "
            f"report reads; report names {_spans(w.domains_named) or 'none'}")
    if absent:
        line += f"; never named: {_spans(absent)}"
    out.append(line)
    if w.tick_share:
        out.append("event focus: " + ", ".join(f"{t} {100 * sh:.0f}%" for t, sh in w.tick_share)
                   + " of event mentions")
    for label, hits in (("ISOLATED PIECE", w.isolate), ("PARTIAL COMPARISON", w.partial_compare),
                        ("RETAINED STATE CLEARED", w.reset)):
        if hits:
            h = hits[0]
            out.append(f"{label}: {len(hits)} sentence(s); first {h.path}:{h.line} [{h.label}] {h.text[:100]}")
    return out


# ---------------------------------------------------------------- signals

CODE_TOKEN = re.compile(r"\b[A-Z]+-[A-Z]+\b")


def _plain_sentence(sentence: str) -> bool:
    """A written sentence, as against a list of record codes or a table row."""
    return len(sentence.split()) >= 8 and len(CODE_TOKEN.findall(sentence)) < 3


def guard_signals(ancestry: Ancestry | None, holdouts: list[Hit] | None,
                  retired: list[Hit] | None, restart_items: list | None,
                  language: dict[str, list[Hit]] | None = None) -> list[str]:
    out: list[str] = []
    if ancestry is not None:
        line = (f"ancestors from parent/MANIFEST.jsonl: {len(ancestry.found)} archive(s) found "
                f"in the vault")
        if ancestry.unlinked:
            line += (f"; CUSTODY: {len(ancestry.unlinked)} record(s) lack a predecessor link, "
                     f"placed by recorded time ({ancestry.unlinked[0][:50]})")
        if ancestry.bundled:
            line += f"; {len(ancestry.bundled)} inside a download bundle ({ancestry.bundled[0]})"
        if ancestry.repacked:
            line += (f"; {len(ancestry.repacked)} matched by identical members inside a "
                     f"re-zipped container ({ancestry.repacked[0]})")
        if ancestry.missing:
            first = ancestry.missing[0]
            link = first["links"][0] if first["links"] else "no retrieval link recorded"
            line += (f", {len(ancestry.missing)} missing (first {first['sha256'][:12]}… "
                     f"{first['title'][:50]}; {link})")
        out.append(line)
    if holdouts is not None:
        leaks = [h for h in holdouts if not h.comparison]
        if leaks:
            h = leaks[0]
            out.append(f"HOLDOUT LEAK: {len(leaks)} line(s) carry a held-out value outside a "
                       f"comparison; first {h.path}:{h.line} ({h.label}): {h.text[:100]}")
        else:
            first = f"; first {holdouts[0].path}:{holdouts[0].line} [{holdouts[0].label}]" if holdouts else ""
            out.append(f"holdouts: none in computation; {len(holdouts)} comparison line(s){first}")
    if retired is not None:
        live = [h for h in retired if not h.comparison]
        if live:
            h = live[0]
            out.append(f"RETIRED CLAUSE LIVE: {len(live)} unmarked copy(ies) in restart memory; "
                       f"first {h.path}:{h.line}: «{h.label[:70]}»")
        elif retired:
            kept = sum(1 for h in retired if h.history)
            out.append(f"retired clauses: {len(retired)} copy(ies), all marked superseded"
                       + (f" or held as history beside a mark ({kept})" if kept else ""))
        else:
            out.append("retired clauses: absent from restart memory")
    if language and any(language.values()):
        parts = []
        for kind, hits in language.items():
            in_report = sum(1 for h in hits if h.path.endswith("report/report.md"))
            parts.append(f"{kind} {len(hits)} ({in_report} in report)")
        out.append("LANGUAGE in the newest prose: " + ", ".join(parts))
        for kind, hits in language.items():
            if hits:
                in_report = [h for h in hits if h.path.endswith("report/report.md")]
                first = (in_report or hits)[0]
                out.append(f"  first {kind}: {first.path}:{first.line} [{first.label}] {first.text[:100]}")
    restart_items = [it for it in (restart_items or []) if _plain_sentence(it.sentence)]
    if restart_items:
        it = restart_items[0]
        out.append(f"restart notes carry {len(restart_items)} open or deferred item(s); "
                   f"first {it.source}: {it.sentence[:110]}")
    return out
