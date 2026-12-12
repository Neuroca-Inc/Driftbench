"""A research package, zip or folder, read through the same interface the gates use for a repo."""

from __future__ import annotations

from pathlib import Path

from flatmeter.lineage import iter_files

from .config import Config

INHERITED = ("parent/", "parents/", "ancestry/", "originals/", "sources/", "standards/")


class PackageTree:
    """Every file of one package, held in memory, paths relative to the package root."""

    mode = "package"

    def __init__(self, source: str | Path, cfg: Config | None = None, own_only: bool = False):
        """``own_only`` keeps the package's own files and leaves inherited folders aside."""
        self.source = Path(source).expanduser().resolve()
        self.cfg = cfg
        self._files = {rel: blob for rel, blob in iter_files(self.source)
                       if not (cfg and cfg.excluded(rel)) and "__MACOSX/" not in rel
                       and not (own_only and self._inherited(rel))}

    @staticmethod
    def _inherited(rel: str) -> bool:
        return rel.startswith(INHERITED) or any(f"/{d}" in f"/{rel}" for d in INHERITED)

    def files(self) -> list[str]:
        return sorted(self._files)

    def read(self, rel: str) -> bytes | None:
        return self._files.get(rel)

    def changed(self) -> None:
        return None
