"""Admin operations (M6.7, FR-ADM-DSH-02, FR-ADM-TRP-03, DOC-13 §4/§11).

Settings for the dashboard's alerts: ``trip.stuck_alert_minutes`` (DOC-13 §11 default; a
service type's own ``stuck_alert_minutes`` overrides it per status) and
``trip.gps_lost_alert_minutes`` (DOC-15 X5). The template that tells the customer and the
driver that support cancelled a trip; the Amharic text awaits review by a native speaker.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-06 12:10:00.000000
"""

import json
import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STUCK = {"DRIVER_ASSIGNED": 45, "LOADING": 90, "IN_TRANSIT": 180}  # [BASELINE] minutes
CANCELLED_BY_ADMIN = (
    ("en", "Trip cancelled", "Trip {{reference}} was cancelled by Telalaki support."),
    ("am", "ጉዞው ተሰርዟል", "ጉዞ {{reference}} በተላላኪ ድጋፍ ሰጪ ቡድን ተሰርዟል።"),
)


def upgrade() -> None:
    bind = op.get_bind()
    insert = sa.text(
        "INSERT INTO system_settings (key, value, value_type, min_value, max_value, description)"
        " VALUES (:k, CAST(:v AS jsonb), :t, :lo, :hi, :d)"
    )
    bind.execute(
        insert,
        {
            "k": "trip.stuck_alert_minutes",
            "v": json.dumps(STUCK),
            "t": "json",
            "lo": None,
            "hi": None,
            "d": "Minutes in a status before a stuck-trip alert (service types may override)",
        },
    )
    bind.execute(
        insert,
        {
            "k": "trip.gps_lost_alert_minutes",
            "v": "5",
            "t": "int",
            "lo": 1,
            "hi": 60,
            "d": "Minutes without a driver location on an active trip before an alert",
        },
    )
    for lang, title, body in CANCELLED_BY_ADMIN:
        for channel in ("PUSH", "INBOX", "SMS"):
            bind.execute(
                sa.text(
                    "INSERT INTO notification_templates"
                    " (id, event_code, channel, language_code, title, body)"
                    " VALUES (:id, 'trip.cancelled_by_admin', :c, :l, :t, :b)"
                ),
                {"id": uuid.uuid4(), "c": channel, "l": lang, "t": title, "b": body},
            )


def downgrade() -> None:
    # Sent notifications keep their text; only the link to the template goes.
    op.execute(
        "UPDATE notifications SET template_id = NULL WHERE template_id IN"
        " (SELECT id FROM notification_templates WHERE event_code = 'trip.cancelled_by_admin')"
    )
    op.execute("DELETE FROM notification_templates WHERE event_code = 'trip.cancelled_by_admin'")
    op.execute(
        "DELETE FROM system_settings"
        " WHERE key IN ('trip.stuck_alert_minutes', 'trip.gps_lost_alert_minutes')"
    )
