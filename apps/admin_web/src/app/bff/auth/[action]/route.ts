import { NextResponse, type NextRequest } from "next/server";

import { handleAuthAction, isAuthAction } from "@/lib/server/bff";

/** Admin web BFF for sign-in (DOC-10 §3): POST /bff/auth/{login|mfa|setup-start|setup|forgot|reset|logout|keepalive}. */
export async function POST(request: NextRequest, ctx: RouteContext<"/bff/auth/[action]">): Promise<NextResponse> {
  const { action } = await ctx.params;
  if (!isAuthAction(action)) {
    return NextResponse.json({ status: 404, code: "NOT_FOUND" }, { status: 404 });
  }
  return handleAuthAction(action, request);
}
