// Liveness probe (DOC-20 §6). No dependencies.
export function GET(): Response {
  return Response.json({ status: "ok" });
}
