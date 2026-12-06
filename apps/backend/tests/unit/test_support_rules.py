"""Support workflow rules (DOC-15 §17/§18)."""

import datetime as dt

import pytest

from telalaki.modules.support import rules

NOW = dt.datetime(2026, 12, 6, 9, 0, tzinfo=dt.UTC)


@pytest.mark.parametrize(
    ("ticket_type", "active", "expected"),
    [
        ("SOS", False, "URGENT"),
        ("PAYMENT", False, "HIGH"),
        ("GENERAL", True, "HIGH"),
        ("FEEDBACK", True, "HIGH"),
        ("FEEDBACK", False, "LOW"),
        ("COMPLAINT", False, "NORMAL"),
    ],
)
def test_default_priority(ticket_type: str, active: bool, expected: str) -> None:
    assert rules.default_priority(ticket_type, active) == expected


def test_sla_targets() -> None:
    assert rules.sla_due("URGENT", NOW) == NOW + dt.timedelta(minutes=5)
    assert rules.sla_due("HIGH", NOW) == NOW + dt.timedelta(minutes=30)
    assert set(rules.SLA) == {"LOW", "NORMAL", "HIGH", "URGENT"}


def test_agent_moves() -> None:
    assert rules.can_move("OPEN", "IN_PROGRESS")
    assert rules.can_move("IN_PROGRESS", "RESOLVED")
    assert rules.can_move("RESOLVED", "REOPENED")
    assert not rules.can_move("OPEN", "RESOLVED")  # someone works on it first
    assert not rules.can_move("RESOLVED", "ESCALATED")
    assert not any(rules.can_move("CLOSED", s) for s in rules.AGENT_MOVES)
    assert set(rules.AGENT_MOVES) == set(rules.OPEN_STATUSES) | {"RESOLVED", "CLOSED"}


def test_critical_incidents_are_urgent() -> None:
    assert rules.SEVERITY_PRIORITY["CRITICAL"] == "URGENT"
    assert dt.timedelta(hours=72) == rules.INCIDENT_WINDOW
