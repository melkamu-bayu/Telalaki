"""Public interface of the payments module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.payments.router import router

__all__ = ["router"]
