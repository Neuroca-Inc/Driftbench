"""Views of a project's files: the working tree, or the git index that a commit is about to record."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .config import Config


class TreeError(Exception):
    """A file view the gate chain is unable to open."""


def git(root: Path, *args: str, binary: bool = False) -> bytes | str | None:
    """Output of a git command run at root, or None when git or the repository is absent."""
    try:
        done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=False)
    except OSError:
        return None
    if done.returncode != 0:
        return None
    return done.stdout if binary else done.stdout.decode("utf-8", "replace")


def is_repo(root: Path) -> bool:
    out = git(root, "rev-parse", "--is-inside-work-tree")
    return bool(out) and out.strip() == "true"


def head(root: Path) -> str | None:
    out = git(root, "rev-parse", "HEAD")
    return out.strip() if out else None


def _split_z(blob: bytes | None) -> list[str]:
    if not blob:
        return []
    return [p.decode("utf-8", "surrogateescape") for p in blob.split(b"\0") if p]


class WorkTree:
    """Files as they sit on disk under the project root."""

    mode = "worktree"

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.root = cfg.root

    def files(self) -> list[str]:
        out: list[str] = []
        for folder, dirs, names in os.walk(self.root):
            here = Path(folder).relative_to(self.root).as_posix()
            here = "" if here == "." else here + "/"
            dirs[:] = sorted(d for d in dirs if not self.cfg.excluded(f"{here}{d}/x"))
            for name in sorted(names):
                rel = here + name
                if not self.cfg.excluded(rel):
                    out.append(rel)
        return out

    def read(self, rel: str) -> bytes | None:
        path = self.root / rel
        return path.read_bytes() if path.is_file() else None

    def changed(self) -> list[str] | None:
        """Tracked files with edits plus untracked files, or None outside a git repository."""
        if not is_repo(self.root):
            return None
        blob = git(self.root, "status", "--porcelain=v1", "-z", "--untracked-files=all", binary=True)
        out: list[str] = []
        parts = _split_z(blob)
        i = 0
        while i < len(parts):
            entry = parts[i]
            code, rel = entry[:2], entry[3:]
            if code[0] in "RC":
                i += 1  # the original path of a rename follows
            if "D" not in code:
                out.append(rel)
            i += 1
        return [r for r in out if not self.cfg.excluded(r)]


class GitIndex:
    """Files as the git index holds them: the content the next commit records."""

    mode = "staged"

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.root = cfg.root
        if not is_repo(self.root):
            raise TreeError(f"{self.root} is outside a git repository; --staged reads the git index")
        self._listed: list[str] | None = None

    def files(self) -> list[str]:
        if self._listed is None:
            listed = _split_z(git(self.root, "ls-files", "-z", "--cached", binary=True))
            self._listed = sorted(r for r in listed if not self.cfg.excluded(r))
        return self._listed

    def read(self, rel: str) -> bytes | None:
        if rel not in set(self.files()):
            return None
        blob = git(self.root, "cat-file", "blob", f":{rel}", binary=True)
        return blob if isinstance(blob, bytes) else None

    def changed(self) -> list[str]:
        blob = git(self.root, "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR", binary=True)
        return [r for r in _split_z(blob) if not self.cfg.excluded(r)]


def open_tree(cfg: Config, staged: bool) -> WorkTree | GitIndex:
    return GitIndex(cfg) if staged else WorkTree(cfg)
