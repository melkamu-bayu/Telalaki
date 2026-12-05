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
