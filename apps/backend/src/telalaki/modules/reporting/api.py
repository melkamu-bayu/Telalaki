"""Public interface of the reporting module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.reporting.router import router

__all__ = ["router"]
