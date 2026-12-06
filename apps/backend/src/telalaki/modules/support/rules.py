"""Ticket workflow, priorities and SLAs (DOC-15 §17/§18)."""

import datetime as dt

# First-response targets [BASELINE]. Business hours are not defined yet (support.hours is
# TBD), so NORMAL and LOW run on calendar time.
SLA = {
    "URGENT": dt.timedelta(minutes=5),
    "HIGH": dt.timedelta(minutes=30),
    "NORMAL": dt.timedelta(hours=8),
    "LOW": dt.timedelta(days=2),
}
INCIDENT_WINDOW = dt.timedelta(hours=72)  # FR-CUS-27 [BASELINE]
WAITING_CLOSES_AFTER = dt.timedelta(days=7)
RESOLVED_CLOSES_AFTER = dt.timedelta(days=3)

OPEN_STATUSES = ("OPEN", "IN_PROGRESS", "WAITING_ON_USER", "ESCALATED", "REOPENED")
# What an agent may do (DOC-15 §17); assignment moves OPEN/REOPENED to IN_PROGRESS.
AGENT_MOVES: dict[str, frozenset[str]] = {
    "OPEN": frozenset({"IN_PROGRESS", "ESCALATED"}),
    "IN_PROGRESS": frozenset({"WAITING_ON_USER", "ESCALATED", "RESOLVED"}),
    "WAITING_ON_USER": frozenset({"IN_PROGRESS", "CLOSED"}),
    "ESCALATED": frozenset({"IN_PROGRESS"}),
    "RESOLVED": frozenset({"CLOSED", "REOPENED"}),
    "REOPENED": frozenset({"IN_PROGRESS"}),
    "CLOSED": frozenset(),
}
RESOLUTION_CODES = frozenset(
    {"NO_CHANGE", "FARE_ADJUSTED", "REFUNDED", "FEE_WAIVED", "DRIVER_WARNED", "CUSTOMER_WARNED",
     "INFORMATION_PROVIDED", "DUPLICATE", "OTHER"}
)  # fmt: skip
SEVERITY_PRIORITY = {"CRITICAL": "URGENT", "HIGH": "HIGH", "MEDIUM": "NORMAL", "LOW": "NORMAL"}


def default_priority(ticket_type: str, trip_active: bool) -> str:
    if ticket_type == "SOS":
        return "URGENT"
    if ticket_type == "PAYMENT" or trip_active:
        return "HIGH"  # active trip or payment (DOC-15 §17)
    if ticket_type == "FEEDBACK":
        return "LOW"
    return "NORMAL"


def sla_due(priority: str, now: dt.datetime) -> dt.datetime:
    return now + SLA[priority]


def can_move(before: str, after: str) -> bool:
    return after in AGENT_MOVES.get(before, frozenset())
