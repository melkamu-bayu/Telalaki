"""Public interface of the notifications module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.notifications.router import router
from telalaki.modules.notifications.routing import ReceiverLinks
from telalaki.modules.notifications.service import Delivery, process_outbox, render, send_queued_sms

__all__ = ["Delivery", "ReceiverLinks", "process_outbox", "render", "router", "send_queued_sms"]
