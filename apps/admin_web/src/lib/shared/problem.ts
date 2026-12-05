/** RFC 9457 problem body as forwarded by the BFF to the browser (DOC-10 §5). */
export type FieldProblem = { field: string; code: string; message?: string };

export type Problem = {
  status: number;
  code: string;
  title?: string;
  errors?: FieldProblem[];
  retry_after?: number;
  request_id?: string;
};

export function isProblem(value: unknown): value is Problem {
  return (
    typeof value === "object" &&
    value !== null &&
    typeof (value as { code?: unknown }).code === "string" &&
    typeof (value as { status?: unknown }).status === "number"
  );
}
