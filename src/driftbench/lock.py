"""The canon lock: SHA-256 of every canon file, and of every section in canon markdown.

The auditor writes the lock. The gate reads it. Its own SHA-256 is the pin a hook or a CI job
carries, so a rewritten lock reads as a mismatch before any canon file is compared.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .config import CONFIG_NAME, Config, matches
from .markdown import is_markdown, sections

LOCK_FORMAT = 1


class LockError(Exception):
    """A lock the gate chain is unable to trust."""


def sha256(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def canon_files(tree, patterns: list[str]) -> list[str]:
    """Files the canon patterns cover, plus the configuration file itself."""
    listed = tree.files()
    out = [rel for rel in listed if matches(rel, patterns)]
    if CONFIG_NAME in listed and CONFIG_NAME not in out:
        out.append(CONFIG_NAME)
    return sorted(out)


def file_record(rel: str, blob: bytes) -> dict:
    record = {"sha256": sha256(blob), "bytes": len(blob)}
    if is_markdown(rel):
        record["sections"] = [s.payload() for s in sections(blob.decode("utf-8", "replace"))]
    return record


def build_lock(tree, cfg: Config) -> dict:
    files = {}
    for rel in canon_files(tree, cfg.canon):
        blob = tree.read(rel)
        if blob is not None:
            files[rel] = file_record(rel, blob)
    return {
        "format": LOCK_FORMAT,
        "driftbench": __version__,
        "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "canon": list(cfg.canon),
        "invariants": [inv.payload() for inv in cfg.invariants],
        "files": files,
    }


def encode(lock: dict) -> bytes:
    return (json.dumps(lock, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def write_lock(path: Path, lock: dict) -> str:
    """Write the lock and return its SHA-256, the value a hook pins."""
    blob = encode(lock)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(blob)
    return sha256(blob)


def read_lock(path: Path, expect: str | None = None) -> tuple[dict, str]:
    """The lock and its SHA-256. With ``expect``, a different SHA-256 raises LockError."""
    if not path.is_file():
        raise LockError(f"canon lock absent at {path}; the auditor writes it with `driftbench lock`")
    blob = path.read_bytes()
    digest = sha256(blob)
    if expect and digest != expect.strip().lower():
        raise LockError(f"canon lock at {path} hashes to {digest[:16]}…, the pin is "
                        f"{expect.strip()[:16]}…; the lock changed after the auditor pinned it")
    try:
        lock = json.loads(blob)
    except json.JSONDecodeError as exc:
        raise LockError(f"canon lock at {path} holds invalid JSON: {exc}") from exc
    if not isinstance(lock, dict) or lock.get("format") != LOCK_FORMAT or "files" not in lock:
        raise LockError(f"canon lock at {path} uses an unknown format")
    return lock, digest
