/**
 * Admin API response and request shapes, generated from the backend's OpenAPI schema
 * (scratch script gen_types.py). Regenerate rather than edit by hand.
 */

export type AuditRow = {
  id: number;
  occurred_at: string;
  actor_type: string;
  actor_id: string | null;
  action: string;
  entity_type: string;
  entity_id: string;
  before_state: Record<string, unknown> | null;
  after_state: Record<string, unknown> | null;
  reason: string | null;
  ip_address: string | null;
  request_id: string | null;
  row_hash: string;
};

export type AuditLogsOut = {
  items: AuditRow[];
  next_before_id: number | null;
};

export type CustomerRow = {
  user_id: string;
  full_name: string | null;
  phone_e164: string;
  email: string | null;
  language_code: string;
  customer_type: string;
  status: string;
  suspended_reason: string | null;
  account_status: string;
  rating_avg: number | null;
  rating_count: number;
  completed_trips: number;
  last_login_at: string | null;
  created_at: string;
};

export type CustomersOut = {
  items: CustomerRow[];
  total: number;
};

export type MoneyOut = {
  amount: number;
  currency?: string;
};

export type PersonOut = {
  id: string;
  full_name: string | null;
  phone: string;
};

export type AdminTripRowOut = {
  id: string;
  reference: string;
  status: string;
  city_id: string;
  service_type: string;
  vehicle_category: string;
  customer: PersonOut;
  driver: PersonOut | null;
  payment_method: string;
  payment_status: string;
  total: MoneyOut;
  customer_order_reference: string | null;
  requested_at: string;
  updated_at: string;
};

export type AdminTripsOut = {
  items: AdminTripRowOut[];
  total: number;
};

export type PaymentRow = {
  id: string;
  purpose: string;
  trip_id: string | null;
  payer_user_id: string;
  method: string;
  amount_santim: number;
  status: string;
  failure_code: string | null;
  succeeded_at: string | null;
  created_at: string;
};

export type RatingRow = {
  id: string;
  trip_id: string;
  rater_role: string;
  rater_id: string;
  ratee_id: string;
  stars: number;
  tags: string[];
  comment: string | null;
  is_hidden: boolean;
  created_at: string;
};

export type TicketRow = {
  id: string;
  reference: string;
  trip_id: string | null;
  requester_id: string;
  requester_role: string;
  ticket_type: string;
  category: string;
  priority: string;
  status: string;
  subject: string;
  created_at: string;
};

export type CustomerDetailOut = {
  customer: CustomerRow;
  balance_owed: MoneyOut;
  trips: AdminTripsOut;
  payments: PaymentRow[];
  ratings_given: RatingRow[];
  ratings_received: RatingRow[];
  tickets: TicketRow[];
};

export type AlertOut = {
  kind: "SOS" | "STUCK_TRIP" | "GPS_LOST" | "PAYMENT_FAILED" | "DOCUMENT_EXPIRING";
  severity: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
  at: string;
  message: string;
  trip_id?: string | null;
  driver_id?: string | null;
  ticket_id?: string | null;
  payment_id?: string | null;
};

export type AlertsOut = {
  items: AlertOut[];
  counts: Record<string, number>;
  at: string;
};

export type PeriodOut = {
  name: string;
  start: string;
  end: string;
};

export type CountsOut = {
  total: number;
  by_status: Record<string, number>;
};

export type TripFiguresOut = {
  active: number;
  active_by_status: Record<string, number>;
  completed: number;
  cancelled_by: Record<string, number>;
  no_driver_found: number;
  match_rate: number | null;
  median_time_to_match_s: number | null;
  digital_share: number | null;
};

export type DayOut = {
  date: string;
  completed: number;
  cancelled: number;
  no_driver_found: number;
  gmv: MoneyOut;
};

export type DashboardOut = {
  period: PeriodOut;
  customers: CountsOut;
  drivers: CountsOut;
  online_drivers: number;
  trips: TripFiguresOut;
  gmv: MoneyOut;
  commission: MoneyOut;
  average_driver_rating: number | null;
  open_tickets_by_priority: Record<string, number>;
  days: DayOut[];
};

export type LiveDriverOut = {
  driver_id: string;
  full_name: string | null;
  phone: string;
  city_id: string;
  state: "IDLE" | "OFFERED" | "ON_TRIP";
  current_trip_id: string | null;
  plate: string | null;
  lat: number | null;
  lng: number | null;
  heading_deg: number | null;
  recorded_at: string | null;
  stale: boolean;
};

export type LiveDriversOut = {
  items: LiveDriverOut[];
  at: string;
};

export type TimelineOut = {
  status: string;
  at: string;
};

export type PlaceOut = {
  lat: number;
  lng: number;
  address_text: string;
  landmark_note?: string | null;
};

export type RefOut = {
  code: string;
  name_en: string;
  name_am: string;
};

export type ItemOut = {
  line_no: number;
  category: RefOut;
  description: string;
  quantity: number;
  weight_per_piece_g: number;
  size_preset: string | null;
  dimensions_cm: number[] | null;
  handling: string[];
};

export type CargoOut = {
  description: string | null;
  total_weight_g: number;
  total_pieces: number;
  declared_value: MoneyOut | null;
  items: ItemOut[];
  photo_count: number;
};

