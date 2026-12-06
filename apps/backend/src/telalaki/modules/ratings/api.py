"""Public interface of the ratings module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.ratings.service import (
    CUSTOMER_TAGS,
    DRIVER_TAGS,
    PERFORMANCE_WINDOW,
    RatingView,
    average,
    rated_trip_ids,
    rating_of,
    record,
    set_hidden,
)

__all__ = [
    "CUSTOMER_TAGS",
    "DRIVER_TAGS",
    "PERFORMANCE_WINDOW",
    "RatingView",
    "average",
    "rated_trip_ids",
    "rating_of",
    "record",
    "set_hidden",
]
