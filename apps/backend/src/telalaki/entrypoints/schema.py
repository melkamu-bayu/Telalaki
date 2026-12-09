"""Imports every model so ``Base.metadata`` describes the whole schema (Alembic, tests)."""

from telalaki.core import idempotency_model, outbox
from telalaki.core.db import Base
from telalaki.modules.admin import models as admin_models
from telalaki.modules.audit import models as audit_models
from telalaki.modules.bookings import models as booking_models
from telalaki.modules.catalog import models as catalog_models
from telalaki.modules.customers import models as customer_models
from telalaki.modules.customers import places_models
from telalaki.modules.dispatch import models as dispatch_models
from telalaki.modules.drivers import models as driver_models
from telalaki.modules.fleet import models as fleet_models
from telalaki.modules.identity import models as identity_models
from telalaki.modules.ledger import models as ledger_models
from telalaki.modules.ledger import payout_models
from telalaki.modules.media import models as media_models
from telalaki.modules.notifications import models as notifications_models
from telalaki.modules.payments import models as payments_models
from telalaki.modules.pricing import models as pricing_models
from telalaki.modules.ratings import models as ratings_models
from telalaki.modules.support import models as support_models
from telalaki.modules.tracking import models as tracking_models

MODEL_MODULES = (
    outbox, idempotency_model, admin_models, audit_models, booking_models, catalog_models,
    customer_models, places_models, dispatch_models, driver_models, fleet_models, identity_models,
    ledger_models, payout_models, media_models, notifications_models, payments_models,
    pricing_models,
    ratings_models, support_models, tracking_models,
)  # fmt: skip
metadata = Base.metadata
