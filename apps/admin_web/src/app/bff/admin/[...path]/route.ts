import type { NextRequest, NextResponse } from "next/server";

import { handleAdminWrite } from "@/lib/server/admin-write";

/** Admin web BFF for review and settings writes: POST|PATCH|PUT /bff/admin/{allowed Admin API path}. */
async function write(request: NextRequest, ctx: RouteContext<"/bff/admin/[...path]">): Promise<NextResponse> {
  return handleAdminWrite(request, (await ctx.params).path);
}

export const POST = write;
export const PATCH = write;
export const PUT = write;
