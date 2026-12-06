"""Notifications and templates (M6.3, FR-SYS-06/12, DOC-09 §3) with the default templates for
the DOC-11 §6 and DOC-12 §9 events in English and Amharic. The channels of an event are the
channels it has active templates for. Amharic texts await review by a native speaker.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-06 01:20:35.290936
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PUSH, SMS, INBOX = "PUSH", "SMS", "INBOX"
# event_code: (channels, (en title, en body), (am title, am body))
TEMPLATES = {
    "trip.driver_assigned": (
        (PUSH, INBOX),
        ("Driver assigned", "{{driver_name}} ({{plate}}) is coming for your trip {{reference}}."),
        ("ሹፌር ተመድቧል", "ለጉዞ {{reference}} ሹፌር ተመድቧል፦ {{driver_name}} ({{plate}})።"),
    ),
    "trip.driver_arrived": (
        (PUSH, INBOX),
        ("Driver has arrived", "Your driver is at the pickup point for {{reference}}."),
        ("ሹፌሩ ደርሷል", "ለጉዞ {{reference}} ሹፌሩ መጫኛ ቦታ ደርሷል።"),
    ),
    "trip.picked_up": (
        (PUSH, INBOX),
        ("Goods picked up", "Your goods are on the way ({{reference}})."),
        ("እቃው ተጭኗል", "እቃዎ በመንገድ ላይ ነው ({{reference}})።"),
    ),
    "trip.arrived_dropoff": (
        (PUSH, INBOX),
        ("Driver at drop-off", "The driver is at the drop-off point for {{reference}}."),
        ("ሹፌሩ ማውረጃ ቦታ ደርሷል", "ለጉዞ {{reference}} ሹፌሩ ማውረጃ ቦታ ደርሷል።"),
    ),
    "trip.delivered": (
        (PUSH, INBOX),
        ("Delivered", "Your goods were delivered ({{reference}})."),
        ("ደርሷል", "እቃዎ ደርሷል ({{reference}})።"),
    ),
    "trip.delivery_failed": (
        (PUSH, INBOX),
        (
            "Delivery not completed",
            "The driver could not deliver {{reference}}. Support will contact you.",
        ),
        ("ማድረስ አልተቻለም", "ጉዞ {{reference}} ማድረስ አልተቻለም። የድጋፍ ቡድናችን ያገኝዎታል።"),
    ),
    "trip.no_driver_found": (
        (PUSH, INBOX),
        ("No driver found", "We could not find a driver for {{reference}}. Please try again."),
        ("ሹፌር አልተገኘም", "ለጉዞ {{reference}} ሹፌር ማግኘት አልተቻለም። እባክዎ እንደገና ይሞክሩ።"),
    ),
    "trip.cancelled_by_driver": (
        (PUSH, INBOX),
        (
            "Finding a new driver",
            "Your driver cancelled. We are finding another one for {{reference}}.",
        ),
        ("አዲስ ሹፌር እየፈለግን ነው", "ሹፌሩ ጉዞውን ሰርዟል። ለ{{reference}} ሌላ ሹፌር እየፈለግን ነው።"),
    ),
    "trip.cancelled_by_customer": (
        (PUSH, INBOX),
        ("Trip cancelled", "The customer cancelled trip {{reference}}."),
        ("ጉዞው ተሰርዟል", "ደንበኛው ጉዞ {{reference}}ን ሰርዘዋል።"),
    ),
    "payment.succeeded": (
        (PUSH, INBOX),
        ("Payment received", "Payment of ETB {{amount}} for {{reference}} is complete. Thank you!"),
        ("ክፍያ ተቀብለናል", "ለ{{reference}} የ{{amount}} ብር ክፍያ ተጠናቋል። እናመሰግናለን!"),
    ),
    "application.approved": (
        (PUSH, SMS, INBOX),
        ("Application approved", "Welcome to Telalaki! You can now go online."),
        ("ማመልከቻዎ ጸድቋል", "እንኳን ወደ ተላላኪ በደህና መጡ! አሁን መስመር ላይ መግባት ይችላሉ።"),
    ),
    "application.changes_requested": (
        (PUSH, SMS, INBOX),
        ("Changes needed", "Please update your application in the Telalaki Driver app."),
        ("ማስተካከያ ያስፈልጋል", "እባክዎ በተላላኪ ሹፌር መተግበሪያ ማመልከቻዎን ያስተካክሉ።"),
    ),
    "application.rejected": (
        (PUSH, SMS, INBOX),
        (
            "Application not approved",
            "Your application was not approved. Open the app for details.",
        ),
        ("ማመልከቻዎ አልጸደቀም", "ማመልከቻዎ አልጸደቀም። ዝርዝሩን በመተግበሪያው ይመልከቱ።"),
    ),
    "account.suspended": (
        (PUSH, SMS, INBOX),
        (
            "Account suspended",
            "Your Telalaki account is suspended. Open the app for the reason and how to appeal.",
        ),
        ("አካውንትዎ ታግዷል", "የተላላኪ አካውንትዎ ታግዷል። ምክንያቱንና ይግባኝ የሚጠይቁበትን መንገድ በመተግበሪያው ይመልከቱ።"),
    ),
    "account.reactivated": (
        (PUSH, SMS, INBOX),
        ("Account active again", "Your Telalaki account is active again."),
        ("አካውንትዎ እንደገና ተከፍቷል", "የተላላኪ አካውንትዎ እንደገና ተከፍቷል።"),
    ),
    "wallet.below_warning": (
        (PUSH, INBOX),
        ("Wallet balance low", "You owe ETB {{amount}}. Top up soon to keep receiving jobs."),
        ("የዋሌት ሂሳብዎ ዝቅተኛ ነው", "ያለብዎት ዕዳ {{amount}} ብር ነው። ሥራ መቀበልዎን ለመቀጠል በቅርቡ ይሙሉ።"),
    ),
    "wallet.blocked": (
        (PUSH, SMS, INBOX),
        ("Wallet blocked", "You owe ETB {{amount}} and cannot go online until you top up."),
        ("ዋሌትዎ ታግዷል", "ያለብዎት ዕዳ {{amount}} ብር ስለሆነ እስኪሞሉ ድረስ መስመር ላይ መግባት አይችሉም።"),
    ),
}


def _seed_templates() -> None:
    insert = sa.text(
        "INSERT INTO notification_templates (id, event_code, channel, language_code, title, body)"
        " VALUES (:id, :e, :c, :l, :t, :b)"
    )
    for event, (channels, en, am) in TEMPLATES.items():
        for lang, (title, body) in (("en", en), ("am", am)):
            for channel in channels:
                op.get_bind().execute(
                    insert,
                    {
                        "id": uuid.uuid4(),
                        "e": event,
                        "c": channel,
                        "l": lang,
                        "t": None if channel == SMS else title,
                        "b": body,
                    },
                )


def upgrade() -> None:
    # ### commands auto generated by Alembic - please adjust! ###
    op.create_table(
        "notification_templates",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("event_code", sa.Text(), nullable=False),
        sa.Column("channel", sa.Text(), nullable=False),
        sa.Column("language_code", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("updated_by", sa.UUID(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "channel IN ('PUSH','SMS','EMAIL','INBOX')",
            name=op.f("ck_notification_templates_channel"),
        ),
        sa.ForeignKeyConstraint(
            ["language_code"],
            ["languages.code"],
            name=op.f("fk_notification_templates_language_code"),
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["admin_users.id"], name=op.f("fk_notification_templates_updated_by")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notification_templates")),
        sa.UniqueConstraint(
            "event_code",
            "channel",
            "language_code",
            "version",
            name=op.f("uq_notification_templates_event_code_channel_language_code_version"),
        ),
    )
    op.create_table(
        "notifications",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("recipient_phone", sa.Text(), nullable=True),
        sa.Column("event_code", sa.Text(), nullable=False),
        sa.Column("channel", sa.Text(), nullable=False),
        sa.Column("template_id", sa.UUID(), nullable=True),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "data",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("status", sa.Text(), server_default=sa.text("'QUEUED'"), nullable=False),
        sa.Column("provider_message_id", sa.Text(), nullable=True),
        sa.Column("attempts", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "channel IN ('PUSH','SMS','EMAIL','INBOX')", name=op.f("ck_notifications_channel")
        ),
        sa.CheckConstraint(
            "status IN ('QUEUED','SENT','DELIVERED','FAILED','READ')",
            name=op.f("ck_notifications_status"),
        ),
        sa.ForeignKeyConstraint(
            ["template_id"],
            ["notification_templates.id"],
            name=op.f("fk_notifications_template_id"),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_notifications_user_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
    )
    op.create_index(
        "ix_notifications_inbox",
        "notifications",
        ["user_id", sa.literal_column("created_at DESC")],
        unique=False,
        postgresql_where=sa.text("channel = 'INBOX'"),
    )
    op.create_index(
        "ix_notifications_queued",
        "notifications",
        ["created_at"],
        unique=False,
        postgresql_where=sa.text("status = 'QUEUED'"),
    )
    # ### end Alembic commands ###
    _seed_templates()


def downgrade() -> None:
    # ### commands auto generated by Alembic - please adjust! ###
    op.drop_index(
        "ix_notifications_queued",
        table_name="notifications",
        postgresql_where=sa.text("status = 'QUEUED'"),
    )
    op.drop_index(
        "ix_notifications_inbox",
        table_name="notifications",
        postgresql_where=sa.text("channel = 'INBOX'"),
    )
    op.drop_table("notifications")
    op.drop_table("notification_templates")
    # ### end Alembic commands ###
