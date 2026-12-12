"""DriftBench: gates that hold an agent to the canon, and flatmeter, which reads how far the work moves.

Two faces share one package.

* The worker's face is the gate chain (:func:`run_chain`). Every gate in it passes only when the
  work satisfies it: canon files and sections match their sealed hashes, changed files parse,
  invariant suites pass. A worker sees these gates and their blocks.
* The auditor's face is the drift vector (:func:`read_vector`): direction from the gate log,
  magnitude from flatmeter's lineage reading. A lineage signal is readable by rewriting text,
  so these signals stay with the auditor and stay out of the worker's loop.
"""

__version__ = "0.4.1"

from .chain import ChainResult, run_chain  # noqa: E402
from .config import Config, Invariant, load_config  # noqa: E402
from .lock import build_lock, read_lock, write_lock  # noqa: E402

__all__ = ["ChainResult", "Config", "Invariant", "__version__", "build_lock", "load_config",
           "read_lock", "read_vector", "run_chain", "write_lock"]


def read_vector(*args, **kwargs):
    """Direction from the gate log and, given a package, magnitude from flatmeter."""
    from .vector import read_vector as _read_vector
    return _read_vector(*args, **kwargs)
