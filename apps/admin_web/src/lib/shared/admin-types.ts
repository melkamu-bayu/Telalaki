/** Admin API response shapes used by the review and settings screens (API-230…244, 292…299). */

export type SignedLink = { url: string; expires_at: string };

export type DriverRow = {
  id: string;
  full_name: string | null;
  phone_masked: string;
  city_id: string;
  status: string;
  is_online: boolean;
  submitted_at: string | null;
  sla_due_at: string | null;
  suspended_until: string | null;
  created_at: string;
};

export type Page<T> = { items: T[]; total: number };

export type ReviewDocument = {
  id: string;
  doc_type: string;
  status: string;
  document_number: string | null;
  issued_on: string | null;
  expires_on: string | null;
  rejection_code: string | null;
  rejection_note: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  created_at: string;
  files: Record<string, SignedLink | null>;
};

export type AdminVehicle = {
  id: string;
  driver_id: string;
  category_code: string;
  make: string;
  model: string;
  year: number | null;
  colour: string;
  plate_region: string;
  plate_code: string;
  plate_number: string;
  owner_is_driver: boolean;
  owner_name: string;
  capacity_kg: number;
  cargo_length_cm: number;
  cargo_width_cm: number;
  cargo_height_cm: number;
  has_weather_cover: boolean;
  status: string;
  status_reason: string | null;
  reason_code: string | null;
  reason_note: string | null;
  approved_at: string | null;
  created_at: string;
  next_expiry: string | null;
  required_documents: string[];
  required_photos: string[];
};

export type AdminVehicleDetail = AdminVehicle & {
  review_documents: ReviewDocument[];
  review_photos: { angle: string; file: SignedLink | null }[];
};

export type ChecklistItem = {
  key: string;
  required: boolean;
  status: string;
  rejection_code: string | null;
  rejection_note: string | null;
  expires_on: string | null;
};

export type HistoryEntry = {
  from_status: string | null;
  to_status: string;
  reason: string | null;
  actor_type: string;
  actor_id: string | null;
  created_at: string;
};

export type DriverDetail = DriverRow & {
  date_of_birth: string;
  gender: string | null;
  emergency_contact_name: string | null;
  emergency_contact_phone_masked: string | null;
  licence_number: string | null;
  licence_class: string | null;
  licence_expiry: string | null;
  reason_code: string | null;
  reason_note: string | null;
  approved_at: string | null;
  active_vehicle_id: string | null;
  selfie: SignedLink | null;
  restricted_hidden: boolean;
  documents: ReviewDocument[];
  vehicles: AdminVehicleDetail[];
  checklist: ChecklistItem[];
  can_approve: boolean;
  history: HistoryEntry[];
};

export type VehicleCategory = {
  id: string;
  code: string;
  vehicle_class: string;
  cargo_space_type: string;
  name_en: string;
  name_am: string;
  description_en: string | null;
  description_am: string | null;
  max_weight_kg: number;
  max_volume_m3: string | number;
  max_length_cm: number;
  max_width_cm: number;
  max_height_cm: number;
  max_load_height_cm: number | null;
  max_pieces: number | null;
  max_single_item_weight_kg: number | null;
  is_weather_protected: boolean;
  max_helpers: number;
  required_documents: string[];
  required_photos: string[];
  required_licence_classes: string[];
  sort_order: number;
  is_active: boolean;
  cities: Record<string, boolean>;
};

export type CargoCategory = {
  id: string;
  code: string;
  name_en: string;
  name_am: string;
  description_en: string | null;
  description_am: string | null;
  surcharge_bps: number;
  suggests_helpers: boolean;
  requires_dimensions: boolean;
  requires_photo: boolean;
  is_prohibited: boolean;
  sort_order: number;
  is_active: boolean;
};

export type ServiceType = {
  id: string;
  code: string;
  name_en: string;
  name_am: string;
  description_en: string | null;
  description_am: string | null;
  default_cargo_category_codes: string[];
  size_presets: string[];
  offers_helpers: boolean;
  has_loading_step: boolean;
  stuck_alert_minutes: Record<string, number>;
  sort_order: number;
  is_active: boolean;
  cities: Record<string, boolean>;
};

export type FitMatrix = {
  vehicle_categories: string[];
  cargo_categories: string[];
  allowed: Record<string, string[]>;
};

/** DOC-15 §4 rejection reason codes. */
export const REASON_CODES = [
  "BLURRY_IMAGE",
  "EXPIRED",
  "MISMATCH",
  "INVALID_CATEGORY",
  "SUSPECTED_FRAUD",
  "OTHER",
] as const;

// ------------------------------------------------------------------ pricing (API-260…269)
export type HandlingFlag = "FRAGILE" | "KEEP_UPRIGHT" | "KEEP_DRY" | "TWO_PERSON_LIFT";
export const HANDLING_FLAGS: readonly HandlingFlag[] = ["FRAGILE", "KEEP_UPRIGHT", "KEEP_DRY", "TWO_PERSON_LIFT"];

export type PriceRule = {
  vehicle_category: string;
  base_fare_santim: number;
  included_km: string;
  per_km_santim: number;
  per_minute_santim: number;
  minimum_fare_santim: number;
  included_weight_kg: number;
  per_extra_kg_santim: number;
  oversize_threshold_cm: number | null;
  oversize_item_fee_santim: number;
  handling_fees: Partial<Record<HandlingFlag, number>>;
  waiting_per_minute_santim: number;
  helper_fee_santim: number;
  floor_fee_santim: number;
  night_surcharge_bps: number;
  night_start: string | null;
  night_end: string | null;
  rounding_santim: number;
};

export type ServiceAdjustment = {
  service_type: string;
  adjustment_bps: number;
  free_wait_pickup_min: number;
  free_wait_dropoff_min: number;
};

export type FeeItem = {
  code: string;
  label_en: string;
  label_am: string;
  amount_santim: number;
  vehicle_categories: string[] | null;
  service_types: string[] | null;
  commission_applicable: boolean;
  is_active: boolean;
};

export type RuleSetSummary = {
  id: string;
  city_id: string;
  version: number;
  status: "DRAFT" | "SCHEDULED" | "ACTIVE" | "RETIRED";
  is_placeholder: boolean;
  effective_from: string | null;
  effective_to: string | null;
  notes: string | null;
  created_by: string | null;
  approved_by: string | null;
  published_by: string | null;
  published_at: string | null;
  created_at: string;
};

export type RuleSet = RuleSetSummary & {
  editors: string[];
  approval_reason: string | null;
  lock_version: number;
  rules: PriceRule[];
  adjustments: ServiceAdjustment[];
  fee_items: FeeItem[];
  can_publish: boolean;
};

export type CommissionRule = {
  id: string;
  city_id: string;
  vehicle_category: string | null;
  commission_bps: number;
  service_fee_santim: number;
  effective_from: string;
  effective_to: string | null;
  created_by: string | null;
};

export type QuoteOption = {
  vehicle_category: { id: string; code: string; name_en: string; name_am: string };
  suitable: boolean;
  recommended: boolean;
  breakdown: { code: string; label: string; amount: { amount: number; currency: string } }[] | null;
  total: { amount: number; currency: string } | null;
  unsuitable_reasons: string[] | null;
};

export type Simulation = {
  route: { distance_m: number; duration_s: number; polyline: string | null; distance_source: string };
  active: QuoteOption[] | null;
  active_version: number | null;
  draft: QuoteOption[] | null;
  draft_version: number | null;
};

/** Santim to "1,234.50" (ETB). */
export function etb(santim: number): string {
  return (santim / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
