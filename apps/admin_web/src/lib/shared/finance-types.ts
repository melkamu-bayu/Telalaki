/**
 * Admin API response and request shapes, generated from the backend's OpenAPI schema
 * (scratch script gen_types.py). Regenerate rather than edit by hand.
 */

export type AdjustmentOut = {
  id: string;
  account_type: string;
  user_id: string;
  amount: number;
  reason: string;
  trip_id: string | null;
  ticket_id: string | null;
  status: string;
  requested_by: string;
  decided_by: string | null;
  decided_at: string | null;
  decision_note: string | null;
  transaction_id: string | null;
  created_at: string;
};

export type AdjustmentsOut = {
  items: AdjustmentOut[];
  total: number;
};

export type MoneyOut = {
  amount: number;
  currency?: string;
};

export type BatchOut = {
  id: string;
  period_start: string;
  period_end: string;
  status: string;
  total: MoneyOut;
  payout_count: number;
  created_by: string | null;
  approved_by: string | null;
  approved_at: string | null;
  executed_by: string | null;
  executed_at: string | null;
  execution_method: string | null;
  created_at: string;
};

export type BatchesOut = {
  items: BatchOut[];
  total: number;
};

export type PayoutMethodOut = {
  id: string;
  method_type: string;
  bank_code: string | null;
  account_name: string;
  account_last4: string;
  is_default: boolean;
  usable_from: string;
  created_at: string;
};

export type AdminPayoutOut = {
  id: string;
  amount: MoneyOut;
  status: string;
  requested_by: string;
  method: PayoutMethodOut;
  batch_id: string | null;
  provider_reference: string | null;
  failure_reason: string | null;
  processed_at: string | null;
  created_at: string;
  driver_id: string;
  driver_name: string | null;
};

export type BatchDetailOut = {
  id: string;
  period_start: string;
  period_end: string;
  status: string;
  total: MoneyOut;
  payout_count: number;
  created_by: string | null;
  approved_by: string | null;
  approved_at: string | null;
  executed_by: string | null;
  executed_at: string | null;
  execution_method: string | null;
  created_at: string;
  payouts: AdminPayoutOut[];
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

export type PaymentsOut = {
  items: PaymentRow[];
  total: number;
};

export type CashRowOut = {
  driver_id: string;
  full_name: string | null;
  phone: string;
  wallet_account_id: string | null;
  cash_trips: number;
  cash_collected: MoneyOut;
  commission_on_cash_trips: MoneyOut;
  digital_earnings: MoneyOut;
  cancellation_fees: MoneyOut;
  top_ups: MoneyOut;
  payouts: MoneyOut;
  adjustments: MoneyOut;
  balance: MoneyOut;
  wallet_state: string;
  last_settlement_at: string | null;
};

export type CashReconciliationOut = {
  start: string;
  end: string;
  items: CashRowOut[];
  total: number;
};

export type AdminMessageOut = {
  id: string;
  author_type: string;
  author_id: string | null;
  body: string;
  is_internal: boolean;
  attachment_file_ids: string[];
  created_at: string;
};

export type IncidentOut = {
  id: string;
  ticket_id: string;
  trip_id: string;
  incident_type: string;
  severity: string;
  reported_by: string;
  occurred_at: string | null;
  description: string;
  evidence_file_ids: string[];
  investigation_notes: string | null;
  outcome: string | null;
  compensation_santim: number | null;
  driver_action: string | null;
  closed_at: string | null;
  created_at: string;
};

export type AdminTicketOut = {
  id: string;
  reference: string;
  requester_id: string;
  requester_role: string;
  requester_name: string | null;
  requester_phone: string;
  trip_id: string | null;
  trip_reference: string | null;
  ticket_type: string;
  category: string;
  priority: string;
  status: string;
  subject: string;
  assignee_id: string | null;
  sla_due_at: string | null;
  sla_breached: boolean;
  resolution_code: string | null;
  resolution_note: string | null;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
  messages?: AdminMessageOut[];
  incident?: IncidentOut | null;
};

export type AdminTicketsOut = {
  items: AdminTicketOut[];
  next_cursor: string | null;
};

export type AdjustmentIn = {
  account_type: "DRIVER_WALLET" | "CUSTOMER_RECEIVABLE";
  user_id: string;
  amount: number;
  reason: string;
  trip_id?: string | null;
  ticket_id?: string | null;
};

export type DecisionIn = {
  note?: string | null;
};

export type BatchCancelIn = {
  reason: string;
};

export type PayoutResultIn = {
  outcome: "SUCCEEDED" | "FAILED";
  bank_reference?: string | null;
  failure_reason?: string | null;
};

export type TicketPatch = {
  status?: "IN_PROGRESS" | "WAITING_ON_USER" | "ESCALATED" | "RESOLVED" | "CLOSED" | "REOPENED" | null;
  priority?: "LOW" | "NORMAL" | "HIGH" | "URGENT" | null;
  assignee_id?: string | null;
  unassign?: boolean;
  resolution_code?: string | null;
  resolution_note?: string | null;
};

export type AdminMessageIn = {
  body: string;
  is_internal?: boolean;
};

export type IncidentPatch = {
  investigation_notes?: string | null;
  outcome?: "NO_FAULT" | "DRIVER_FAULT" | "CUSTOMER_FAULT" | "THIRD_PARTY" | "INCONCLUSIVE" | null;
  compensation_santim?: number | null;
  driver_action?: "NONE" | "WARNING" | "SUSPENSION" | "DEACTIVATION" | null;
  close?: boolean;
};
