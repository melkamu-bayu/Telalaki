"""System roles and permissions (DOC-18 §4). Generated from the DOC-18 matrix and
reviewed; migration 0005 seeds exactly this, and a test compares the database with it.

Matrix rules: "a / b" rows with ✓ grant both; "view" grants only the .view permission;
Finance Officer's "✓ (accounts)" on pii.view_restricted is limited to bank/payout account
numbers by object-level checks where that data is shown.
"""

PERMISSIONS: dict[str, str] = {
    "dashboard.view": "View dashboard KPIs and alerts",
    "trips.view": "View trips",
    "trips.monitor": "Monitor live trips and drivers",
    "trips.dispatch": "Manually assign or reassign drivers",
    "trips.cancel": "Cancel trips",
    "trips.pod_override": "Override proof of delivery",
    "customers.view": "View customers",
    "customers.suspend": "Suspend or reactivate customers",
    "drivers.view": "View drivers",
    "drivers.verify": "Review driver documents",
    "drivers.approve": "Approve or reject driver applications",
    "drivers.suspend": "Suspend or reactivate drivers",
    "vehicles.view": "View vehicles",
    "vehicles.verify": "Verify vehicles",
    "pricing.view": "View pricing",
    "pricing.edit": "Propose pricing changes (maker)",
    "pricing.approve": "Approve pricing changes (checker)",
    "promotions.manage": "Manage promotions",
    "config.service_areas": "Manage service areas",
    "config.catalog": "Manage catalog (vehicle categories, cargo, service types)",
    "config.templates": "Manage notification templates",
    "config.settings": "Manage system settings",
    "finance.view": "View finance",
    "finance.refund": "Request refunds",
    "finance.adjust": "Propose ledger adjustments (maker)",
    "finance.approve": "Approve finance requests (checker)",
    "finance.payouts": "Generate and execute payouts",
    "support.view": "View support tickets",
    "support.manage": "Handle support tickets",
    "support.incidents": "Handle incidents",
    "reports.view": "View reports",
    "reports.export": "Export reports",
    "admins.manage": "Manage admin users and roles",
    "audit.view": "View the audit log",
    "pii.view_restricted": "View restricted personal data (ID images, full account numbers)",
}

ROLES: dict[str, tuple[str, frozenset[str]]] = {
    "SUPER_ADMIN": ("Super Admin", frozenset(PERMISSIONS)),
    "OPERATIONS_MANAGER": ("Operations Manager", frozenset({
        "dashboard.view", "trips.view", "trips.monitor", "trips.dispatch", "trips.cancel",
        "trips.pod_override", "customers.view", "customers.suspend", "drivers.view",
        "drivers.verify", "drivers.approve", "drivers.suspend", "vehicles.view",
        "vehicles.verify", "pricing.view", "pricing.edit", "promotions.manage",
        "config.service_areas", "config.catalog", "config.templates", "finance.view",
        "finance.refund", "support.view", "support.manage", "support.incidents",
        "reports.view", "reports.export",
    })),
    "VERIFICATION_OFFICER": ("Verification Officer", frozenset({
        "dashboard.view", "drivers.view", "drivers.verify", "drivers.approve", "vehicles.view",
        "vehicles.verify", "pii.view_restricted",
    })),
    "DISPATCHER": ("Dispatcher", frozenset({
        "dashboard.view", "trips.view", "trips.monitor", "trips.dispatch", "trips.cancel",
        "trips.pod_override", "customers.view", "drivers.view", "vehicles.view",
        "support.view", "support.manage",
    })),
    "SUPPORT_AGENT": ("Support Agent", frozenset({
        "dashboard.view", "trips.view", "trips.monitor", "trips.cancel", "customers.view",
        "drivers.view", "vehicles.view", "finance.refund", "support.view", "support.manage",
        "support.incidents",
    })),
    "FINANCE_OFFICER": ("Finance Officer", frozenset({
        "dashboard.view", "trips.view", "trips.monitor", "customers.view", "drivers.view",
        "pricing.view", "pricing.approve", "finance.view", "finance.refund", "finance.adjust",
        "finance.approve", "finance.payouts", "support.view", "reports.view", "reports.export",
        "pii.view_restricted",
    })),
    "ANALYST": ("Analyst", frozenset({
        "dashboard.view", "trips.view", "pricing.view", "finance.view", "reports.view",
        "reports.export",
    })),
}  # fmt: skip

SUPER_ADMIN = "SUPER_ADMIN"


def permission_module(code: str) -> str:
    return code.split(".", 1)[0]
