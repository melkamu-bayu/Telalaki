"""Manual reassignment (M6.10, FR-ADM-TRP-02): the template that tells a driver that support
gave the trip to another driver. The Amharic text awaits review by a native speaker.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-06 14:00:00.000000
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CODE = "trip.reassigned_by_admin"
TEXTS = (
    (
        "en",
        "Trip reassigned",
        "Trip {{reference}} was given to another driver by Telalaki support.",
    ),
    ("am", "ጉዞው ተዛውሯል", "ጉዞ {{reference}} በተላላኪ ድጋፍ ሰጪ ቡድን ለሌላ አሽከርካሪ ተሰጥቷል።"),
)


def upgrade() -> None:
    bind = op.get_bind()
    for lang, title, body in TEXTS:
        for channel in ("PUSH", "INBOX", "SMS"):
            bind.execute(
                sa.text(
                    "INSERT INTO notification_templates"
                    " (id, event_code, channel, language_code, title, body)"
                    " VALUES (:id, :e, :c, :l, :t, :b)"
                ),
                {"id": uuid.uuid4(), "e": CODE, "c": channel, "l": lang, "t": title, "b": body},
            )


def downgrade() -> None:
    # Sent notifications keep their text; only the link to the template goes.
    bind = op.get_bind()
    bind.execute(
        sa.text(
            "UPDATE notifications SET template_id = NULL WHERE template_id IN"
            " (SELECT id FROM notification_templates WHERE event_code = :e)"
        ),
        {"e": CODE},
    )
    bind.execute(sa.text("DELETE FROM notification_templates WHERE event_code = :e"), {"e": CODE})
