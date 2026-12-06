"""Seed system roles and permissions from DOC-18 §4 (M2.3).

Data is frozen here; ``telalaki.modules.admin.rbac`` is the runtime catalog and an
integration test checks the database matches it. Role ids are fixed for every environment.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PERMISSIONS = [
    ("dashboard.view", "dashboard", "View dashboard KPIs and alerts"),
    ("trips.view", "trips", "View trips"),
    ("trips.monitor", "trips", "Monitor live trips and drivers"),
    ("trips.dispatch", "trips", "Manually assign or reassign drivers"),
    ("trips.cancel", "trips", "Cancel trips"),
    ("trips.pod_override", "trips", "Override proof of delivery"),
    ("customers.view", "customers", "View customers"),
    ("customers.suspend", "customers", "Suspend or reactivate customers"),
    ("drivers.view", "drivers", "View drivers"),
    ("drivers.verify", "drivers", "Review driver documents"),
    ("drivers.approve", "drivers", "Approve or reject driver applications"),
    ("drivers.suspend", "drivers", "Suspend or reactivate drivers"),
    ("vehicles.view", "vehicles", "View vehicles"),
    ("vehicles.verify", "vehicles", "Verify vehicles"),
    ("pricing.view", "pricing", "View pricing"),
    ("pricing.edit", "pricing", "Propose pricing changes (maker)"),
    ("pricing.approve", "pricing", "Approve pricing changes (checker)"),
    ("promotions.manage", "promotions", "Manage promotions"),
    ("config.service_areas", "config", "Manage service areas"),
    ("config.catalog", "config", "Manage catalog (vehicle categories, cargo, service types)"),
    ("config.templates", "config", "Manage notification templates"),
    ("config.settings", "config", "Manage system settings"),
    ("finance.view", "finance", "View finance"),
    ("finance.refund", "finance", "Request refunds"),
    ("finance.adjust", "finance", "Propose ledger adjustments (maker)"),
    ("finance.approve", "finance", "Approve finance requests (checker)"),
    ("finance.payouts", "finance", "Generate and execute payouts"),
    ("support.view", "support", "View support tickets"),
    ("support.manage", "support", "Handle support tickets"),
    ("support.incidents", "support", "Handle incidents"),
    ("reports.view", "reports", "View reports"),
    ("reports.export", "reports", "Export reports"),
    ("admins.manage", "admins", "Manage admin users and roles"),
    ("audit.view", "audit", "View the audit log"),
    (
        "pii.view_restricted",
        "pii",
        "View restricted personal data (ID images, full account numbers)",
    ),
]

ROLES = [
    ("01a247be-6b57-7325-9331-aed6134c8c87", "SUPER_ADMIN", "Super Admin"),
    ("01a247be-6b5a-796e-aedd-961087363e11", "OPERATIONS_MANAGER", "Operations Manager"),
    ("01a247be-6b5d-7f67-b258-d9913c2e6b78", "VERIFICATION_OFFICER", "Verification Officer"),
    ("01a247be-6b5f-7b82-8a54-5f5231d6224a", "DISPATCHER", "Dispatcher"),
    ("01a247be-6b62-7cad-ad07-4e1a09bdfef5", "SUPPORT_AGENT", "Support Agent"),
    ("01a247be-6b64-77a9-bf4a-1c867db78da0", "FINANCE_OFFICER", "Finance Officer"),
    ("01a247be-6b67-753c-81b0-f2a1ac81c3ae", "ANALYST", "Analyst"),
]

GRANTS = [
    ("SUPER_ADMIN", "admins.manage"),
    ("SUPER_ADMIN", "audit.view"),
    ("SUPER_ADMIN", "config.catalog"),
    ("SUPER_ADMIN", "config.service_areas"),
    ("SUPER_ADMIN", "config.settings"),
    ("SUPER_ADMIN", "config.templates"),
    ("SUPER_ADMIN", "customers.suspend"),
    ("SUPER_ADMIN", "customers.view"),
    ("SUPER_ADMIN", "dashboard.view"),
    ("SUPER_ADMIN", "drivers.approve"),
    ("SUPER_ADMIN", "drivers.suspend"),
    ("SUPER_ADMIN", "drivers.verify"),
    ("SUPER_ADMIN", "drivers.view"),
    ("SUPER_ADMIN", "finance.adjust"),
    ("SUPER_ADMIN", "finance.approve"),
    ("SUPER_ADMIN", "finance.payouts"),
    ("SUPER_ADMIN", "finance.refund"),
    ("SUPER_ADMIN", "finance.view"),
    ("SUPER_ADMIN", "pii.view_restricted"),
    ("SUPER_ADMIN", "pricing.approve"),
    ("SUPER_ADMIN", "pricing.edit"),
    ("SUPER_ADMIN", "pricing.view"),
    ("SUPER_ADMIN", "promotions.manage"),
    ("SUPER_ADMIN", "reports.export"),
    ("SUPER_ADMIN", "reports.view"),
    ("SUPER_ADMIN", "support.incidents"),
    ("SUPER_ADMIN", "support.manage"),
    ("SUPER_ADMIN", "support.view"),
    ("SUPER_ADMIN", "trips.cancel"),
    ("SUPER_ADMIN", "trips.dispatch"),
    ("SUPER_ADMIN", "trips.monitor"),
    ("SUPER_ADMIN", "trips.pod_override"),
    ("SUPER_ADMIN", "trips.view"),
    ("SUPER_ADMIN", "vehicles.verify"),
    ("SUPER_ADMIN", "vehicles.view"),
    ("OPERATIONS_MANAGER", "config.catalog"),
    ("OPERATIONS_MANAGER", "config.service_areas"),
    ("OPERATIONS_MANAGER", "config.templates"),
    ("OPERATIONS_MANAGER", "customers.suspend"),
    ("OPERATIONS_MANAGER", "customers.view"),
    ("OPERATIONS_MANAGER", "dashboard.view"),
    ("OPERATIONS_MANAGER", "drivers.approve"),
    ("OPERATIONS_MANAGER", "drivers.suspend"),
    ("OPERATIONS_MANAGER", "drivers.verify"),
    ("OPERATIONS_MANAGER", "drivers.view"),
    ("OPERATIONS_MANAGER", "finance.refund"),
    ("OPERATIONS_MANAGER", "finance.view"),
    ("OPERATIONS_MANAGER", "pricing.edit"),
    ("OPERATIONS_MANAGER", "pricing.view"),
    ("OPERATIONS_MANAGER", "promotions.manage"),
    ("OPERATIONS_MANAGER", "reports.export"),
    ("OPERATIONS_MANAGER", "reports.view"),
    ("OPERATIONS_MANAGER", "support.incidents"),
    ("OPERATIONS_MANAGER", "support.manage"),
    ("OPERATIONS_MANAGER", "support.view"),
    ("OPERATIONS_MANAGER", "trips.cancel"),
    ("OPERATIONS_MANAGER", "trips.dispatch"),
    ("OPERATIONS_MANAGER", "trips.monitor"),
    ("OPERATIONS_MANAGER", "trips.pod_override"),
    ("OPERATIONS_MANAGER", "trips.view"),
    ("OPERATIONS_MANAGER", "vehicles.verify"),
    ("OPERATIONS_MANAGER", "vehicles.view"),
    ("VERIFICATION_OFFICER", "dashboard.view"),
    ("VERIFICATION_OFFICER", "drivers.approve"),
    ("VERIFICATION_OFFICER", "drivers.verify"),
    ("VERIFICATION_OFFICER", "drivers.view"),
    ("VERIFICATION_OFFICER", "pii.view_restricted"),
    ("VERIFICATION_OFFICER", "vehicles.verify"),
    ("VERIFICATION_OFFICER", "vehicles.view"),
    ("DISPATCHER", "customers.view"),
    ("DISPATCHER", "dashboard.view"),
    ("DISPATCHER", "drivers.view"),
    ("DISPATCHER", "support.manage"),
    ("DISPATCHER", "support.view"),
    ("DISPATCHER", "trips.cancel"),
    ("DISPATCHER", "trips.dispatch"),
    ("DISPATCHER", "trips.monitor"),
    ("DISPATCHER", "trips.pod_override"),
    ("DISPATCHER", "trips.view"),
    ("DISPATCHER", "vehicles.view"),
    ("SUPPORT_AGENT", "customers.view"),
    ("SUPPORT_AGENT", "dashboard.view"),
    ("SUPPORT_AGENT", "drivers.view"),
    ("SUPPORT_AGENT", "finance.refund"),
    ("SUPPORT_AGENT", "support.incidents"),
    ("SUPPORT_AGENT", "support.manage"),
    ("SUPPORT_AGENT", "support.view"),
    ("SUPPORT_AGENT", "trips.cancel"),
    ("SUPPORT_AGENT", "trips.monitor"),
    ("SUPPORT_AGENT", "trips.view"),
    ("SUPPORT_AGENT", "vehicles.view"),
    ("FINANCE_OFFICER", "customers.view"),
    ("FINANCE_OFFICER", "dashboard.view"),
    ("FINANCE_OFFICER", "drivers.view"),
    ("FINANCE_OFFICER", "finance.adjust"),
    ("FINANCE_OFFICER", "finance.approve"),
    ("FINANCE_OFFICER", "finance.payouts"),
    ("FINANCE_OFFICER", "finance.refund"),
    ("FINANCE_OFFICER", "finance.view"),
    ("FINANCE_OFFICER", "pii.view_restricted"),
    ("FINANCE_OFFICER", "pricing.approve"),
    ("FINANCE_OFFICER", "pricing.view"),
    ("FINANCE_OFFICER", "reports.export"),
    ("FINANCE_OFFICER", "reports.view"),
    ("FINANCE_OFFICER", "support.view"),
    ("FINANCE_OFFICER", "trips.monitor"),
    ("FINANCE_OFFICER", "trips.view"),
    ("ANALYST", "dashboard.view"),
    ("ANALYST", "finance.view"),
    ("ANALYST", "pricing.view"),
    ("ANALYST", "reports.export"),
    ("ANALYST", "reports.view"),
    ("ANALYST", "trips.view"),
]


def upgrade() -> None:
    permissions = sa.table(
        "permissions", sa.column("code"), sa.column("module"), sa.column("description")
    )
    roles = sa.table(
        "roles",
        sa.column("id", sa.UUID()),
        sa.column("code"),
        sa.column("name"),
        sa.column("is_system"),
    )
    op.bulk_insert(
        permissions, [{"code": c, "module": m, "description": d} for c, m, d in PERMISSIONS]
    )
    op.bulk_insert(roles, [{"id": i, "code": c, "name": n, "is_system": True} for i, c, n in ROLES])
    for role_code, permission in GRANTS:
        op.execute(
            sa.text(
                "INSERT INTO role_permissions (role_id, permission_code) "
                "SELECT id, :permission FROM roles WHERE code = :role"
            ).bindparams(role=role_code, permission=permission)
        )


def downgrade() -> None:
    codes = [c for _, c, _ in ROLES]
    op.execute(
        sa.text(
            "DELETE FROM role_permissions "
            "WHERE role_id IN (SELECT id FROM roles WHERE code = ANY(:c))"
        ).bindparams(c=codes)
    )
    op.execute(sa.text("DELETE FROM roles WHERE code = ANY(:c)").bindparams(c=codes))
    op.execute(
        sa.text("DELETE FROM permissions WHERE code = ANY(:c)").bindparams(
            c=[c for c, _, _ in PERMISSIONS]
        )
    )