export type DriverOut = {
  id: string;
  first_name: string;
  rating: number | null;
  phone: string;
};

export type TripVehicleOut = {
  make: string;
  model: string;
  colour: string;
  plate: string;
};

export type ReceiverOut = {
  name: string;
  phone: string;
};

export type PaymentOut = {
  method: string;
  status: string;
  quoted_total: MoneyOut;
  final_total: MoneyOut | null;
  previous_balance?: MoneyOut | null;
  cancellation_fee?: MoneyOut | null;
};

export type CancellationOut = {
  allowed: boolean;
  fee: MoneyOut;
};

export type ProofOut = {
  delivered_at: string;
  method: string;
  receiver_name: string | null;
  has_signature: boolean;
  distance_to_dropoff_m: number | null;
};

export type RatingOut = {
  stars: number;
  tags: string[];
  comment: string | null;
};

export type TripPhotoOut = {
  stage: string;
  url: string;
  expires_at: string;
};

export type TripOut = {
  id: string;
  reference: string;
  status: string;
  status_timeline: TimelineOut[];
  pickup: PlaceOut;
  dropoff: PlaceOut;
  service_type: RefOut;
  vehicle_category: RefOut;
  customer_order_reference: string | null;
  cargo: CargoOut;
  helpers_count: number;
  floors: Record<string, number>;
  driver: DriverOut | null;
  vehicle: TripVehicleOut | null;
  receiver: ReceiverOut;
  delivery_code: string | null;
  payment: PaymentOut;
  cancellation: CancellationOut;
  allowed_actions: string[];
  proof_of_delivery?: ProofOut | null;
  my_rating?: RatingOut | null;
  photos?: TripPhotoOut[];
  created_at: string;
};

export type AdminTimelineOut = {
  from_status: string | null;
  to_status: string;
  actor_type: string;
  actor_id: string | null;
  reason_code: string | null;
  note: string | null;
  lat: number | null;
  lng: number | null;
  client_time: string | null;
  at: string;
};

export type AdminProofOut = {
  proof_type: string;
  method: string;
  receiver_name: string | null;
  has_signature: boolean;
  distance_to_stop_m: number | null;
  override_by: string | null;
  override_reason: string | null;
  at: string;
};

export type AdminPhotoOut = {
  stage: string;
  url: string;
  expires_at: string;
  uploaded_by: string;
  at: string;
};

export type AdminMoneyOut = {
  quoted_total: MoneyOut;
  waiting_fee: MoneyOut;
  adjustment: MoneyOut;
  discount: MoneyOut;
  cancellation_fee: MoneyOut;
  prior_balance: MoneyOut;
  final_fare: MoneyOut | null;
  final_total: MoneyOut | null;
  commission: MoneyOut | null;
  driver_earning: MoneyOut | null;
};

export type PostingLineOut = {
  account_type: string;
  owner_user_id: string | null;
  amount: number;
};

export type PostingOut = {
  transaction_id: string;
  tx_type: string;
  description: string;
  at: string;
  lines: PostingLineOut[];
};

export type OfferRow = {
  id: string;
  driver_id: string;
  round: number;
  rank_in_round: number;
  score: number;
  pickup_distance_m: number;
  pickup_eta_s: number | null;
  driver_earning_santim: number;
  is_category_upgrade: boolean;
  status: string;
  decline_reason: string | null;
  sent_at: string;
  responded_at: string | null;
};

export type AdminTripDetailOut = {
  trip: TripOut;
  city_id: string;
  customer: PersonOut;
  driver: PersonOut | null;
  vehicle_id: string | null;
  cancelled_by: string | null;
  cancel_reason_code: string | null;
  cancel_reason_note: string | null;
  fit_override_by: string | null;
  fit_override_reason: string | null;
  timeline: AdminTimelineOut[];
  proofs: AdminProofOut[];
  photos: AdminPhotoOut[];
  money: AdminMoneyOut;
  postings: PostingOut[];
  offers: OfferRow[];
  payments: PaymentRow[];
  tickets: TicketRow[];
};

export type FeeIn = {
  amount: number;
  currency?: "ETB";
};

export type CancellationOptionsOut = {
  allowed: boolean;
  max_fee: FeeIn;
  on_behalf_of: string[];
};

export type TrackPointOut = {
  lat: number;
  lng: number;
  recorded_at: string;
  speed_mps: number | null;
  accuracy_m: number | null;
  is_mock: boolean;
};

export type TripTrackOut = {
  trip_id: string;
  points: TrackPointOut[];
  sampled: boolean;
};

export type CustomerStatusIn = {
  reason: string;
};

export type AssignIn = {
  driver_id: string;
  reason: string;
  override_fit?: ("WEIGHT_EXCEEDED" | "ITEM_TOO_HEAVY" | "ITEM_TOO_LARGE" | "VOLUME_EXCEEDED" | "TOO_MANY_PIECES" | "HANDLING_NOT_SUPPORTED")[];
};

export type PodOverrideIn = {
  receiver_name: string;
  reason: string;
};

export type AdminCancelIn = {
  on_behalf_of: "CUSTOMER" | "DRIVER" | "PLATFORM";
  reason_code: string;
  note: string;
  fee: FeeIn;
};
