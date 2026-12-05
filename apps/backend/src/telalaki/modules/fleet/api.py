"""Public interface of the fleet module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.fleet.router import router

__all__ = ["router"]
