"""Project configuration: which files are canon, which invariant suites guard them, where state lives.

The configuration file is ``driftbench.json`` at the project root. Every lock covers it, so an
edit to the configuration reads as a canon change at the next gate.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

CONFIG_NAME = "driftbench.json"
STATE_DIR = ".driftbench"
DEFAULT_LOCK = f"{STATE_DIR}/lock.json"
DEFAULT_LOG = f"{STATE_DIR}/log.sqlite"
DEFAULT_EXCLUDE = (
    ".git/**", f"{STATE_DIR}/**", "**/__pycache__/**", "**/.pytest_cache/**",
    ".venv/**", "venv/**", "**/node_modules/**", "**/*.egg-info/**", "build/**", "dist/**",
)
DEFAULT_SYNTAX = ("**/*.py", "**/*.json", "**/*.toml")


class ConfigError(Exception):
    """A configuration the gate chain is unable to use."""


@lru_cache(maxsize=512)
def glob_regex(pattern: str) -> re.Pattern:
    """A compiled regex for a project glob.

    ``**/`` spans any number of folders, ``**`` spans anything, ``*`` and ``?`` stay inside one
    path segment. Patterns use forward slashes and are relative to the project root.
    """
    out: list[str] = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out) + r"\Z")


def matches(rel: str, patterns) -> bool:
    return any(glob_regex(p).match(rel) for p in patterns)


@dataclass
class Invariant:
    """One executable suite that encodes properties of the project."""

    name: str
    run: list[str]
    paths: list[str] = field(default_factory=list)
    timeout: int = 900

    def payload(self) -> dict:
        return {"name": self.name, "run": self.run, "paths": self.paths, "timeout": self.timeout}


@dataclass
class Config:
    root: Path
    canon: list[str] = field(default_factory=list)
    invariants: list[Invariant] = field(default_factory=list)
    syntax: list[str] = field(default_factory=lambda: list(DEFAULT_SYNTAX))
    exclude: list[str] = field(default_factory=lambda: list(DEFAULT_EXCLUDE))
    lock: str = DEFAULT_LOCK
    log: str = DEFAULT_LOG
    present: bool = False

    @property
    def lock_path(self) -> Path:
        return _resolve(self.root, self.lock)

    @property
    def log_path(self) -> Path:
        return _resolve(self.root, self.log)

    def excluded(self, rel: str) -> bool:
        return matches(rel, self.exclude)

    def payload(self) -> dict:
        return {
            "canon": self.canon,
            "invariants": [inv.payload() for inv in self.invariants],
            "syntax": self.syntax,
            "exclude": self.exclude,
            "lock": self.lock,
            "log": self.log,
        }


def _resolve(root: Path, value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else root / path


def _strings(value, key: str) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return list(value)
    raise ConfigError(f"{CONFIG_NAME}: '{key}' takes a string or a list of strings")


def _invariant(raw, index: int) -> Invariant:
    if not isinstance(raw, dict):
        raise ConfigError(f"{CONFIG_NAME}: invariants[{index}] is an object with 'name' and 'run'")
    run = raw.get("run")
    if isinstance(run, str):
        run = run.split()
    if not (isinstance(run, list) and run and all(isinstance(r, str) for r in run)):
        raise ConfigError(f"{CONFIG_NAME}: invariants[{index}].run is a command list, "
                          "for example [\"python\", \"-m\", \"pytest\", \"-q\", \"tests/invariants\"]")
    name = str(raw.get("name") or f"invariant-{index}")
    timeout = raw.get("timeout", 900)
    if not isinstance(timeout, int) or timeout < 1:
        raise ConfigError(f"{CONFIG_NAME}: invariants[{index}].timeout is a whole number of seconds")
    return Invariant(name=name, run=run, paths=_strings(raw.get("paths"), "paths"), timeout=timeout)


def load_config(root: str | Path) -> Config:
    """Read ``driftbench.json`` under root; defaults apply to every key it leaves out."""
    root = Path(root).expanduser().resolve()
    path = root / CONFIG_NAME
    cfg = Config(root=root)
    if not path.is_file():
        return cfg
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ConfigError(f"{CONFIG_NAME} holds invalid JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"{CONFIG_NAME} holds one JSON object")
    cfg.present = True
    cfg.canon = _strings(raw.get("canon"), "canon")
    cfg.invariants = [_invariant(r, i) for i, r in enumerate(raw.get("invariants") or [])]
    if "syntax" in raw:
        cfg.syntax = _strings(raw.get("syntax"), "syntax")
    if "exclude" in raw:
        cfg.exclude = list(DEFAULT_EXCLUDE) + _strings(raw.get("exclude"), "exclude")
    cfg.lock = str(raw.get("lock") or DEFAULT_LOCK)
    cfg.log = str(raw.get("log") or DEFAULT_LOG)
    return cfg


TEMPLATE = {
    "canon": ["docs/canon/**", "tests/invariants/**"],
    "invariants": [
        {
            "name": "invariants",
            "run": ["python", "-m", "pytest", "-q", "tests/invariants"],
            "paths": ["tests/invariants/**"],
            "timeout": 900,
        }
    ],
    "syntax": list(DEFAULT_SYNTAX),
}
