"""Public interface of the catalog module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.catalog.service import is_active_city

__all__ = ["is_active_city"]
