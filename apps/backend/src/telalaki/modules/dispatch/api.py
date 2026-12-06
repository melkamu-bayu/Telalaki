"""Public interface of the dispatch module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.dispatch.engine import TickResult, tick
from telalaki.modules.dispatch.router import router

__all__ = ["TickResult", "router", "tick"]
