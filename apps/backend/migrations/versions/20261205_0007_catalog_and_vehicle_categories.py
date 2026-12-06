"""Catalog: service areas, cargo categories, service types, vehicle categories, fit matrix (M3.1).

Tables as in the reference schema (DOC-09 §3). Seed per DOC-09 §12, DOC-15 §2 and §6.1, and
CR-001 §4 to §6. **All capacities, surcharges and size presets are [PLACEHOLDER — NOT FOR
PRODUCTION]**: vehicle capacities wait for field measurements (Q-20), Amharic names are drafts
for translators (ACT-04), and the prohibited list waits for REG-01 Q-10.

Two seeds depend on the environment the migration runs in (``TELALAKI_ENV``):

- MOTORCYCLE, SEDAN and SUV_WAGON are active in Addis Ababa outside production and inactive
  in production until the legal gates Q-17/Q-18 close (DOC-09 §12, D-17). An admin activates
  them later (API-292).
- The Addis Ababa service area is a rough approximation for development and testing only.
  Production gets no service area from this migration: the real boundary is drawn in the
  admin portal (AS-18), so until then every address is outside the service area.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql

from telalaki.core.config import get_settings
from telalaki.core.ids import uuid7

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ADDIS_ABABA = "01a24767-e9ef-72dd-8284-95d23f8c37f2"

# Approximate outline of Addis Ababa (lon lat), development and testing only.
DEV_ADDIS_BOUNDARY = (
    "MULTIPOLYGON(((38.66 8.84, 38.88 8.84, 38.92 8.95, 38.88 9.08, 38.74 9.10, "
    "38.66 9.04, 38.64 8.94, 38.66 8.84)))"
)

# code, name_en, name_am (draft), surcharge_bps, suggests_helpers, requires_dimensions,
# requires_photo, is_prohibited
CARGO = (
    ("DOCUMENTS", "Documents", "ሰነዶች", 0, False, False, False, False),
    ("SMALL_PARCEL", "Small parcel", "ትንሽ ጥቅል", 0, False, False, False, False),
    ("GROCERIES", "Groceries", "የምግብ ሸቀጦች", 0, False, False, False, False),
    ("RETAIL_GOODS", "Retail goods", "የችርቻሮ ዕቃዎች", 0, False, False, False, False),
    ("SMALL_ELECTRONICS", "Small electronics", "ትናንሽ ኤሌክትሮኒክስ", 0, False, False, False, False),
    ("BUSINESS_STOCK", "Business stock", "የንግድ ሸቀጥ", 0, False, False, False, False),
    ("HOUSEHOLD_ITEMS", "Household items", "የቤት ዕቃዎች", 0, False, True, False, False),
    ("FURNITURE", "Furniture", "ፈርኒቸር", 500, True, True, True, False),
    ("LARGE_APPLIANCE", "Large appliance", "ትላልቅ የቤት መገልገያዎች", 500, True, True, True, False),
    (
        "CONSTRUCTION_MATERIALS",
        "Construction materials",
        "የግንባታ ዕቃዎች",
        1000,
        False,
        False,
        False,
        False,
    ),
    ("GENERAL", "Other goods", "ሌሎች ዕቃዎች", 0, False, False, False, False),
    ("HAZARDOUS", "Hazardous goods", "አደገኛ ዕቃዎች", 0, False, False, False, True),
    ("WEAPONS", "Weapons", "የጦር መሣሪያዎች", 0, False, False, False, True),
    ("LIVE_ANIMALS", "Live animals", "ሕያው እንስሳት", 0, False, False, False, True),
    ("ILLEGAL_GOODS", "Illegal goods", "ሕገ-ወጥ ዕቃዎች", 0, False, False, False, True),
)

# code, name_en, name_am (draft), default cargo categories, size presets, offers_helpers,
# has_loading_step (CR-001 §4; helpers per FR-CUS-08)
SERVICE_TYPES = (
    ("EXPRESS", "Express delivery", "ፈጣን መላኪያ",
     ["DOCUMENTS", "SMALL_PARCEL"], ["ENVELOPE", "SMALL_BOX", "MEDIUM_BOX"], False, False),
    ("SHOPPING", "Shopping delivery", "የገበያ ዕቃ መላኪያ",
     ["GROCERIES", "RETAIL_GOODS"], ["SMALL_BOX", "MEDIUM_BOX", "LARGE_BOX"], False, False),
    ("SHOP_TO_CUSTOMER", "Shop to customer", "ከሱቅ ወደ ደንበኛ",
     ["RETAIL_GOODS", "SMALL_ELECTRONICS"], ["SMALL_BOX", "MEDIUM_BOX", "LARGE_BOX"], False, True),
    ("FURNITURE", "Furniture delivery", "ፈርኒቸር ማጓጓዣ", ["FURNITURE"], [], True, True),
    ("APPLIANCE", "Appliance delivery", "የቤት መገልገያ ዕቃ ማጓጓዣ",
     ["LARGE_APPLIANCE", "SMALL_ELECTRONICS"], ["MEDIUM_BOX", "LARGE_BOX"], True, True),
    ("HOUSEHOLD_ITEMS", "Household items", "የቤት ዕቃዎች",
     ["HOUSEHOLD_ITEMS", "FURNITURE"], ["MEDIUM_BOX", "LARGE_BOX"], True, True),
    ("BUSINESS", "Business to business", "ከንግድ ወደ ንግድ",
     ["BUSINESS_STOCK"], ["SMALL_BOX", "MEDIUM_BOX", "LARGE_BOX"], False, True),
    ("GENERAL", "Other goods", "ሌሎች ዕቃዎች",
     ["GENERAL"], ["ENVELOPE", "SMALL_BOX", "MEDIUM_BOX", "LARGE_BOX"], False, True),
)  # fmt: skip

CAR_DOCS = ["LIBRE", "INSURANCE", "INSPECTION"]
CAR_PHOTOS = ["FRONT", "BACK", "LEFT", "RIGHT", "TRUNK", "INTERIOR_SEATS_FOLDED"]
CARGO_PHOTOS = ["FRONT", "BACK", "LEFT", "RIGHT", "CARGO_AREA"]

# DOC-09 §12 table and DOC-15 §2. code, class, cargo space, name_en, name_am (draft), max kg,
# m³, L, W, H cm, load height, pieces, single item kg, weather protected, helpers, documents,
# photos, active in Addis Ababa (production, other environments)
VEHICLES = (
    ("MOTORCYCLE", "TWO_WHEELER", "CARRIER_BOX", "Motorcycle courier", "ሞተር ሳይክል",
     15, "0.08", 50, 40, 40, None, 3, 10, True, 0,
     ["LIBRE", "INSURANCE"], ["FRONT", "BACK", "CARRIER_BOX"], (False, True)),
    ("SEDAN", "PASSENGER_CAR", "TRUNK_AND_SEAT", "Car (sedan/hatchback)", "መኪና (ሴዳን)",
     150, "0.45", 100, 80, 45, None, 10, 40, True, 0, CAR_DOCS, CAR_PHOTOS, (False, True)),
    ("SUV_WAGON", "SUV_WAGON", "ENCLOSED_CABIN", "SUV / station wagon", "ኤስዩቪ / ስቴሽን ዋገን",
     250, "1.2", 160, 100, 80, None, 20, 70, True, 2, CAR_DOCS, CAR_PHOTOS, (False, True)),
    ("CARGO_THREE_WHEELER", "THREE_WHEELER", "OPEN_OR_CLOSED", "Cargo three-wheeler",
     "የጭነት ባጃጅ", 500, "2.0", 180, 130, 120, 120, 40, 150, False, 2,
     CAR_DOCS, CARGO_PHOTOS, (True, True)),
    ("PICKUP", "PICKUP", "OPEN_BED", "Pickup", "ፒክአፕ",
     1000, "3.5", 190, 150, 150, 180, 60, 300, False, 4, CAR_DOCS, CARGO_PHOTOS, (True, True)),
    ("TRUCK_SMALL", "TRUCK_SMALL", "OPEN_OR_CLOSED", "Small truck (about 3.5 t)",
     "አነስተኛ የጭነት መኪና", 3500, "12", 400, 200, 200, None, None, None, False, 4,
     CAR_DOCS, CARGO_PHOTOS, (False, False)),
    ("TRUCK_MEDIUM", "TRUCK_MEDIUM", "OPEN_OR_CLOSED", "Medium truck (about 7 t)",
     "መካከለኛ የጭነት መኪና", 7000, "25", 550, 230, 230, None, None, None, False, 6,
     CAR_DOCS, CARGO_PHOTOS, (False, False)),
)  # fmt: skip

# Default fit matrix (DOC-15 §6.1): cargo category -> vehicle categories that may carry it.
# Pairs not listed are stored as not allowed; prohibited categories are never allowed.
_ALL = {v[0] for v in VEHICLES}
_SMALL = ["DOCUMENTS", "SMALL_PARCEL", "GROCERIES", "RETAIL_GOODS", "SMALL_ELECTRONICS"]
FIT = {
    **dict.fromkeys(_SMALL, _ALL),
    **dict.fromkeys(["BUSINESS_STOCK", "GENERAL", "HOUSEHOLD_ITEMS"], _ALL - {"MOTORCYCLE"}),
    **dict.fromkeys(["LARGE_APPLIANCE", "FURNITURE"], _ALL - {"MOTORCYCLE", "SEDAN"}),
    "CONSTRUCTION_MATERIALS": _ALL - {"MOTORCYCLE", "SEDAN", "SUV_WAGON"},
}


def _now_columns() -> list[sa.Column]:  # type: ignore[type-arg]
    return [
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        )
    ]


def _create_tables() -> None:
    op.create_table(
        "service_areas",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("city_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column(
            "boundary",
            Geography(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=False),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        *_now_columns(),
        sa.ForeignKeyConstraint(
            ["city_id"], ["cities.id"], name=op.f("fk_service_areas_city_id_cities")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_service_areas")),
    )
    op.create_index(
        "ix_service_areas_boundary", "service_areas", ["boundary"], postgresql_using="gist"
    )
    op.create_table(
        "cargo_categories",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name_en", sa.Text(), nullable=False),
        sa.Column("name_am", sa.Text(), nullable=False),
        sa.Column("description_en", sa.Text(), nullable=True),
        sa.Column("description_am", sa.Text(), nullable=True),
        sa.Column("surcharge_bps", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "suggests_helpers", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "requires_dimensions", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("requires_photo", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_prohibited", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.CheckConstraint(
            "surcharge_bps BETWEEN 0 AND 10000", name=op.f("ck_cargo_categories_surcharge_bps")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cargo_categories")),
        sa.UniqueConstraint("code", name=op.f("uq_cargo_categories_code")),
    )
    op.create_table(
        "service_types",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name_en", sa.Text(), nullable=False),
        sa.Column("name_am", sa.Text(), nullable=False),
        sa.Column("description_en", sa.Text(), nullable=True),
        sa.Column("description_am", sa.Text(), nullable=True),
        sa.Column("icon_file_id", sa.UUID(), nullable=True),
        sa.Column(
            "default_cargo_category_codes",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "size_presets",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("offers_helpers", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("has_loading_step", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "stuck_alert_minutes",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.ForeignKeyConstraint(
            ["icon_file_id"], ["files.id"], name=op.f("fk_service_types_icon_file_id_files")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_service_types")),
        sa.UniqueConstraint("code", name=op.f("uq_service_types_code")),
    )
    op.create_table(
        "city_service_types",
        sa.Column("city_id", sa.UUID(), nullable=False),
        sa.Column("service_type_id", sa.UUID(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.ForeignKeyConstraint(
            ["city_id"], ["cities.id"], name=op.f("fk_city_service_types_city_id_cities")
        ),
        sa.ForeignKeyConstraint(
            ["service_type_id"],
            ["service_types.id"],
            name=op.f("fk_city_service_types_service_type_id_service_types"),
        ),
        sa.PrimaryKeyConstraint("city_id", "service_type_id", name=op.f("pk_city_service_types")),
    )
    op.create_table(
        "vehicle_categories",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("vehicle_class", sa.Text(), nullable=False),
        sa.Column("cargo_space_type", sa.Text(), nullable=False),
        sa.Column("name_en", sa.Text(), nullable=False),
        sa.Column("name_am", sa.Text(), nullable=False),
        sa.Column("description_en", sa.Text(), nullable=True),
        sa.Column("description_am", sa.Text(), nullable=True),
        sa.Column("icon_file_id", sa.UUID(), nullable=True),
        sa.Column("max_weight_kg", sa.Integer(), nullable=False),
        sa.Column("max_volume_m3", sa.Numeric(6, 2), nullable=False),
        sa.Column("max_length_cm", sa.Integer(), nullable=False),
        sa.Column("max_width_cm", sa.Integer(), nullable=False),
        sa.Column("max_height_cm", sa.Integer(), nullable=False),
        sa.Column("max_load_height_cm", sa.Integer(), nullable=True),
        sa.Column("max_pieces", sa.Integer(), nullable=True),
        sa.Column("max_single_item_weight_kg", sa.Integer(), nullable=True),
        sa.Column(
            "is_weather_protected", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("max_helpers", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "required_documents",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "required_photos",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "required_licence_classes",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.CheckConstraint(
            "vehicle_class IN ('TWO_WHEELER','PASSENGER_CAR','SUV_WAGON','THREE_WHEELER',"
            "'PICKUP','TRUCK_SMALL','TRUCK_MEDIUM','TRUCK_LARGE')",
            name=op.f("ck_vehicle_categories_vehicle_class"),
        ),
        sa.CheckConstraint(
            "cargo_space_type IN ('CARRIER_BOX','TRUNK_AND_SEAT','ENCLOSED_CABIN','OPEN_BED',"
            "'CLOSED_BOX','OPEN_OR_CLOSED')",
            name=op.f("ck_vehicle_categories_cargo_space_type"),
        ),
        sa.CheckConstraint("max_weight_kg > 0", name=op.f("ck_vehicle_categories_max_weight_kg")),
        sa.CheckConstraint("max_volume_m3 > 0", name=op.f("ck_vehicle_categories_max_volume_m3")),
        sa.CheckConstraint("max_pieces > 0", name=op.f("ck_vehicle_categories_max_pieces")),
        sa.CheckConstraint(
            "max_single_item_weight_kg > 0",
            name=op.f("ck_vehicle_categories_max_single_item_weight_kg"),
        ),
        sa.ForeignKeyConstraint(
            ["icon_file_id"], ["files.id"], name=op.f("fk_vehicle_categories_icon_file_id_files")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vehicle_categories")),
        sa.UniqueConstraint("code", name=op.f("uq_vehicle_categories_code")),
    )
    op.create_table(
        "city_vehicle_categories",
        sa.Column("city_id", sa.UUID(), nullable=False),
        sa.Column("vehicle_category_id", sa.UUID(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        *_now_columns(),
        sa.ForeignKeyConstraint(
            ["city_id"], ["cities.id"], name=op.f("fk_city_vehicle_categories_city_id_cities")
        ),
        sa.ForeignKeyConstraint(
            ["vehicle_category_id"],
            ["vehicle_categories.id"],
            name=op.f("fk_city_vehicle_categories_vehicle_category_id_vehicle_categories"),
        ),
        sa.PrimaryKeyConstraint(
            "city_id", "vehicle_category_id", name=op.f("pk_city_vehicle_categories")
        ),
    )
    op.create_table(
        "vehicle_category_cargo_rules",
        sa.Column("vehicle_category_id", sa.UUID(), nullable=False),
        sa.Column("cargo_category_id", sa.UUID(), nullable=False),
        sa.Column("is_allowed", sa.Boolean(), nullable=False),
        *_now_columns(),
        sa.ForeignKeyConstraint(
            ["cargo_category_id"],
            ["cargo_categories.id"],
            name=op.f("fk_vehicle_category_cargo_rules_cargo_category_id_cargo_categories"),
        ),
        sa.ForeignKeyConstraint(
            ["vehicle_category_id"],
            ["vehicle_categories.id"],
            name=op.f("fk_vehicle_category_cargo_rules_vehicle_category_id_vehicle_categories"),
        ),
        sa.PrimaryKeyConstraint(
            "vehicle_category_id", "cargo_category_id", name=op.f("pk_vehicle_category_cargo_rules")
        ),
    )


def _seed(production: bool) -> None:
    bind = op.get_bind()
    cargo_ids: dict[str, str] = {}
    for order, (code, en, am, bps, helpers, dims, photo, prohibited) in enumerate(CARGO):
        cargo_ids[code] = str(uuid7())
        bind.execute(
            sa.text(
                "INSERT INTO cargo_categories (id, code, name_en, name_am, surcharge_bps, "
                "suggests_helpers, requires_dimensions, requires_photo, is_prohibited, sort_order) "
                "VALUES (:id, :code, :en, :am, :bps, :helpers, :dims, :photo, :prohibited, :order)"
            ),
            {
                "id": cargo_ids[code], "code": code, "en": en, "am": am, "bps": bps,
                "helpers": helpers, "dims": dims, "photo": photo, "prohibited": prohibited,
                "order": order * 10,
            },
        )  # fmt: skip

    for order, (code, en, am, cargo, presets, helpers, loading) in enumerate(SERVICE_TYPES):
        service_id = str(uuid7())
        bind.execute(
            sa.text(
                "INSERT INTO service_types (id, code, name_en, name_am, "
                "default_cargo_category_codes, size_presets, offers_helpers, has_loading_step, "
                "sort_order) VALUES (:id, :code, :en, :am, :cargo, :presets, :helpers, :loading, "
                ":order)"
            ),
            {
                "id": service_id, "code": code, "en": en, "am": am, "cargo": cargo,
                "presets": presets, "helpers": helpers, "loading": loading, "order": order * 10,
            },
        )  # fmt: skip
        bind.execute(
            sa.text("INSERT INTO city_service_types (city_id, service_type_id) VALUES (:c, :s)"),
            {"c": ADDIS_ABABA, "s": service_id},
        )

    for order, row in enumerate(VEHICLES):
        (code, cls, space, en, am, kg, m3, length, width, height, load_h, pieces, item_kg,
         dry, helpers, docs, photos, active) = row  # fmt: skip
        vehicle_id = str(uuid7())
        bind.execute(
            sa.text(
                "INSERT INTO vehicle_categories (id, code, vehicle_class, cargo_space_type, "
                "name_en, name_am, max_weight_kg, max_volume_m3, max_length_cm, max_width_cm, "
                "max_height_cm, max_load_height_cm, max_pieces, max_single_item_weight_kg, "
                "is_weather_protected, max_helpers, required_documents, required_photos, "
                "sort_order) VALUES (:id, :code, :cls, :space, :en, :am, :kg, "
                "CAST(:m3 AS numeric), :length, :width, :height, :load_h, :pieces, :item_kg, "
                ":dry, :helpers, :docs, :photos, :order)"
            ),
            {
                "id": vehicle_id, "code": code, "cls": cls, "space": space, "en": en, "am": am,
                "kg": kg, "m3": m3, "length": length, "width": width, "height": height,
                "load_h": load_h, "pieces": pieces, "item_kg": item_kg, "dry": dry,
                "helpers": helpers, "docs": docs, "photos": photos, "order": order * 10,
            },
        )  # fmt: skip
        bind.execute(
            sa.text(
                "INSERT INTO city_vehicle_categories (city_id, vehicle_category_id, is_active) "
                "VALUES (:c, :v, :active)"
            ),
            {"c": ADDIS_ABABA, "v": vehicle_id, "active": active[0] if production else active[1]},
        )
        for cargo_code, _en, _am, *_rest, prohibited in CARGO:
            allowed = not prohibited and code in FIT.get(cargo_code, set())
            bind.execute(
                sa.text(
                    "INSERT INTO vehicle_category_cargo_rules "
                    "(vehicle_category_id, cargo_category_id, is_allowed) VALUES (:v, :c, :a)"
                ),
                {"v": vehicle_id, "c": cargo_ids[cargo_code], "a": allowed},
            )

    if not production:
        bind.execute(
            sa.text(
                "INSERT INTO service_areas (id, city_id, name, boundary) VALUES "
                "(:id, :city, :name, ST_GeogFromText(:wkt))"
            ),
            {
                "id": str(uuid7()),
                "city": ADDIS_ABABA,
                "name": "Addis Ababa (approximate, development only)",
                "wkt": f"SRID=4326;{DEV_ADDIS_BOUNDARY}",
            },
        )


def upgrade() -> None:
    _create_tables()
    _seed(production=get_settings().is_production)


def downgrade() -> None:
    for table in (
        "vehicle_category_cargo_rules",
        "city_vehicle_categories",
        "vehicle_categories",
        "city_service_types",
        "service_types",
        "cargo_categories",
    ):
        op.drop_table(table)
    op.drop_index("ix_service_areas_boundary", table_name="service_areas")
    op.drop_table("service_areas")
