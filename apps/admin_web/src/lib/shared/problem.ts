/** RFC 9457 problem body as forwarded by the BFF to the browser (DOC-10 §5). */
export type FieldProblem = { field: string; code: string; message?: string };

export type Problem = {
  status: number;
  code: string;
  title?: string;
  errors?: FieldProblem[];
  retry_after?: number;
  request_id?: string;
  /** Extra explanation from the Admin API, written for staff. */
  detail?: string;
  /** Why a driver cannot take trips (DRIVER_NOT_ELIGIBLE). */
  reasons?: string[];
  /** Failing fit rules F1-F7 (FIT_OVERRIDE_REQUIRED, GOODS_NOT_ALLOWED). */
  fit_reasons?: string[];
};

/** String arrays only, at most 20 short items: extension members are shown, never trusted. */
export function stringList(value: unknown): string[] | undefined {
  if (!Array.isArray(value) || value.length > 20) return undefined;
  return value.every((v) => typeof v === "string" && v.length <= 60) ? (value as string[]) : undefined;
}

export function isProblem(value: unknown): value is Problem {
  return (
    typeof value === "object" &&
    value !== null &&
    typeof (value as { code?: unknown }).code === "string" &&
    typeof (value as { status?: unknown }).status === "number"
  );
}
