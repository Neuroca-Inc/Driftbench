"""flatmeter: stagnation signals from a research package's own lineage.

Every package nests its parent under ``parent/``, so one archive carries its whole history.
The meter reads that history and reports how vocabulary, executed numbers, deferrals and
targets move from run to run. The signals are evidence for a reasoning agent to weigh.
"""

__version__ = "0.10.7"

from .api import Reading, analyze  # noqa: E402
from .items import Item, find_items  # noqa: E402
from .leads import Leads, collect  # noqa: E402
from .lineage import FlatmeterError, Step, load_lineage  # noqa: E402
from .pinning import pin_against  # noqa: E402
from .redteam import ATTACKS, build_attacks  # noqa: E402

__all__ = [
    "ATTACKS", "FlatmeterError", "Item", "Leads", "Reading", "Step", "__version__",
    "analyze", "build_attacks", "collect", "find_items", "load_lineage", "pin_against",
]
