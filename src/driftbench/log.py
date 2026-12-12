"""The gate log: one row per chain run and one per block, in SQLite, for the auditor's direction reading."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    ts        TEXT NOT NULL,
    mode      TEXT NOT NULL,
    passed    INTEGER NOT NULL,
    lock_sha  TEXT,
    head      TEXT,
    seconds   REAL,
    version   TEXT
);
CREATE TABLE IF NOT EXISTS blocks (
    run_id    INTEGER NOT NULL REFERENCES runs(id),
    gate      TEXT NOT NULL,
    error     TEXT NOT NULL,
    path      TEXT,
    line      INTEGER
);
CREATE INDEX IF NOT EXISTS blocks_run ON blocks(run_id);
CREATE TABLE IF NOT EXISTS audits (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    ts             TEXT NOT NULL,
    epoch          REAL NOT NULL,
    kind           TEXT NOT NULL,
    lineage        TEXT NOT NULL,
    title          TEXT,
    depth          INTEGER NOT NULL,
    files_touched  INTEGER,
    lines_changed  INTEGER,
    elapsed_s      REAL,
    head           TEXT,
    blocks         INTEGER NOT NULL,
    findings       INTEGER NOT NULL,
    violated       INTEGER NOT NULL,
    detail         TEXT
);
CREATE INDEX IF NOT EXISTS audits_lineage ON audits(lineage);
"""


def _connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    return conn


def record(path: Path, chain) -> int:
    """Store one chain run with its blocks; returns the run id."""
    with _connect(path) as conn:
        cur = conn.execute(
            "INSERT INTO runs (ts, mode, passed, lock_sha, head, seconds, version) VALUES (?,?,?,?,?,?,?)",
            (chain.started, chain.mode, int(chain.passed), chain.lock_sha, chain.head,
             chain.seconds, chain.version))
        run_id = cur.lastrowid
        conn.executemany(
            "INSERT INTO blocks (run_id, gate, error, path, line) VALUES (?,?,?,?,?)",
            [(run_id, b.gate, b.error, b.path, b.line) for r in chain.results for b in r.blocks])
    conn.close()
    return run_id


def runs(path: Path, last: int = 20) -> list[dict]:
    """The latest runs, oldest first, each with its blocks."""
    if not path.is_file():
        return []
    conn = _connect(path)
    try:
        rows = conn.execute(
            "SELECT id, ts, mode, passed, lock_sha, head, seconds FROM runs ORDER BY id DESC LIMIT ?",
            (last,)).fetchall()
        out = []
        for rid, ts, mode, passed, lock_sha, head, seconds in reversed(rows):
            blocks = [
                {"gate": g, "error": e, "path": p, "line": ln}
                for g, e, p, ln in conn.execute(
                    "SELECT gate, error, path, line FROM blocks WHERE run_id = ?", (rid,))
            ]
            out.append({"id": rid, "ts": ts, "mode": mode, "passed": bool(passed),
                        "lock_sha": lock_sha, "head": head, "seconds": seconds, "blocks": blocks})
        return out
    finally:
        conn.close()


AUDIT_COLUMNS = ("id", "ts", "epoch", "kind", "lineage", "title", "depth", "files_touched",
                 "lines_changed", "elapsed_s", "head", "blocks", "findings", "violated", "detail")


def record_audit(path: Path, row: dict) -> int:
    """Store one audit; ``row`` holds every audit column except ``id``."""
    cols = [c for c in AUDIT_COLUMNS if c != "id"]
    with _connect(path) as conn:
        cur = conn.execute(f"INSERT INTO audits ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                           [row.get(c) for c in cols])
        audit_id = cur.lastrowid
    conn.close()
    return audit_id


def audits(path: Path, lineage: str | None = None) -> list[dict]:
    """Every audit, oldest first, optionally for one lineage."""
    if not path.is_file():
        return []
    conn = _connect(path)
    try:
        sql = f"SELECT {', '.join(AUDIT_COLUMNS)} FROM audits"
        args: tuple = ()
        if lineage is not None:
            sql += " WHERE lineage = ?"
            args = (lineage,)
        rows = conn.execute(sql + " ORDER BY id", args).fetchall()
        return [dict(zip(AUDIT_COLUMNS, r)) for r in rows]
    finally:
        conn.close()
